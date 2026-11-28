"""Pruebas de la regla "precio base + IVA" (apps.core.taxes) de punta a punta.

Para cada caso se verifica que carrito, orden y factura (web, PDF y XML) den los mismos
números y que el resumen sea exactamente la suma de las líneas.
"""
import uuid
import xml.etree.ElementTree as ET
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.catalog.models import Category, Product, ProductVariant
from apps.coupons.models import Coupon
from apps.invoices.models import Invoice
from apps.invoices.services import generar_pdf_muestra
from apps.orders.models import Order
from apps.payments.services import procesar_confirmacion_pago

from . import taxes
from .taxes import LineaEntrada, calcular_resumen, precio_con_iva, redondear

D = Decimal
CLICK10 = SimpleNamespace(tipo="PORCENTAJE", valor=D("10"))
MODA20 = SimpleNamespace(tipo="VALOR", valor=D("20000"))

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}


def _caso_1():
    return [LineaEntrada(D("67000"), 1, 19), LineaEntrada(D("46000"), 1, 19)]


def _assert_invariante(test, r):
    test.assertEqual(r.subtotal, sum(l.base for l in r.lineas))
    test.assertEqual(r.iva, sum(l.iva for l in r.lineas))
    test.assertEqual(r.total, sum(l.total for l in r.lineas) + r.envio)
    test.assertEqual(r.total, r.subtotal + r.iva + r.envio)
    test.assertEqual(r.iva, sum(g["iva"] for g in r.iva_por_tarifa))
    test.assertEqual(r.subtotal, sum(g["base"] for g in r.iva_por_tarifa))


class TaxesUnitTests(SimpleTestCase):
    def test_redondeo_half_up_al_peso(self):
        self.assertEqual(redondear(D("0.5")), D("1"))
        self.assertEqual(redondear(D("6333.27")), D("6333"))
        self.assertEqual(redondear(D("18999.5")), D("19000"))
        self.assertEqual(precio_con_iva(D("67000"), 19), D("79730"))
        self.assertEqual(precio_con_iva(D("46000"), 19), D("54740"))

    def test_caso_1_sin_cupon(self):
        r = calcular_resumen(_caso_1())
        self.assertEqual([l.precio_con_iva for l in r.lineas], [D("79730"), D("54740")])
        self.assertEqual(r.subtotal, D("113000"))
        self.assertEqual(r.iva, D("21470"))
        self.assertEqual(r.envio, D("12000"))
        self.assertEqual(r.total, D("146470"))
        self.assertEqual(r.descuento, D("0"))
        self.assertEqual(r.descuento_con_iva, D("0"))
        _assert_invariante(self, r)

    def test_caso_2_cupon_porcentual(self):
        r = calcular_resumen(_caso_1(), cupon=CLICK10)
        self.assertEqual(r.descuento, D("11300"))  # sobre la base
        self.assertEqual(r.subtotal_bruto, D("113000"))
        self.assertEqual(r.subtotal, D("101700"))
        self.assertEqual(r.iva, D("19323"))
        self.assertEqual(r.total, D("133023"))
        self.assertEqual(r.descuento_con_iva, D("13447"))  # 134.470 − 121.023
        _assert_invariante(self, r)

    def test_caso_3_cantidades_y_decimales(self):
        lineas = [LineaEntrada(D("33333"), 3, 19), LineaEntrada(D("41999"), 1, 19)]
        r = calcular_resumen(lineas)
        # 99.999 × 19 % = 18.999,81 → 19.000 ; 41.999 × 19 % = 7.979,81 → 7.980
        self.assertEqual([l.iva for l in r.lineas], [D("19000"), D("7980")])
        self.assertEqual(r.subtotal, D("141998"))
        self.assertEqual(r.iva, D("26980"))
        self.assertEqual(r.total, D("180978"))
        _assert_invariante(self, r)

        r = calcular_resumen(lineas, cupon=CLICK10)
        _assert_invariante(self, r)

        # La función también soporta bases con centavos (Product hoy guarda pesos enteros)
        r = calcular_resumen([LineaEntrada(D("33333.50"), 3, 19), LineaEntrada(D("41999.49"), 2, 19)])
        self.assertEqual([l.base for l in r.lineas], [D("100001"), D("83999")])
        _assert_invariante(self, r)

    def test_caso_4_iva_agrupado_por_tarifa(self):
        r = calcular_resumen([LineaEntrada(D("67000"), 1, 19), LineaEntrada(D("50000"), 1, 5)])
        self.assertEqual(
            r.iva_por_tarifa,
            [
                {"tarifa": 19, "base": D("67000"), "iva": D("12730")},
                {"tarifa": 5, "base": D("50000"), "iva": D("2500")},
            ],
        )
        self.assertEqual(r.total, D("144230"))
        _assert_invariante(self, r)

    def test_cupon_valor_fijo_prorrateado(self):
        r = calcular_resumen(_caso_1(), cupon=MODA20)
        self.assertEqual(r.descuento, D("20000"))
        self.assertEqual(r.descuento_con_iva, D("20000"))
        self.assertEqual(sum(l.total_bruto - l.total for l in r.lineas), D("20000"))
        self.assertEqual(r.total, D("146470") - D("20000"))
        _assert_invariante(self, r)

    def test_cupon_valor_fijo_mayor_que_compra(self):
        r = calcular_resumen([LineaEntrada(D("10000"), 1, 19)], cupon=MODA20)
        self.assertEqual(r.descuento, D("11900"))
        self.assertEqual(r.subtotal + r.iva, D("0"))
        self.assertEqual(r.total, taxes.ENVIO_FIJO)

    def test_carrito_vacio_sin_envio(self):
        r = calcular_resumen([])
        self.assertEqual((r.subtotal, r.iva, r.envio, r.total), (0, 0, 0, 0))


