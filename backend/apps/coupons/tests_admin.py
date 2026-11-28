from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Coupon

User = get_user_model()
URL = "/api/v1/admin/coupons/"


class AdminCouponAPITests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin-cupones@clickmoda.com",
            password="AdminPassword123!",
            nombre="Admin",
            role=User.Role.ADMIN,
        )
        self.cliente = User.objects.create_user(
            email="cliente-cupones@clickmoda.com",
            password="ClientPassword123!",
            nombre="Cliente",
            role=User.Role.CLIENTE,
        )
        self.ahora = timezone.now()

    def _payload(self, **extra):
        data = {
            "codigo": "verano10",
            "tipo": "PORCENTAJE",
            "valor": 10,
            "valido_desde": (self.ahora - timedelta(days=1)).isoformat(),
            "valido_hasta": (self.ahora + timedelta(days=30)).isoformat(),
            "activo": True,
        }
        data.update(extra)
        return data

    def _crear_orm(self, **extra):
        datos = {
            "codigo": "FIJO15",
            "tipo": Coupon.DiscountType.VALOR,
            "valor": Decimal("15000"),
            "valido_desde": self.ahora - timedelta(days=1),
            "valido_hasta": self.ahora + timedelta(days=10),
            "usos_maximos": 5,
        }
        datos.update(extra)
        return Coupon.objects.create(**datos)

    def test_solo_administradores(self):
        cupon = self._crear_orm()
        detalle = f"{URL}{cupon.pk}/"
        peticiones = [
            ("get", URL, None),
            ("post", URL, self._payload()),
            ("get", detalle, None),
            ("patch", detalle, {"activo": False}),
        ]
        for metodo, url, data in peticiones:
            resp = getattr(self.client, metodo)(url, data, format="json")
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED, (metodo, url))

        self.client.force_authenticate(user=self.cliente)
        for metodo, url, data in peticiones:
            resp = getattr(self.client, metodo)(url, data, format="json")
            self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN, (metodo, url))

        self.client.force_authenticate(user=self.admin)
        resp = self.client.delete(detalle)
        self.assertEqual(resp.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Coupon.objects.filter(pk=cupon.pk).exists())

    def test_crear_editar_y_desactivar(self):
        self.client.force_authenticate(user=self.admin)

        resp = self.client.post(URL, self._payload(usos_maximos=None), format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)
        self.assertEqual(resp.data["codigo"], "VERANO10")
        self.assertEqual(resp.data["usos_maximos"], 100)
        self.assertEqual(resp.data["usos_actuales"], 0)
        self.assertEqual(resp.data["estado"], "Vigente")
        pid = resp.data["id"]

        # Sin enviar usos_maximos también queda en 100
        resp2 = self.client.post(
            URL,
            self._payload(
                codigo="futuro",
                valido_desde=(self.ahora + timedelta(days=2)).isoformat(),
            ),
            format="json",
        )
        self.assertEqual(resp2.status_code, status.HTTP_201_CREATED, resp2.data)
        self.assertEqual(resp2.data["usos_maximos"], 100)
        self.assertEqual(resp2.data["estado"], "Programado")

        # Editar valor y fecha de fin; usos_actuales es solo lectura
        nueva_fin = self.ahora + timedelta(days=60)
        patch = self.client.patch(
            f"{URL}{pid}/",
            {"valor": 15, "valido_hasta": nueva_fin.isoformat(), "usos_actuales": 50},
            format="json",
        )
        self.assertEqual(patch.status_code, status.HTTP_200_OK, patch.data)
        cupon = Coupon.objects.get(pk=pid)
        self.assertEqual(cupon.valor, 15)
        self.assertEqual(cupon.valido_hasta, nueva_fin)
        self.assertEqual(cupon.usos_actuales, 0)

        # Desactivar y reactivar
        off = self.client.patch(f"{URL}{pid}/", {"activo": False}, format="json")
        self.assertEqual(off.status_code, status.HTTP_200_OK)
        self.assertEqual(off.data["estado"], "Inactivo")
        cupon.refresh_from_db()
        self.assertFalse(cupon.es_valido()[0])
        on = self.client.patch(f"{URL}{pid}/", {"activo": True}, format="json")
        self.assertEqual(on.data["estado"], "Vigente")

        # Listado
        lista = self.client.get(URL)
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        self.assertEqual({c["codigo"] for c in lista.data}, {"VERANO10", "FUTURO"})

    def test_codigo_obligatorio_y_unico_sin_mayusculas(self):
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.post(URL, self._payload(), format="json").status_code,
            status.HTTP_201_CREATED,
        )
        dup = self.client.post(URL, self._payload(codigo="Verano10"), format="json")
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(dup.data["codigo"][0], "Ya existe un cupón con este código.")

        for codigo in ["", "   ", "CON ESPACIO"]:
            resp = self.client.post(URL, self._payload(codigo=codigo), format="json")
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, codigo)
            self.assertIn("codigo", resp.data)

        # Editar el propio cupón conservando su código no choca consigo mismo
        cupon = Coupon.objects.get(codigo="VERANO10")
        resp = self.client.patch(f"{URL}{cupon.pk}/", {"codigo": "verano10"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)

    def test_valor_invalido(self):
        self.client.force_authenticate(user=self.admin)
        resp = self.client.post(URL, self._payload(valor=101), format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["valor"][0], "El porcentaje no puede ser mayor a 100.")

        for valor in [0, -5, 12.5, "abc"]:
            resp = self.client.post(URL, self._payload(codigo="X1", valor=valor), format="json")
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, valor)
            self.assertIn("valor", resp.data)

        # Valor fijo grande es válido; pasarlo a porcentaje por PATCH no
        fijo = self.client.post(
            URL, self._payload(codigo="FIJO", tipo="VALOR", valor=15000), format="json"
        )
        self.assertEqual(fijo.status_code, status.HTTP_201_CREATED, fijo.data)
        resp = self.client.patch(f"{URL}{fijo.data['id']}/", {"tipo": "PORCENTAJE"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("valor", resp.data)

        resp = self.client.post(URL, self._payload(codigo="X2", usos_maximos=0), format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["usos_maximos"][0], "Los usos máximos deben ser al menos 1.")

    def test_fechas_invalidas(self):
        self.client.force_authenticate(user=self.admin)
        inicio = self.ahora + timedelta(days=1)
        for fin in [inicio - timedelta(hours=1), inicio]:
            resp = self.client.post(
                URL,
                self._payload(valido_desde=inicio.isoformat(), valido_hasta=fin.isoformat()),
                format="json",
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(
                resp.data["valido_hasta"][0], "La fecha de fin debe ser posterior a la de inicio."
            )

        sin_fin = self._payload()
        sin_fin.pop("valido_hasta")
        resp = self.client.post(URL, sin_fin, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("valido_hasta", resp.data)

        # PATCH que solo mueve la fecha de fin antes del inicio guardado
        cupon = self._crear_orm()
        resp = self.client.patch(
            f"{URL}{cupon.pk}/",
            {"valido_hasta": (cupon.valido_desde - timedelta(days=1)).isoformat()},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("valido_hasta", resp.data)

    def test_estados_vencido_y_agotado(self):
        self.client.force_authenticate(user=self.admin)
        vencido = self._crear_orm(
            codigo="VIEJO",
            valido_desde=self.ahora - timedelta(days=10),
            valido_hasta=self.ahora - timedelta(days=1),
        )
        agotado = self._crear_orm(codigo="LLENO", usos_maximos=2, usos_actuales=2)
        self.assertEqual(self.client.get(f"{URL}{vencido.pk}/").data["estado"], "Vencido")
        self.assertEqual(self.client.get(f"{URL}{agotado.pk}/").data["estado"], "Agotado")
