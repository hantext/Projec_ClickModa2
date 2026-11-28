"""Fuente única de verdad tributaria de ClickModa (regla "precio base + IVA").

- ``Product.precio_base`` es el precio SIN IVA.
- Al cliente se le muestra ``precio_con_iva = precio_base × (1 + tarifa/100)``.
- Por línea: ``base = precio_base × cantidad``; ``iva = base × tarifa/100``;
  ``total = base + iva``.
- Resumen: ``Subtotal = Σ base``; ``IVA = Σ iva``; ``Envío`` fijo (no gravado);
  ``Total = Subtotal + IVA + Envío``. El resumen es SIEMPRE la suma de las líneas.
- Redondeo: ``redondear`` (ROUND_HALF_UP al peso), aplicado por línea.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Iterable

IVA_TARIFA_GENERAL = 19
TARIFAS_IVA = (0, 5, 19)
ENVIO_FIJO = Decimal("12000")

CUPON_PORCENTAJE = "PORCENTAJE"
CUPON_VALOR = "VALOR"

_CERO = Decimal("0")
_CIEN = Decimal("100")


def redondear(valor) -> Decimal:
    """Única función de redondeo: ROUND_HALF_UP a pesos enteros (COP, 0 decimales)."""
    return Decimal(valor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def precio_con_iva(precio_base, tarifa=IVA_TARIFA_GENERAL) -> Decimal:
    """Precio que ve el cliente para una unidad."""
    base = Decimal(precio_base)
    return redondear(base + base * Decimal(tarifa) / _CIEN)


def iva_de_base(base, tarifa) -> Decimal:
    return redondear(Decimal(base) * Decimal(tarifa) / _CIEN)


@dataclass(frozen=True)
class LineaEntrada:
    precio_base: Decimal
    cantidad: int
    porcentaje_iva: int = IVA_TARIFA_GENERAL


@dataclass
class LineaFiscal:
    precio_base: Decimal
    cantidad: int
    porcentaje_iva: int
    precio_con_iva: Decimal  # unitario, sin cupón
    base_bruta: Decimal  # precio_base × cantidad
    total_bruto: Decimal  # total de la línea sin cupón (base_bruta + iva)
    descuento_base: Decimal  # base_bruta - base (reducción de la base gravable)
    base: Decimal  # base gravable neta
    iva: Decimal
    total: Decimal  # base + iva


@dataclass
class ResumenFiscal:
    lineas: list[LineaFiscal] = field(default_factory=list)
    subtotal_bruto: Decimal = _CERO  # Σ base_bruta
    subtotal: Decimal = _CERO  # Σ base (neta)
    iva: Decimal = _CERO  # Σ iva
    iva_por_tarifa: list[dict] = field(default_factory=list)
    envio: Decimal = _CERO
    descuento: Decimal = _CERO  # nominal del cupón (base para %, con IVA para valor fijo)
    descuento_con_iva: Decimal = _CERO  # ahorro real que percibe el cliente
    total: Decimal = _CERO  # subtotal + iva + envio


def _prorratear(monto: Decimal, pesos: list[Decimal]) -> list[Decimal]:
    """Reparte ``monto`` (entero) proporcional a ``pesos`` con el método del mayor residuo.

    La suma de las partes es exactamente ``monto``.
    """
    total_pesos = sum(pesos, _CERO)
    if monto <= 0 or total_pesos <= 0:
        return [_CERO for _ in pesos]
    crudos = [monto * p / total_pesos for p in pesos]
    partes = [c.quantize(Decimal("1"), rounding=ROUND_FLOOR) for c in crudos]
    faltante = int(monto - sum(partes, _CERO))
    orden = sorted(range(len(pesos)), key=lambda i: (crudos[i] - partes[i], pesos[i]), reverse=True)
    for i in orden[:faltante]:
        partes[i] += 1
    return partes


def calcular_resumen(lineas: Iterable[LineaEntrada], cupon=None, envio=ENVIO_FIJO) -> ResumenFiscal:
    """Calcula líneas y resumen fiscal.

    ``cupon`` es cualquier objeto con ``tipo`` ("PORCENTAJE" | "VALOR") y ``valor``,
    ya validado por quien llama (si no es válido, pasar ``None``).
    """
    entradas = list(lineas)
    resumen = ResumenFiscal()
    if not any(e.cantidad > 0 for e in entradas):
        return resumen

    brutas = []
    for e in entradas:
        base_bruta = redondear(Decimal(e.precio_base) * e.cantidad)
        iva_bruto = iva_de_base(base_bruta, e.porcentaje_iva)
        brutas.append((e, base_bruta, base_bruta + iva_bruto))

    tipo = getattr(cupon, "tipo", None) if cupon is not None else None
    valor = Decimal(getattr(cupon, "valor", 0) or 0) if cupon is not None else _CERO

    descuento_nominal = _CERO
    if tipo == CUPON_VALOR and valor > 0:
        total_sin_cupon = sum((t for _, _, t in brutas), _CERO)
        descuento_nominal = min(redondear(valor), total_sin_cupon)
        cuotas = _prorratear(descuento_nominal, [t for _, _, t in brutas])
    else:
        cuotas = [_CERO] * len(brutas)

    for (e, base_bruta, total_bruto), cuota in zip(brutas, cuotas):
        tarifa = int(e.porcentaje_iva)
        if tipo == CUPON_PORCENTAJE and valor > 0:
            desc = min(redondear(base_bruta * valor / _CIEN), base_bruta)
            descuento_nominal += desc
            base = base_bruta - desc
            iva = iva_de_base(base, tarifa)
        elif tipo == CUPON_VALOR and cuota > 0:
            neto = total_bruto - cuota
            base = redondear(neto * _CIEN / (_CIEN + tarifa))
            iva = neto - base
        else:
            base = base_bruta
            iva = total_bruto - base_bruta
        resumen.lineas.append(
            LineaFiscal(
                precio_base=Decimal(e.precio_base),
                cantidad=e.cantidad,
                porcentaje_iva=tarifa,
                precio_con_iva=precio_con_iva(e.precio_base, tarifa),
                base_bruta=base_bruta,
                total_bruto=total_bruto,
                descuento_base=base_bruta - base,
                base=base,
                iva=iva,
                total=base + iva,
            )
        )

    lin = resumen.lineas
    resumen.subtotal_bruto = sum((l.base_bruta for l in lin), _CERO)
    resumen.subtotal = sum((l.base for l in lin), _CERO)
    resumen.iva = sum((l.iva for l in lin), _CERO)
    resumen.envio = Decimal(envio)
    resumen.descuento = descuento_nominal
    resumen.descuento_con_iva = sum((l.total_bruto for l in lin), _CERO) - sum(
        (l.total for l in lin), _CERO
    )
    resumen.total = resumen.subtotal + resumen.iva + resumen.envio
    resumen.iva_por_tarifa = agrupar_por_tarifa(
        (l.porcentaje_iva, l.base, l.iva) for l in lin
    )
    return resumen


def agrupar_por_tarifa(filas: Iterable[tuple[int, Decimal, Decimal]]) -> list[dict]:
    """Agrupa (tarifa, base, iva) por tarifa, ordenado de mayor a menor tarifa."""
    grupos: dict[int, dict] = {}
    for tarifa, base, iva in filas:
        g = grupos.setdefault(int(tarifa), {"tarifa": int(tarifa), "base": _CERO, "iva": _CERO})
        g["base"] += Decimal(base)
        g["iva"] += Decimal(iva)
    return [grupos[t] for t in sorted(grupos, reverse=True)]
