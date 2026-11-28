import django_filters
from django.db.models import DecimalField, ExpressionWrapper, F, QuerySet, Value
from django.db.models.functions import Round
from rest_framework.filters import OrderingFilter

from .models import Product

# Nombre de la anotación con el precio que ve el cliente (precio base + IVA)
PRECIO_CLIENTE = "precio_con_iva_db"


def anotar_precio_con_iva(queryset: QuerySet) -> QuerySet:
    """Anota el precio al cliente en SQL, equivalente a ``core.taxes.precio_con_iva``.

    ROUND de PostgreSQL sobre numeric redondea la mitad alejándose de cero,
    que para precios positivos coincide con ROUND_HALF_UP.
    """
    return queryset.annotate(
        **{
            PRECIO_CLIENTE: ExpressionWrapper(
                Round(
                    F("precio_base") * (Value(100) + F("porcentaje_iva")) / Value(100)
                ),
                output_field=DecimalField(max_digits=14, decimal_places=0),
            )
        }
    )


class PrecioClienteOrderingFilter(OrderingFilter):
    """Permite ``ordering=precio_base`` / ``precio_con_iva`` ordenando por el precio con IVA."""

    alias = {"precio_base": PRECIO_CLIENTE, "precio_con_iva": PRECIO_CLIENTE}

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view) or []
        resultado = []
        for campo in ordering:
            desc = campo.startswith("-")
            nombre = campo.lstrip("-")
            nombre = self.alias.get(nombre, nombre)
            resultado.append(f"-{nombre}" if desc else nombre)
        return resultado


class ProductFilter(django_filters.FilterSet):
    seccion = django_filters.CharFilter(method="filter_seccion")
    category = django_filters.CharFilter(method="filter_category")
    size = django_filters.CharFilter(field_name="variantes__talla", lookup_expr="iexact")
    color = django_filters.CharFilter(field_name="variantes__color", lookup_expr="iexact")
    # Los filtros de precio usan el precio con IVA (el que ve el cliente)
    min_price = django_filters.NumberFilter(field_name=PRECIO_CLIENTE, lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name=PRECIO_CLIENTE, lookup_expr="lte")

    class Meta:
        model = Product
        fields = ["seccion", "category", "size", "color", "min_price", "max_price"]

    def filter_seccion(self, queryset, name, value):
        valor = (value or "").strip().upper()
        if not valor:
            return queryset
        if valor not in Product.Seccion.values:
            return queryset.none()
        return queryset.filter(seccion=valor)

    def filter_category(self, queryset, name, value):
        slugs = [s.strip() for s in value.split(",") if s.strip()]
        if not slugs:
            return queryset
        return queryset.filter(categoria__slug__in=slugs)

    def filter_queryset(self, queryset):
        return super().filter_queryset(queryset).distinct()