class FlujoCompletoIvaTests(APITestCase):
    """Carrito → orden → pago → factura: los tres deben dar el mismo total."""

    def setUp(self):
        self.categoria = Category.objects.create(nombre="Ropa", slug="ropa", orden=1)
        ahora = timezone.now()
        for codigo, tipo, valor in (("CLICK10", "PORCENTAJE", 10), ("MODA20", "VALOR", 20000)):
            Coupon.objects.create(
                codigo=codigo,
                tipo=tipo,
                valor=valor,
                valido_desde=ahora - timedelta(days=1),
                valido_hasta=ahora + timedelta(days=30),
            )

    def _variante(self, nombre, base, iva=19):
        producto = Product.objects.create(
            nombre=nombre, categoria=self.categoria, precio_base=D(base), porcentaje_iva=iva
        )
        return ProductVariant.objects.create(
            producto=producto, talla="M", color="Negro", sku=f"SKU-{uuid.uuid4().hex[:8]}", stock=50
        )

    def _comprar(self, lineas, cupon=None):
        """lineas: [(nombre, base, iva, cantidad)]. Devuelve (cart_json, order_json, invoice)."""
        session = f"test-{uuid.uuid4().hex}"
        self.client.credentials(HTTP_X_CART_SESSION=session)
        cart = None
        for nombre, base, iva, cantidad in lineas:
            variante = self._variante(nombre, base, iva)
            res = self.client.post(
                "/api/v1/cart/items/", {"variante_id": variante.id, "cantidad": cantidad}, format="json"
            )
            self.assertEqual(res.status_code, 200, res.data)
            cart = res.data
        if cupon:
            res = self.client.post("/api/v1/cart/coupon/", {"codigo": cupon}, format="json")
            self.assertEqual(res.status_code, 200, res.data)
            cart = res.data
        res = self.client.post(
            "/api/v1/orders/",
            {
                "nombre_completo": "Cliente Prueba",
                "telefono": "3000000000",
                "direccion": "Calle 1",
                "ciudad": "Pasto",
                "metodo_pago": "TARJETA",
                "requiere_factura_electronica": False,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        orden_json = res.data
        procesar_confirmacion_pago(orden_id=orden_json["id"], resultado="APROBADO")
        invoice = Invoice.objects.get(orden_id=orden_json["id"])
        inv_json = self.client.get(f"/api/v1/invoices/{invoice.id}/").data
        return cart, orden_json, invoice, inv_json

    def _assert_consistente(self, cart, orden, invoice, inv_json):
        # Carrito: resumen = suma de líneas
        self.assertEqual(cart["subtotal"], sum(i["base_linea"] for i in cart["items"]))
        self.assertEqual(cart["iva"], sum(i["iva_linea"] for i in cart["items"]))
        self.assertEqual(cart["total"], sum(i["total_linea"] for i in cart["items"]) + cart["envio"])
        self.assertEqual(cart["total"], cart["subtotal"] + cart["iva"] + cart["envio"])

        # Orden: igual al carrito y suma de sus líneas congeladas
        orden_db = Order.objects.get(pk=orden["id"])
        items = list(orden_db.items.all())
        self.assertEqual(orden_db.subtotal, sum(i.base_linea for i in items))
        self.assertEqual(orden_db.impuestos, sum(i.iva_linea for i in items))
        self.assertEqual(orden_db.total, sum(i.total_linea for i in items) + orden_db.envio)
        self.assertEqual(int(orden_db.subtotal), cart["subtotal"])
        self.assertEqual(int(orden_db.impuestos), cart["iva"])
        self.assertEqual(int(orden_db.total), cart["total"])
        self.assertEqual(int(orden_db.descuento_con_iva), cart["descuento_con_iva"])

        # Factura: igual a la orden y suma de sus líneas
        lineas = invoice.detalle_lineas
        self.assertEqual(invoice.base_gravable, D(str(sum(l["base_linea"] for l in lineas))))
        self.assertEqual(invoice.iva, D(str(sum(l["iva_linea"] for l in lineas))))
        self.assertEqual(invoice.total, invoice.base_gravable + invoice.iva + invoice.envio)
        self.assertEqual(invoice.total, orden_db.total)
        self.assertEqual(invoice.base_gravable, orden_db.subtotal)
        self.assertEqual(invoice.iva, orden_db.impuestos)
        self.assertEqual(D(str(inv_json["total"])), invoice.total)
        self.assertEqual(
            sum(D(str(i["valor"])) for i in invoice.detalle_impuestos), invoice.iva
        )

        # XML: TaxableAmount / TaxAmount del documento = factura web
        root = ET.fromstring(invoice.xml_ubl.encode("utf-8"))
        tax_total = root.find("cac:TaxTotal", NS)
        self.assertEqual(D(tax_total.find("cbc:TaxAmount", NS).text), invoice.iva)
        subtotales = tax_total.findall("cac:TaxSubtotal", NS)
        self.assertEqual(
            sum(D(s.find("cbc:TaxableAmount", NS).text) for s in subtotales), invoice.base_gravable
        )
        self.assertEqual(sum(D(s.find("cbc:TaxAmount", NS).text) for s in subtotales), invoice.iva)
        legal = root.find("cac:LegalMonetaryTotal", NS)
        self.assertEqual(D(legal.find("cbc:PayableAmount", NS).text), invoice.total)
        self.assertEqual(D(legal.find("cbc:TaxExclusiveAmount", NS).text), invoice.base_gravable)

        # PDF: muestra el mismo total
        pdf = generar_pdf_muestra(invoice)
        self.assertIn(f"TOTAL: ${invoice.total:,.0f} COP".encode("latin-1"), pdf)
        return orden_db

    def test_caso_1_sin_cupon(self):
        cart, orden, invoice, inv = self._comprar(
            [("Pantaloneta", "67000", 19, 1), ("Camiseta", "46000", 19, 1)]
        )
        self.assertEqual([i["precio_unitario_con_iva"] for i in cart["items"]], [79730, 54740])
        self.assertEqual(
            (cart["subtotal"], cart["iva"], cart["envio"], cart["total"]),
            (113000, 21470, 12000, 146470),
        )
        self._assert_consistente(cart, orden, invoice, inv)
        self.assertEqual(invoice.total, D("146470.00"))

    def test_caso_2_click10(self):
        cart, orden, invoice, inv = self._comprar(
            [("Pantaloneta", "67000", 19, 1), ("Camiseta", "46000", 19, 1)], cupon="CLICK10"
        )
        self.assertEqual(cart["descuento"], 11300)
        self.assertEqual(cart["descuento_con_iva"], 13447)
        self.assertEqual((cart["subtotal"], cart["iva"], cart["total"]), (101700, 19323, 133023))
        self._assert_consistente(cart, orden, invoice, inv)
        # La factura muestra el descuento sobre la base
        self.assertEqual(invoice.descuento, D("11300.00"))
        root = ET.fromstring(invoice.xml_ubl.encode("utf-8"))
        descuentos_xml = [
            D(a.find("cbc:Amount", NS).text)
            for a in root.iter(f"{{{NS['cac']}}}AllowanceCharge")
        ]
        self.assertEqual(sum(descuentos_xml), D("11300"))

    def test_moda20_valor_fijo(self):
        cart, orden, invoice, inv = self._comprar(
            [("Pantaloneta", "67000", 19, 1), ("Camiseta", "46000", 19, 1)], cupon="MODA20"
        )
        self.assertEqual(cart["descuento"], 20000)
        self.assertEqual(cart["descuento_con_iva"], 20000)
        self.assertEqual(cart["total"], 126470)
        self._assert_consistente(cart, orden, invoice, inv)
        self.assertEqual(invoice.descuento, D("20000.00"))

    def test_caso_3_cantidad_3_y_redondeo(self):
        for cupon in (None, "CLICK10"):
            with self.subTest(cupon=cupon):
                cart, orden, invoice, inv = self._comprar(
                    [("Chaqueta", "33333", 19, 3), ("Blusa", "41999", 19, 1)], cupon=cupon
                )
                orden_db = self._assert_consistente(cart, orden, invoice, inv)
                if cupon is None:
                    self.assertEqual(orden_db.total, D("180978"))

    def test_caso_4_tarifas_distintas(self):
        cart, orden, invoice, inv = self._comprar(
            [("Pantaloneta", "67000", 19, 1), ("Medias", "50000", 5, 1)]
        )
        self.assertEqual(
            cart["iva_por_tarifa"],
            [{"tarifa": 19, "base": 67000, "iva": 12730}, {"tarifa": 5, "base": 50000, "iva": 2500}],
        )
        self._assert_consistente(cart, orden, invoice, inv)
        self.assertEqual(
            [(i["tarifa"], i["valor"]) for i in invoice.detalle_impuestos],
            [(19, 12730.0), (5, 2500.0)],
        )
        self.assertEqual(len(orden["iva_por_tarifa"]), 2)
        self.assertEqual(invoice.total, D("144230.00"))


class CatalogoPrecioConIvaTests(APITestCase):
    """Filtros y orden del catálogo usan el precio con IVA (el que ve el cliente)."""

    def setUp(self):
        cat = Category.objects.create(nombre="Ropa", slug="ropa", orden=1)
        # Por base: B (95.000) < A (100.000). Con IVA: A (105.000) < B (113.050).
        self.a = Product.objects.create(nombre="A 5%", categoria=cat, precio_base=100000, porcentaje_iva=5)
        self.b = Product.objects.create(nombre="B 19%", categoria=cat, precio_base=95000, porcentaje_iva=19)

    def _ids(self, **params):
        res = self.client.get("/api/v1/products/", params)
        self.assertEqual(res.status_code, 200)
        return [p["id"] for p in res.data["results"]], res.data["results"]

    def test_orden_por_precio_con_iva(self):
        ids, productos = self._ids(ordering="precio_base")
        self.assertEqual(ids, [self.a.id, self.b.id])
        self.assertEqual([p["precio_con_iva"] for p in productos], [105000, 113050])
        ids, _ = self._ids(ordering="-precio_base")
        self.assertEqual(ids, [self.b.id, self.a.id])
        ids, _ = self._ids(ordering="precio_con_iva")
        self.assertEqual(ids, [self.a.id, self.b.id])

    def test_filtros_min_max_por_precio_con_iva(self):
        ids, _ = self._ids(min_price=110000)
        self.assertEqual(ids, [self.b.id])
        ids, _ = self._ids(max_price=106000)
        self.assertEqual(ids, [self.a.id])
        ids, _ = self._ids(min_price=105000, max_price=113050)
        self.assertCountEqual(ids, [self.a.id, self.b.id])
