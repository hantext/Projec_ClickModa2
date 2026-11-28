"""Serializer del panel de administración para cupones.

La lógica de descuentos NO vive aquí: está en ``apps.core.taxes.calcular_resumen``
(porcentual sobre la base; valor fijo sobre el total con IVA).
"""
import re

from django.utils import timezone
from rest_framework import serializers

from .models import Coupon

USOS_MAXIMOS_POR_DEFECTO = 100


def estado_cupon(cupon: Coupon, ahora=None) -> str:
    """Estado legible, con las mismas condiciones que ``Coupon.es_valido``."""
    ahora = ahora or timezone.now()
    if not cupon.activo:
        return "Inactivo"
    if ahora > cupon.valido_hasta:
        return "Vencido"
    if cupon.usos_actuales >= cupon.usos_maximos:
        return "Agotado"
    if ahora < cupon.valido_desde:
        return "Programado"
    return "Vigente"


class AdminCouponSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(
        max_length=40,
        error_messages={
            "required": "El código del cupón es obligatorio.",
            "blank": "El código del cupón es obligatorio.",
            "null": "El código del cupón es obligatorio.",
            "max_length": "El código no puede tener más de 40 caracteres.",
        },
    )
    tipo = serializers.ChoiceField(
        choices=Coupon.DiscountType.choices,
        error_messages={
            "required": "Selecciona el tipo de cupón.",
            "invalid_choice": "Tipo inválido. Usa PORCENTAJE o VALOR.",
        },
    )
    valor = serializers.IntegerField(
        min_value=1,
        error_messages={
            "required": "El valor del cupón es obligatorio.",
            "null": "El valor del cupón es obligatorio.",
            "invalid": "El valor debe ser un número entero mayor que 0.",
            "min_value": "El valor debe ser un número entero mayor que 0.",
            "max_string_length": "El valor es demasiado grande.",
        },
    )
    valido_desde = serializers.DateTimeField(
        required=False,
        error_messages={"invalid": "Fecha de inicio inválida."},
    )
    valido_hasta = serializers.DateTimeField(
        error_messages={
            "required": "La fecha de fin es obligatoria.",
            "null": "La fecha de fin es obligatoria.",
            "invalid": "Fecha de fin inválida.",
        },
    )
    usos_maximos = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
        error_messages={
            "invalid": "Los usos máximos deben ser un número entero.",
            "min_value": "Los usos máximos deben ser al menos 1.",
        },
    )
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    estado = serializers.SerializerMethodField()

    class Meta:
        model = Coupon
        fields = (
            "id",
            "codigo",
            "tipo",
            "tipo_display",
            "valor",
            "valido_desde",
            "valido_hasta",
            "usos_maximos",
            "usos_actuales",
            "activo",
            "estado",
        )
        read_only_fields = ("id", "usos_actuales")

    def get_estado(self, obj) -> str:
        return estado_cupon(obj)

    def validate_codigo(self, value: str) -> str:
        codigo = (value or "").strip().upper()
        if not codigo:
            raise serializers.ValidationError("El código del cupón es obligatorio.")
        if re.search(r"\s", codigo):
            raise serializers.ValidationError("El código no puede contener espacios.")
        qs = Coupon.objects.filter(codigo__iexact=codigo)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un cupón con este código.")
        return codigo

    def validate_usos_maximos(self, value):
        # Vacío = 100 (mismo valor por defecto del modelo)
        return USOS_MAXIMOS_POR_DEFECTO if value is None else value

    def validate(self, attrs):
        inst = self.instance
        tipo = attrs.get("tipo", getattr(inst, "tipo", None))
        valor = attrs.get("valor", getattr(inst, "valor", None))
        errores = {}

        if tipo == Coupon.DiscountType.PORCENTAJE and valor is not None and valor > 100:
            errores["valor"] = "El porcentaje no puede ser mayor a 100."

        if inst is None and "valido_desde" not in attrs:
            attrs["valido_desde"] = timezone.now()
        desde = attrs.get("valido_desde", getattr(inst, "valido_desde", None))
        hasta = attrs.get("valido_hasta", getattr(inst, "valido_hasta", None))
        if desde and hasta and hasta <= desde:
            errores["valido_hasta"] = "La fecha de fin debe ser posterior a la de inicio."

        if inst is None and "usos_maximos" not in attrs:
            attrs["usos_maximos"] = USOS_MAXIMOS_POR_DEFECTO

        if errores:
            raise serializers.ValidationError(errores)
        return attrs
