# Migración ADITIVA: solo agrega columnas con default 0; no modifica datos existentes.

from django.db import migrations, models


def _decimal_cero():
    return models.DecimalField(decimal_places=0, default=0, max_digits=12)


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0002_order_stock_descontado"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="descuento_con_iva",
            field=_decimal_cero(),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="descuento_linea",
            field=_decimal_cero(),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="base_linea",
            field=_decimal_cero(),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="iva_linea",
            field=_decimal_cero(),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="total_linea",
            field=_decimal_cero(),
        ),
    ]
