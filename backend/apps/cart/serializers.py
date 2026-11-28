from rest_framework import serializers

from apps.core import taxes
from .models import Cart, CartItem


class CartItemSerializer(serializers.ModelSerializer):
    variante_id = serializers.IntegerField(source="variante.id", read_only=True)
    producto_id = serializers.IntegerField(source="variante.producto.id", read_only=True)
    nombre_producto = serializers.CharField(source="variante.producto.nombre", read_only=True)
    talla = serializers.CharField(source="variante.talla", read_only=True)
    color = serializers.CharField(source="variante.color", read_only=True)
    color_hex = serializers.CharField(source="variante.color_hex", read_only=True)
    # precio_unitario = precio BASE (sin IVA); el cliente ve precio_unitario_con_iva
    precio_unitario = serializers.DecimalField(
        source="variante.producto.precio_base",
        max_digits=12,
        decimal_places=0,
        read_only=True,
    )
    porcentaje_iva = serializers.IntegerField(
        source="variante.producto.porcentaje_iva", read_only=True
    )
    precio_unitario_con_iva = serializers.SerializerMethodField()
    base_linea = serializers.SerializerMethodField()
    iva_linea = serializers.SerializerMethodField()
    total_linea = serializers.SerializerMethodField()
    stock_disponible = serializers.IntegerField(source="variante.stock", read_only=True)
    imagen_url = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()
    sin_stock = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = (
            "id",
            "variante_id",
            "producto_id",
            "nombre_producto",
            "talla",
            "color",
            "color_hex",
            "precio_unitario",
            "porcentaje_iva",
            "precio_unitario_con_iva",
            "cantidad",
            "stock_disponible",
            "imagen_url",
            "base_linea",
            "iva_linea",
            "total_linea",
            "subtotal",
            "sin_stock",
        )

    def get_imagen_url(self, obj) -> str:
        primera = obj.variante.producto.imagenes.first()
        if not primera:
            return "#CBD5E1"
        return primera.get_resolved_url(self.context.get("request"))

    def _linea(self, obj):
        lineas = self.context.get("lineas_fiscales") or {}
        linea = lineas.get(obj.pk)
        if linea is None:  # serialización aislada de un ítem
            linea = taxes.calcular_resumen([obj.linea_entrada()]).lineas[0]
        return linea

    def get_precio_unitario_con_iva(self, obj) -> int:
        return int(self._linea(obj).precio_con_iva)

    def get_base_linea(self, obj) -> int:
        return int(self._linea(obj).base)

    def get_iva_linea(self, obj) -> int:
        return int(self._linea(obj).iva)

    def get_total_linea(self, obj) -> int:
        return int(self._linea(obj).total)

    def get_subtotal(self, obj) -> int:
        """Alias de total_linea (total de la línea con IVA)."""
        return self.get_total_linea(obj)

    def get_sin_stock(self, obj) -> bool:
        return obj.variante.stock == 0 or obj.cantidad > obj.variante.stock


class CartSerializer(serializers.ModelSerializer):
    """Resumen del carrito. Todo sale de ``taxes.calcular_resumen`` (vía ``Cart.resumen``).

    subtotal = Σ base_linea (neta), iva = Σ iva_linea, total = subtotal + iva + envio.
    """

    items = CartItemSerializer(many=True, read_only=True)
    total_unidades = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()
    envio = serializers.SerializerMethodField()
    iva = serializers.SerializerMethodField()
    iva_por_tarifa = serializers.SerializerMethodField()
    descuento = serializers.SerializerMethodField()
    descuento_con_iva = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()
    cupon_codigo = serializers.SerializerMethodField()
    alertas_stock = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = (
            "id",
            "items",
            "total_unidades",
            "subtotal",
            "envio",
            "iva",
            "iva_por_tarifa",
            "descuento",
            "descuento_con_iva",
            "total",
            "cupon_codigo",
            "alertas_stock",
        )

    def to_representation(self, instance):
        items = list(instance.items.all())
        resumen = instance.resumen(items)
        self._resumen = resumen
        # El contexto es compartido con el serializer anidado de ítems
        self.context["lineas_fiscales"] = {
            item.pk: linea for item, linea in zip(items, resumen.lineas)
        }
        return super().to_representation(instance)

    def _res(self, obj: Cart) -> taxes.ResumenFiscal:
        return getattr(self, "_resumen", None) or obj.resumen()

    def get_total_unidades(self, obj: Cart) -> int:
        return sum(item.cantidad for item in obj.items.all())

    def get_subtotal(self, obj: Cart) -> int:
        return int(self._res(obj).subtotal)

    def get_envio(self, obj: Cart) -> int:
        return int(self._res(obj).envio)

    def get_iva(self, obj: Cart) -> int:
        return int(self._res(obj).iva)

    def get_iva_por_tarifa(self, obj: Cart) -> list[dict]:
        return [
            {"tarifa": g["tarifa"], "base": int(g["base"]), "iva": int(g["iva"])}
            for g in self._res(obj).iva_por_tarifa
        ]

    def get_descuento(self, obj: Cart) -> int:
        return int(self._res(obj).descuento)

    def get_descuento_con_iva(self, obj: Cart) -> int:
        return int(self._res(obj).descuento_con_iva)

    def get_total(self, obj: Cart) -> int:
        return int(self._res(obj).total)

    def get_cupon_codigo(self, obj: Cart) -> str | None:
        cupon = obj.cupon_vigente()
        return cupon.codigo if cupon else None

    def get_alertas_stock(self, obj: Cart) -> list[str]:
        alertas = []
        for item in obj.items.all():
            if item.variante.stock == 0:
                alertas.append(
                    f"La prenda '{item.variante.producto.nombre}' ({item.variante.talla} · {item.variante.color}) se agotó."
                )
            elif item.cantidad > item.variante.stock:
                alertas.append(
                    f"Solo quedan {item.variante.stock} unidades de '{item.variante.producto.nombre}' ({item.variante.talla} · {item.variante.color})."
                )
        return alertas