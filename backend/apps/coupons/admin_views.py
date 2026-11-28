from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.core.permissions import IsAdminRole

from .admin_serializers import AdminCouponSerializer
from .models import Coupon


class AdminCouponListCreateView(generics.ListCreateAPIView):
    serializer_class = AdminCouponSerializer
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        queryset = Coupon.objects.order_by("-id")
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            queryset = queryset.filter(codigo__icontains=search)
        return queryset


class AdminCouponDetailView(generics.RetrieveUpdateAPIView):
    """Ver y editar. Activar/desactivar = PATCH {"activo": ...}. No se borran cupones."""

    serializer_class = AdminCouponSerializer
    permission_classes = [IsAuthenticated, IsAdminRole]
    http_method_names = ["get", "patch", "head", "options"]
    queryset = Coupon.objects.all()
