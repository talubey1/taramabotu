"""
Sinyaller, puanlama, destek/direnç ve stop/hedef hesapları.

Teknik Puan (0-100) her mum için hesaplanır; böylece canlı tarama ile
backtest aynı kuralı kullanır.

  Trend     (35): Fiyat>EMA200 (10), EMA50>EMA200 (8), EMA21>EMA50 (7),
                  Fiyat>EMA21 (5), ADX>20 ve +DI>-DI (5)
  Momentum  (30): MACD>Sinyal (8), MACD histogramı artıyor (4), MACD>0 (4),
                  RSI 50-70 (10) / 40-50 (5) / 70-80 (4), RSI yükseliyor (4)
  Hacim     (15): Yükselen mumda RVOL≥1,5 (7) / ≥1 (3), OBV > OBV EMA20 (8)
  Sinyal    (20): Yeni MACD AL kesişimi (6), RSI 30 veya 50'yi yukarı kesti (3),
                  Bollinger %B 0,5-1 (3), Hacimli direnç kırılımı (8)
  Cezalar       : RSI>80 (-8), Fiyat EMA21'in 3 ATR üstünde (-5),
                  Yeni MACD SAT kesişimi (-6), Hacimli destek kırılımı (-8)
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def kesisim_yukari(a: pd.Series, b) -> pd.Series:
    b_onceki = b.shift(1) if isinstance(b, pd.Series) else b
    return (a > b) & (a.shift(1) <= b_onceki)


def kesisim_asagi(a: pd.Series, b) -> pd.Series:
    b_onceki = b.shift(1) if isinstance(b, pd.Series) else b
    return (a < b) & (a.shift(1) >= b_onceki)


def son_n(olay: pd.Series, n: int) -> pd.Series:
    """Olay son n mum içinde gerçekleşti mi?"""
    return olay.astype(float).rolling(n, min_periods=1).max() > 0


# (metin, yön, pencere çarpanı)
OLAY_TANIM = {
    "MACD_AL": ("MACD AL kesişimi", +1, 1),
    "MACD_SAT": ("MACD SAT kesişimi", -1, 1),
    "GOLDEN": ("Golden Cross (EMA50↑EMA200)", +1, 3),
    "DEATH": ("Death Cross (EMA50↓EMA200)", -1, 3),
    "EMA_KISA_AL": ("EMA9 EMA21'i yukarı kesti", +1, 1),
    "EMA_KISA_SAT": ("EMA9 EMA21'i aşağı kesti", -1, 1),
    "EMA200_UST": ("Fiyat EMA200 üstüne çıktı", +1, 1),
    "EMA200_ALT": ("Fiyat EMA200 altına indi", -1, 1),
    "RSI_DIP_DONUS": ("RSI 30'u yukarı kesti (dipten dönüş)", +1, 1),
    "RSI_TEPE_DONUS": ("RSI 70'i aşağı kesti (tepeden dönüş)", -1, 1),
    "BB_ALT_DONUS": ("Bollinger alt banttan dönüş", +1, 1),
    "BB_UST_KIRILIM": ("Bollinger üst bandı aşıldı", 0, 1),
    "KIRILIM_YUKARI": ("Hacimli direnç kırılımı", +1, 1),
    "KIRILIM_ASAGI": ("Hacimli destek kırılımı", -1, 1),
    "YUKSEK_HACIM": ("Yüksek hacim (RVOL≥2)", 0, 1),
}


def olaylar(d: pd.DataFrame) -> pd.DataFrame:
    c, r = d["Close"], d["RSI"]
    o = pd.DataFrame(index=d.index)
    o["MACD_AL"] = kesisim_yukari(d["MACD"], d["MACD_SINYAL"])
    o["MACD_SAT"] = kesisim_asagi(d["MACD"], d["MACD_SINYAL"])
    o["GOLDEN"] = kesisim_yukari(d["EMA50"], d["EMA200"])
    o["DEATH"] = kesisim_asagi(d["EMA50"], d["EMA200"])
    o["EMA_KISA_AL"] = kesisim_yukari(d["EMA9"], d["EMA21"])
    o["EMA_KISA_SAT"] = kesisim_asagi(d["EMA9"], d["EMA21"])
    o["EMA200_UST"] = kesisim_yukari(c, d["EMA200"])
    o["EMA200_ALT"] = kesisim_asagi(c, d["EMA200"])
    o["RSI_DIP_DONUS"] = kesisim_yukari(r, 30)
    o["RSI_TEPE_DONUS"] = kesisim_asagi(r, 70)
    o["BB_ALT_DONUS"] = kesisim_yukari(c, d["BB_ALT"])
    o["BB_UST_KIRILIM"] = kesisim_yukari(c, d["BB_UST"])
    o["KIRILIM_YUKARI"] = (c > d["ONCEKI_ZIRVE"]) & (d["RVOL"] >= 1.5)
    o["KIRILIM_ASAGI"] = (c < d["ONCEKI_DIP"]) & (d["RVOL"] >= 1.5)
    o["YUKSEK_HACIM"] = d["RVOL"] >= 2.0
    return o


def puan_serisi(d: pd.DataFrame, o: pd.DataFrame, A) -> pd.Series:
    c, r = d["Close"], d["RSI"]
    # 200 mumdan kısa geçmişte EMA200 yerine EMA50 kullanılır
    uzun = d["EMA200"].where(d["EMA200"].notna(), d["EMA50"])
    w = A.SINYAL_PENCERESI
    p = pd.Series(0.0, index=d.index)

    # Trend (35)
    p += 10 * (c > uzun)
    p += 8 * (d["EMA50"] > uzun)
    p += 7 * (d["EMA21"] > d["EMA50"])
    p += 5 * (c > d["EMA21"])
    p += 5 * ((d["ADX"] > 20) & (d["ARTI_DI"] > d["EKSI_DI"]))

    # Momentum (30)
    p += 8 * (d["MACD"] > d["MACD_SINYAL"])
    p += 4 * (d["MACD_HIST"] > d["MACD_HIST"].shift(1))
    p += 4 * (d["MACD"] > 0)
    p += np.select([(r >= 50) & (r <= 70), (r >= 40) & (r < 50), (r > 70) & (r <= 80)], [10, 5, 4], 0)
    p += 4 * (r > r.shift(3))

    # Hacim (15)
    yukselen = c > c.shift(1)
    p += np.where((d["RVOL"] >= 1.5) & yukselen, 7, np.where((d["RVOL"] >= 1.0) & yukselen, 3, 0))
    p += 8 * (d["OBV"] > d["OBV_EMA"])

    # Sinyal (20)
    p += 6 * son_n(o["MACD_AL"], w)
    p += 3 * son_n(o["RSI_DIP_DONUS"] | kesisim_yukari(r, 50), w)
    p += 3 * ((d["BB_YUZDE"] >= 0.5) & (d["BB_YUZDE"] <= 1.0))
    p += 8 * son_n(o["KIRILIM_YUKARI"], w)

    # Cezalar
    p -= 8 * (r > 80)
    p -= 5 * (c > d["EMA21"] + 3 * d["ATR"])
    p -= 6 * son_n(o["MACD_SAT"], w)
    p -= 8 * son_n(o["KIRILIM_ASAGI"], w)

    gecerli = d["MACD_SINYAL"].notna() & d["RSI"].notna() & d["ADX"].notna() & d["EMA50"].notna()
    return p.clip(0, 100).where(gecerli)


def karar(puan, A) -> str:
    if puan is None or not np.isfinite(puan):
        return "VERİ YOK"
    if puan >= A.GUCLU_AL:
        return "GÜÇLÜ AL"
    if puan >= A.AL:
        return "AL"
    if puan <= A.GUCLU_SAT:
        return "GÜÇLÜ SAT"
    if puan <= A.SAT:
        return "SAT"
    return "NÖTR"


def trend_etiketi(s: pd.Series) -> str:
    c, e50, e200 = s["Close"], s["EMA50"], s["EMA200"]
    if not np.isfinite(e50):
        return "Belirsiz"
    if np.isfinite(e200):
        if c > e50 > e200:
            return "Güçlü Yükseliş"
        if c < e50 < e200:
            return "Güçlü Düşüş"
        if c > e200:
            return "Yükseliş"
        if c < e200:
            return "Düşüş"
        return "Yatay"
    return "Yükseliş" if c > e50 else "Düşüş"


TEYIT_KOLONLARI = {"MACD_AL", "MACD_SAT", "EMA_KISA_AL", "RSI_DIP_DONUS", "BB_ALT_DONUS",
                   "VWAP_UST", "VWAP_ALT", "ORB_YUKARI", "ORB_ASAGI", "PDH_KIRILIM", "PDL_KIRILIM"}


def sinyal_metinleri(d: pd.DataFrame, o: pd.DataFrame, A, tanim: dict | None = None) -> tuple[list[str], int]:
    """Son mumlardaki olayları okunur metne çevirir. Dönüş: (metinler, yön toplamı)"""
    w = A.SINYAL_PENCERESI
    n = len(d)
    metinler, yon = [], 0
    for kolon, (metin, y, carpan) in (tanim or OLAY_TANIM).items():
        bas = max(0, n - w * carpan)
        seri = o[kolon].iloc[bas:].to_numpy(dtype=bool)
        if not seri.any():
            continue
        son_idx = bas + int(np.flatnonzero(seri)[-1])
        once = n - 1 - son_idx
        ek = "bu mum" if once == 0 else f"{once} mum önce"
        if kolon in TEYIT_KOLONLARI:
            rv = d["RVOL"].iloc[son_idx]
            if np.isfinite(rv) and rv >= 1.2:
                ek += ", hacim teyitli"
        metinler.append(f"{metin} ({ek})")
        yon += y

    s = d.iloc[-1]
    if s["RSI"] > 70:
        metinler.append(f"RSI aşırı alım ({s['RSI']:.0f})")
    elif s["RSI"] < 30:
        metinler.append(f"RSI aşırı satım ({s['RSI']:.0f})")
    if bool(s.get("BB_SIKISMA", False)):
        metinler.append("Bollinger sıkışması (sert hareket beklentisi)")
    if np.isfinite(s["ADX"]) and s["ADX"] >= 25:
        yon_txt = "yukarı" if s["ARTI_DI"] > s["EKSI_DI"] else "aşağı"
        metinler.append(f"Güçlü trend {yon_txt} (ADX {s['ADX']:.0f})")
    return metinler, yon


def destek_direnc(d: pd.DataFrame, A) -> tuple[list[tuple[float, int]], list[tuple[float, int]]]:
    """Pivot tepe/diplerden kümelenmiş destek ve direnç seviyeleri. [(seviye, dokunma), ...]"""
    son = d.iloc[-A.DESTEK_DIRENC_GERIYE:]
    k = A.PIVOT_GENISLIK
    pencere = 2 * k + 1
    pivot_tepe = son["High"][son["High"] == son["High"].rolling(pencere, center=True).max()]
    pivot_dip = son["Low"][son["Low"] == son["Low"].rolling(pencere, center=True).min()]
    seviyeler = sorted(list(pivot_tepe.values) + list(pivot_dip.values))
    if not seviyeler:
        return [], []

    fiyat = float(d["Close"].iloc[-1])
    atr_son = float(d["ATR"].iloc[-1]) if np.isfinite(d["ATR"].iloc[-1]) else fiyat * 0.02
    tolerans = max(0.5 * atr_son, fiyat * 0.005)

    kumeler: list[list[float]] = []
    for s in seviyeler:
        if kumeler and s - kumeler[-1][-1] <= tolerans:
            kumeler[-1].append(s)
        else:
            kumeler.append([s])
    merkezler = [(float(np.mean(k_)), len(k_)) for k_ in kumeler]
    destek = sorted([m for m in merkezler if m[0] < fiyat * 0.998], key=lambda x: -x[0])
    direnc = sorted([m for m in merkezler if m[0] > fiyat * 1.002], key=lambda x: x[0])
    return destek[:3], direnc[:3]


def stop_hedef(fiyat: float, atr_son: float, destek1: float | None, A) -> dict:
    if not (np.isfinite(atr_son) and atr_son > 0):
        return {}
    adaylar = [fiyat - A.ATR_STOP_CARPANI * atr_son]
    if destek1 is not None:
        destek_stop = destek1 - 0.25 * atr_son
        if fiyat - destek_stop >= 1.0 * atr_son:
            adaylar.append(destek_stop)
    stop = max(adaylar)
    risk = fiyat - stop
    h1 = fiyat + A.HEDEF_R[0] * risk
    h2 = fiyat + A.HEDEF_R[1] * risk
    return {"stop": stop, "risk": risk, "hedef1": h1, "hedef2": h2,
            "stop_yuzde": stop / fiyat - 1, "hedef1_yuzde": h1 / fiyat - 1, "hedef2_yuzde": h2 / fiyat - 1}


def degisim(c: pd.Series, gun: int) -> float:
    hedef = c.index[-1] - pd.Timedelta(days=gun)
    onceki = c[c.index <= hedef]
    if len(onceki) == 0:
        return np.nan
    return float(c.iloc[-1] / onceki.iloc[-1] - 1)


def goreli_guc(c: pd.Series, endeks: pd.Series | None, gun: int = 90) -> float:
    if endeks is None or len(endeks) < 2:
        return np.nan
    r = degisim(c, gun)
    e = endeks[endeks.index <= c.index[-1]]
    if len(e) < 2:
        return np.nan
    re = degisim(e, gun)
    if not (np.isfinite(r) and np.isfinite(re)):
        return np.nan
    return float((1 + r) / (1 + re) - 1)
