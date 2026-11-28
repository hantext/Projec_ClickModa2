from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, generics, permissions

from .filters import (
    PRECIO_CLIENTE,
    PrecioClienteOrderingFilter,
    ProductFilter,
    anotar_precio_con_iva,
)
from .models import Category, Product
from .serializers import CategorySerializer, ProductSerializer


class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        PrecioClienteOrderingFilter,
    ]
    filterset_class = ProductFilter
    search_fields = ["nombre", "descripcion"]
    # precio_base y precio_con_iva se ordenan por el precio con IVA (ver filtro)
    ordering_fields = ["creado_en", "precio_base", "precio_con_iva", PRECIO_CLIENTE]
    ordering = ["-creado_en"]

    def get_queryset(self):
        return anotar_precio_con_iva(
            Product.objects.filter(activo=True)
            .select_related("categoria")
            .prefetch_related("variantes", "imagenes")
        )


class ProductDetailView(generics.RetrieveAPIView):
    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        return (
            Product.objects.filter(activo=True)
            .select_related("categoria")
            .prefetch_related("variantes", "imagenes")
        )