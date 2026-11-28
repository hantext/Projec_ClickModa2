from django.conf import settings
from django.db import models
from apps.catalog.models import ProductVariant
from apps.coupons.models import Coupon
from apps.core import taxes


class Cart(models.Model):
    ENVIO_FIJO = taxes.ENVIO_FIJO

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cart",
    )
    session_key = models.CharField(
        max_length=100, null=True, blank=True, db_index=True
    )
    cupon = models.ForeignKey(
        Coupon, on_delete=models.SET_NULL, null=True, blank=True, related_name="carts"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    def __str__(self):
        owner = self.user.email if self.user else f"Sesión {self.session_key}"
        return f"Carrito de {owner}"

    def cupon_vigente(self):
        if self.cupon and self.cupon.es_valido()[0]:
            return self.cupon
        return None

    def resumen(self, items=None) -> taxes.ResumenFiscal:
        """Resumen fiscal del carrito (misma función que usan orden y factura)."""
        items = list(items) if items is not None else list(
            self.items.select_related("variante__producto")
        )
        return taxes.calcular_resumen(
            [item.linea_entrada() for item in items], cupon=self.cupon_vigente()
        )


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    variante = models.ForeignKey(
        ProductVariant, on_delete=models.CASCADE, related_name="cart_items"
    )
    cantidad = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = ("cart", "variante")
        ordering = ["id"]

    def linea_entrada(self) -> taxes.LineaEntrada:
        producto = self.variante.producto
        return taxes.LineaEntrada(
            precio_base=producto.precio_base,
            cantidad=self.cantidad,
            porcentaje_iva=producto.porcentaje_iva,
        )