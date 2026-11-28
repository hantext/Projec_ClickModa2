from datetime import timedelta
from django.utils import timezone
from apps.coupons.models import Coupon
from django.core.management.base import BaseCommand
from apps.catalog.models import Category, Product, ProductVariant


class Command(BaseCommand):
    help = "Carga categorías y productos del prototipo de ClickModa"

    def handle(self, *args, **options):
        categorias_data = [
            ("Camisas", "camisas", 1),
            ("Vestidos", "vestidos", 2),
            ("Jeans", "jeans", 3),
            ("Chaquetas", "chaquetas", 4),
        ]
        cat_map = {}
        for nombre, slug, orden in categorias_data:
            cat, _ = Category.objects.update_or_create(
                slug=slug, defaults={"nombre": nombre, "orden": orden}
            )
            cat_map[slug] = cat

        productos_data = [
            {
                "nombre": "Camisa lino manga larga",
                "seccion": Product.Seccion.HOMBRE,
                "descripcion": "Camisa fresca en lino colombiano, corte regular ideal para clima cálido o templado.",
                "categoria": "camisas",
                "precio_base": 75000,  # base sin IVA
                "colores": ["Azul", "Blanco"],
                "tallas": ["S", "M", "L", "XL"],
            },
            {
                "nombre": "Vestido floral midi",
                "seccion": Product.Seccion.MUJER,
                "descripcion": "Vestido corte midi con caída fluida y estampado de temporada.",
                "categoria": "vestidos",
                "precio_base": 109000,  # base sin IVA
                "colores": ["Ámbar", "Blanco"],
                "tallas": ["XS", "S", "M", "L"],
            },
            {
                "nombre": "Jean slim fit",
                "seccion": Product.Seccion.MUJER,
                "descripcion": "Denim elástico de alta resistencia con lavado clásico hecho en Colombia.",
                "categoria": "jeans",
                "precio_base": 100000,  # base sin IVA
                "colores": ["Azul", "Negro"],
                "tallas": ["S", "M", "L", "XL"],
            },
            {
                "nombre": "Chaqueta bomber",
                "seccion": Product.Seccion.HOMBRE,
                "descripcion": "Chaqueta liviana impermeable con cierre metálico y bolsillos laterales.",
                "categoria": "chaquetas",
                "precio_base": 134000,  # base sin IVA
                "colores": ["Negro", "Azul"],
                "tallas": ["S", "M", "L", "XL"],
            },
            {
                "nombre": "Blusa satinada",
                "seccion": Product.Seccion.MUJER,
                "descripcion": "Blusa elegante de tacto suave, perfecta para oficina o eventos casuales.",
                "categoria": "camisas",
                "precio_base": 63000,  # base sin IVA
                "colores": ["Ámbar", "Blanco"],
                "tallas": ["XS", "S", "M", "L", "XL"],
            },
            {
                "nombre": "Pantalón cargo",
                "seccion": Product.Seccion.HOMBRE,
                "descripcion": "Pantalón en dril suave con bolsillos utilitarios y ajuste cómodo.",
                "categoria": "jeans",
                "precio_base": 84000,  # base sin IVA
                "colores": ["Azul", "Negro"],
                "tallas": ["S", "M", "L", "XL"],
            },
            {
                "nombre": "Camiseta básica",
                "seccion": Product.Seccion.NINOS,
                "descripcion": "Camiseta 100% algodón peruano peinado, cuello redondo reforzado.",
                "categoria": "camisas",
                "precio_base": 34000,  # base sin IVA
                "colores": ["Blanco", "Negro", "Azul"],
                "tallas": ["XS", "S", "M", "L", "XL"],
            },
            {
                "nombre": "Falda plisada",
                "seccion": Product.Seccion.MUJER,
                "descripcion": "Falda midi plisada de tiro alto con cintura elástica cómoda.",
                "categoria": "vestidos",
                "precio_base": 71000,  # base sin IVA
                "colores": ["Ámbar", "Negro"],
                "tallas": ["XS", "S", "M", "L"],
            },
            {
                "nombre": "Chaqueta denim clásica",
                "seccion": Product.Seccion.NINOS,
                "descripcion": "Chaqueta en mezclilla gruesa para combinar en cualquier ocasión.",
                "categoria": "chaquetas",
                "precio_base": 126000,  # base sin IVA
                "colores": ["Azul"],
                "tallas": ["S", "M", "L"],
            },
            {
                "nombre": "Camisa oxford oversize",
                "seccion": Product.Seccion.HOMBRE,
                "descripcion": "Corte relajado en tejido oxford transpirable.",
                "categoria": "camisas",
                "precio_base": 80000,  # base sin IVA
                "colores": ["Blanco", "Azul"],
                "tallas": ["XS", "S", "M", "L"],
            },
        ]

        for idx, item in enumerate(productos_data, start=1):
            prod, _ = Product.objects.update_or_create(
                nombre=item["nombre"],
                defaults={
                    "descripcion": item["descripcion"],
                    "categoria": cat_map[item["categoria"]],
                    "seccion": item["seccion"],
                    "precio_base": item["precio_base"],
                    "porcentaje_iva": 19,
                    "activo": True,
                },
            )
            # Sin imágenes de prueba: el catálogo muestra el marcador "CLICKMODA".
            for color_nombre in item["colores"]:
                for talla in item["tallas"]:
                    sku = f"CM-{idx:02d}-{color_nombre[:2].upper()}-{talla}"
                    ProductVariant.objects.update_or_create(
                        sku=sku,
                        defaults={
                            "producto": prod,
                            "talla": talla,
                            "color": color_nombre,
                            "stock": 10,
                        },
                    )

        self.stdout.write(self.style.SUCCESS("Catálogo poblado correctamente (10 prendas)."))


        # cupones de prueba
        ahora = timezone.now()
        Coupon.objects.update_or_create(
            codigo="CLICK10",
            defaults={
                "tipo": Coupon.DiscountType.PORCENTAJE,
                "valor": 10,
                "valido_desde": ahora - timedelta(days=1),
                "valido_hasta": ahora + timedelta(days=90),
                "usos_maximos": 100,
                "activo": True,
            },
        )
        Coupon.objects.update_or_create(
            codigo="MODA20",
            defaults={
                "tipo": Coupon.DiscountType.VALOR,
                "valor": 20000,
                "valido_desde": ahora - timedelta(days=1),
                "valido_hasta": ahora + timedelta(days=90),
                "usos_maximos": 50,
                "activo": True,
            },
        )
        self.stdout.write(self.style.SUCCESS("Cupones CLICK10 (10%) y MODA20 ($20.000) listos."))








