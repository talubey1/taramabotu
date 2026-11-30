"""Türkçe sayı biçimlendirme yardımcıları (PDF, grafik ve Telegram için)."""
from __future__ import annotations

import numpy as np


def _tr(metin: str) -> str:
    return metin.replace(",", "§").replace(".", ",").replace("§", ".")


def gecerli(x) -> bool:
    try:
        return x is not None and np.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def fiyat(x) -> str:
    if not gecerli(x):
        return "-"
    x = float(x)
    a = abs(x)
    if a < 0.01:
        return _tr(f"{x:.8f}")
    if a < 1:
        return _tr(f"{x:.6f}")
    if a < 100:
        return _tr(f"{x:,.4f}")
    return _tr(f"{x:,.2f}")


def yuzde(x, isaret: bool = True, ondalik: int = 1) -> str:
    if not gecerli(x):
        return "-"
    deger = float(x) * 100
    metin = "%" + _tr(f"{abs(deger):.{ondalik}f}")
    if deger < 0 and round(abs(deger), ondalik) != 0:
        return "-" + metin
    return ("+" + metin) if isaret and deger > 0 else metin


def sayi(x, ondalik: int = 1) -> str:
    if not gecerli(x):
        return "-"
    return _tr(f"{float(x):,.{ondalik}f}")


def buyuk(x) -> str:
    """1.234.567.890 -> 1,23 mr"""
    if not gecerli(x):
        return "-"
    x = float(x)
    a = abs(x)
    for bolen, ek in ((1e12, "trn"), (1e9, "mr"), (1e6, "mn"), (1e3, "bin")):
        if a >= bolen:
            return _tr(f"{x / bolen:,.2f}") + " " + ek
    return _tr(f"{x:,.0f}")
