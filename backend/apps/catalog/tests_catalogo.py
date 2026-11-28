"""Pruebas: variantes sin sku/color_hex, sección Mujer/Hombre/Niños, imágenes sin #hex
y campos del serializer del catálogo (seccion y stock)."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Category, Product, ProductImage, ProductVariant

User = get_user_model()

ADMIN_URL = "/api/v1/admin/products/"
CATALOGO_URL = "/api/v1/products/"


class BaseCatalogo(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin-sec@clickmoda.com",
            password="AdminPassword123!",
            nombre="Admin",
            role=User.Role.ADMIN,
        )
        self.cat_camisetas = Category.objects.create(nombre="Camisetas", slug="camisetas", orden=1)
        self.cat_pantalonetas = Category.objects.create(
            nombre="Pantalonetas", slug="pantalonetas", orden=2
        )

    def _producto(self, nombre, categoria, seccion, stock=(5,), precio=50000):
        prod = Product.objects.create(
            nombre=nombre, categoria=categoria, seccion=seccion, precio_base=Decimal(precio)
        )
        for i, s in enumerate(stock):
            ProductVariant.objects.create(
                producto=prod,
                talla=["S", "M", "L", "XL"][i],
                color="Negro",
                sku=f"T-{prod.pk}-{i}",
                stock=s,
            )
        return prod

    def _ids(self, resp):
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)
        return sorted(p["id"] for p in resp.data["results"])


class AdminVariantesSinSkuNiHexTests(BaseCatalogo):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(user=self.admin)

    def _payload(self, **extra):
        data = {
            "nombre": "Camiseta niño",
            "categoria": self.cat_camisetas.pk,
            "seccion": "NINOS",
            "precio_base": 30000,
            "porcentaje_iva": 19,
            "variantes": [
                {"talla": "S", "color": "Rojo", "stock": 3},
                {"talla": "M", "color": "Rojo", "stock": 4},
            ],
        }
        data.update(extra)
        return data

    def test_crear_y_editar_sin_sku_ni_color_hex(self):
        resp = self.client.post(ADMIN_URL, self._payload(), format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)
        for v in resp.data["variantes"]:
            self.assertNotIn("sku", v)
            self.assertNotIn("color_hex", v)
        pid = resp.data["id"]
        variantes = list(ProductVariant.objects.filter(producto_id=pid).order_by("talla"))
        self.assertEqual(len(variantes), 2)
        self.assertTrue(all(v.sku for v in variantes))
        self.assertEqual(len({v.sku for v in variantes}), 2)
        self.assertTrue(all(v.color_hex == "#1F2937" for v in variantes))  # default del modelo

        # Un segundo producto también sin SKU no choca con unique
        resp2 = self.client.post(ADMIN_URL, self._payload(nombre="Otra camiseta"), format="json")
        self.assertEqual(resp2.status_code, status.HTTP_201_CREATED, resp2.data)

        # Editar: la variante existente conserva su SKU; una nueva recibe uno autogenerado
        var_s = ProductVariant.objects.get(producto_id=pid, talla="S")
        sku_s = var_s.sku
        patch = self.client.patch(
            f"{ADMIN_URL}{pid}/",
            {
                "variantes": [
                    {"id": var_s.pk, "talla": "S", "color": "Rojo", "stock": 9},
                    {"talla": "L", "color": "Rojo", "stock": 1, "sku": "IGNORADO", "color_hex": "#000"},
                ]
            },
            format="json",
        )
        self.assertEqual(patch.status_code, status.HTTP_200_OK, patch.data)
        var_s.refresh_from_db()
        self.assertEqual(var_s.sku, sku_s)
        self.assertEqual(var_s.stock, 9)
        nueva = ProductVariant.objects.get(producto_id=pid, talla="L")
        self.assertNotEqual(nueva.sku, "IGNORADO")
        self.assertTrue(nueva.sku)
        self.assertEqual(nueva.color_hex, "#1F2937")

    def test_seccion_obligatoria_al_crear_y_editar(self):
        data = self._payload()
        data.pop("seccion")
        resp = self.client.post(ADMIN_URL, data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("seccion", resp.data)

        resp = self.client.post(ADMIN_URL, self._payload(seccion="ADULTOS"), format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("seccion", resp.data)

        # Producto antiguo sin sección: no se puede editar sin asignarla
        viejo = Product.objects.create(
            nombre="Viejo", categoria=self.cat_camisetas, precio_base=Decimal("10000")
        )
        resp = self.client.patch(f"{ADMIN_URL}{viejo.pk}/", {"nombre": "Viejo 2"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("seccion", resp.data)

        resp = self.client.patch(
            f"{ADMIN_URL}{viejo.pk}/", {"nombre": "Viejo 2", "seccion": "MUJER"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)
        self.assertEqual(resp.data["seccion"], "MUJER")
        self.assertEqual(resp.data["seccion_display"], "Mujer")

        # Ya con sección, un PATCH parcial sin enviarla sí funciona
        resp = self.client.patch(f"{ADMIN_URL}{viejo.pk}/", {"activo": False}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)

    def test_imagenes_rechazan_hex_y_aceptan_urls(self):
        resp = self.client.post(
            ADMIN_URL, self._payload(imagenes=[{"url": "#1B2A5C", "orden": 0}]), format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("imagenes", resp.data)

        resp = self.client.post(
            ADMIN_URL,
            self._payload(
                imagenes=[
                    {"url": "https://cdn.clickmoda.com/a.jpg", "orden": 0},
                    {"url": "/media/products/b.png", "orden": 1},
                ]
            ),
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)
        pid = resp.data["id"]
        self.assertEqual(ProductImage.objects.filter(producto_id=pid).count(), 2)

        # Editar la URL de una imagen guardada a un #hex también se rechaza
        img = ProductImage.objects.filter(producto_id=pid).order_by("orden").first()
        resp = self.client.patch(
            f"{ADMIN_URL}{pid}/", {"imagenes": [{"id": img.pk, "url": "#FFF"}]}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        img.refresh_from_db()
        self.assertEqual(img.url, "https://cdn.clickmoda.com/a.jpg")


class CatalogoSeccionTests(BaseCatalogo):
    def setUp(self):
        super().setUp()
        self.mujer_cam = self._producto("Blusa", self.cat_camisetas, Product.Seccion.MUJER)
        self.mujer_pan = self._producto("Short dama", self.cat_pantalonetas, Product.Seccion.MUJER)
        self.hombre_cam = self._producto("Camiseta H", self.cat_camisetas, Product.Seccion.HOMBRE)
        self.ninos_pan = self._producto("Short niño", self.cat_pantalonetas, Product.Seccion.NINOS)
        self.sin_seccion = self._producto("Antiguo", self.cat_camisetas, None)

    def test_filtro_por_seccion(self):
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "mujer"})),
            sorted([self.mujer_cam.pk, self.mujer_pan.pk]),
        )
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "HOMBRE"})), [self.hombre_cam.pk]
        )
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "ninos"})), [self.ninos_pan.pk]
        )
        # Sin sección: todos, incluidos los que no tienen sección
        self.assertEqual(len(self._ids(self.client.get(CATALOGO_URL))), 5)
        # Valor inválido: ninguno
        self.assertEqual(self._ids(self.client.get(CATALOGO_URL, {"seccion": "adultos"})), [])

    def test_seccion_combinada_con_categoria_y_otros_filtros(self):
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "mujer", "category": "camisetas"})),
            [self.mujer_cam.pk],
        )
        self.assertEqual(
            self._ids(
                self.client.get(CATALOGO_URL, {"seccion": "mujer", "category": "pantalonetas"})
            ),
            [self.mujer_pan.pk],
        )
        # La categoría sigue funcionando sola, en todas las secciones
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"category": "camisetas"})),
            sorted([self.mujer_cam.pk, self.hombre_cam.pk, self.sin_seccion.pk]),
        )
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "hombre", "category": "pantalonetas"})),
            [],
        )
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "mujer", "search": "blusa"})),
            [self.mujer_cam.pk],
        )
        self.assertEqual(
            self._ids(self.client.get(CATALOGO_URL, {"seccion": "mujer", "size": "S", "color": "negro"})),
            sorted([self.mujer_cam.pk, self.mujer_pan.pk]),
        )


class CatalogoSerializerTests(BaseCatalogo):
    def test_devuelve_seccion_y_stock_sin_sku_ni_hex(self):
        prod = self._producto("Camiseta stock", self.cat_camisetas, Product.Seccion.HOMBRE, stock=(3, 0, 7))
        ProductImage.objects.create(producto=prod, orden=0)  # sin archivo ni URL
        resp = self.client.get(f"{CATALOGO_URL}{prod.pk}/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data
        self.assertEqual(data["seccion"], "HOMBRE")
        self.assertEqual(data["seccion_display"], "Hombre")
        self.assertEqual(data["stock_total"], 10)
        self.assertEqual([v["stock"] for v in data["variantes"]], [3, 0, 7])
        for v in data["variantes"]:
            self.assertEqual(set(v), {"id", "talla", "color", "stock"})
        # Imagen vacía ya no se resuelve a un color #hex
        self.assertEqual(data["imagenes"][0]["url"], "")

        sin = self._producto("Sin sección", self.cat_camisetas, None)
        data = self.client.get(f"{CATALOGO_URL}{sin.pk}/").data
        self.assertIsNone(data["seccion"])
        self.assertIsNone(data["seccion_display"])
