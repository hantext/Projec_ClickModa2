from rest_framework import serializers
from .models import Address, Order, OrderItem
from apps.payments.models import Payment
from apps.core.taxes import agrupar_por_tarifa


class CheckoutCreateSerializer(serializers.Serializer):
    # Paso Envío (RF-11)
    nombre_completo = serializers.CharField(max_length=150)
    telefono = serializers.CharField(max_length=30)
    direccion = serializers.CharField(max_length=255)
    ciudad = serializers.CharField(max_length=100)

    # Paso Pago (RF-12) - Nunca acepta número de tarjeta ni CVV
    metodo_pago = serializers.ChoiceField(choices=Order.PaymentMethod.choices)
    token_pago = serializers.CharField(max_length=120, required=False, allow_blank=True)

    # Facturación electrónica DIAN (RF-16)
    requiere_factura_electronica = serializers.BooleanField(default=True)
    tipo_documento = serializers.CharField(
        max_length=10, required=False, allow_blank=True, default="CC"
    )
    numero_documento = serializers.CharField(
        max_length=30, required=False, allow_blank=True, default=""
    )
    correo_factura = serializers.EmailField(
        required=False, allow_blank=True, default=""
    )


class OrderItemSerializer(serializers.ModelSerializer):
    subtotal = serializers.SerializerMethodField()
    precio_unitario_con_iva = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = (
            "id",
            "variante",
            "nombre_producto",
            "talla",
            "color",
            "cantidad",
            "precio_unitario",
            "precio_unitario_con_iva",
            "porcentaje_iva",
            "descuento_linea",
            "base_linea",
            "iva_linea",
            "total_linea",
            "subtotal",
        )

    def get_subtotal(self, obj) -> int:
        return int(obj.total_linea)

    def get_precio_unitario_con_iva(self, obj) -> int:
        return int(obj.precio_unitario_con_iva)


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ("id", "nombre_completo", "telefono", "direccion", "ciudad")


class PaymentSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = (
            "id",
            "pasarela",
            "referencia",
            "estado",
            "monto",
            "mensaje_respuesta",
            "actualizado_en",
        )






class OrderSerializer(serializers.ModelSerializer):
    direccion_envio = AddressSerializer(read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)
    payment = PaymentSummarySerializer(read_only=True)
    factura_id = serializers.SerializerMethodField()
    factura_numero = serializers.SerializerMethodField()
    iva_por_tarifa = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "estado",
            "metodo_pago",
            "token_pago",
            "stock_descontado",
            "subtotal",
            "envio",
            "impuestos",
            "descuento",
            "descuento_con_iva",
            "iva_por_tarifa",
            "total",
            "cupon_codigo",
            "requiere_factura_electronica",
            "tipo_documento",
            "numero_documento",
            "correo_factura",
            "direccion_envio",
            "items",
            "payment",
            "factura_id",
            "factura_numero",
            "creado_en",
        )

    def get_iva_por_tarifa(self, obj) -> list[dict]:
        grupos = agrupar_por_tarifa(
            (i.porcentaje_iva, i.base_linea, i.iva_linea) for i in obj.items.all()
        )
        return [
            {"tarifa": g["tarifa"], "base": int(g["base"]), "iva": int(g["iva"])}
            for g in grupos
        ]

    def get_factura_id(self, obj) -> int | None:
        return obj.factura.id if hasattr(obj, "factura") else None

    def get_factura_numero(self, obj) -> str | None:
        return obj.factura.numero if hasattr(obj, "factura") else None
