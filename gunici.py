"""
GÜN İÇİ (DAY TRADE) MODU
========================
15 dakikalık (ayarlanabilir) mumlarla tarama, gün içi göstergeler, long/short sinyaller,
seans sonu kapatmalı backtest ve yeni sinyallerde anlık Telegram bildirimi.

Gün İçi Puan (0-100) — yüksek puan yükseliş, düşük puan düşüş yönünde uyum demektir:
  Trend    (35): Fiyat>VWAP (10), EMA9>EMA21 (7), Fiyat>EMA50 (5), üst zaman dilimi (1 saat)
                 trendi yukarı (8), ADX>20 ve +DI>-DI (5)
  Momentum (25): MACD>Sinyal (7), histogram artıyor (4), RSI 50-70 (10) / 40-50 (4) / 70-80 (4),
                 RSI yükseliyor (4)
  Hacim    (20): Gün içi kümülatif RVOL ≥1,5 (8) / ≥1 (4), yükselen mumda RVOL≥1,5 (6), OBV yukarı (6)
  Kurulum  (20): Açılış aralığı (ORB) veya 20 mum zirvesi hacimli kırılımı (8), VWAP'ı yukarı kesme (6),
                 önceki gün zirvesini aşma (6)
  Cezalar      : RSI>80 (-8), fiyat VWAP'ın 3 ATR üstünde (-6), MACD SAT kesişimi (-6),
                 hacimli VWAP kaybı (-6), ORB / 20 mum dibi aşağı kırılımı (-6)
"""
from __future__ import annotations

import json
import logging
import os
import time

import numpy as np
import pandas as pd

import bicim
import indikatorler as ind
import sinyaller as sig
import veri

log = logging.getLogger("tarama")

ARALIK_DK = {"5m": 5, "15m": 15, "30m": 30, "1h": 60, "60m": 60}
PIYASA_AD = {"bist": "BIST", "abd": "ABD", "kripto": "Kripto"}

GUNICI_OLAY_TANIM = {
    "ORB_YUKARI": ("Açılış aralığı (ORB) yukarı kırıldı", +1, 1),
    "ORB_ASAGI": ("Açılış aralığı (ORB) aşağı kırıldı", -1, 1),
    "VWAP_UST": ("Fiyat VWAP üstüne çıktı", +1, 1),
    "VWAP_ALT": ("Fiyat VWAP altına indi", -1, 1),
    "PDH_KIRILIM": ("Önceki gün zirvesi aşıldı", +1, 2),
    "PDL_KIRILIM": ("Önceki gün dibi kırıldı", -1, 2),
}
for _k in ("MACD_AL", "MACD_SAT", "EMA_KISA_AL", "EMA_KISA_SAT", "RSI_DIP_DONUS", "RSI_TEPE_DONUS",
           "BB_ALT_DONUS", "KIRILIM_YUKARI", "KIRILIM_ASAGI", "YUKSEK_HACIM"):
    GUNICI_OLAY_TANIM[_k] = sig.OLAY_TANIM[_k]

GUNICI_KOLONLAR = [
    "Piyasa", "Sembol", "Ad", "Fiyat", "Tarih", "Son Mum %", "Gün Değişim %", "Gap %",
    "Genel Puan", "Teknik Puan", "Temel Puan", "Karar", "Yön", "Sinyal Durumu", "Trend", "Sinyaller",
    "VWAP", "VWAP Uzaklık %", "ORB Üst", "ORB Alt", "Önceki Gün Yüksek", "Önceki Gün Düşük",
    "Pivot", "R1", "S1", "Gün İçi RVOL", "RSI", "MACD", "ADX", "RVOL", "ATR %", "Üst Zaman Trend",
    "Destek 1", "Direnç 1", "Stop", "Stop %", "Hedef 1", "Hedef 1 %", "Hedef 2", "Direnç R/R",
    "Ort. İşlem Hacmi", "Likidite", "BT İşlem", "BT Kazanma %", "BT Ort. Getiri", "BT Toplam Getiri",
    "BT Maks. Düşüş", "BT Kâr Faktörü", "Temel Yorum", "Kaynak",
]


# ---------------------------------------------------------------------------
# Zaman ve seans yardımcıları
# ---------------------------------------------------------------------------
def aralik_dk(aralik: str) -> int:
    try:
        return ARALIK_DK[aralik.lower()]
    except KeyError:
        raise ValueError(f"Gün içi mod için desteklenmeyen zaman dilimi: {aralik} (5m, 15m, 30m, 1h)")


def _saat(metin: str) -> pd.Timedelta:
    s, d = metin.split(":")
    return pd.Timedelta(hours=int(s), minutes=int(d))


def saat_dilimi(piyasa: str, A) -> str:
    return "UTC" if piyasa == "kripto" else A.SEANSLAR[piyasa][0]


def seans(piyasa: str, A):
    if piyasa == "kripto":
        return "UTC", None, None
    tz, bas, bit = A.SEANSLAR[piyasa]
    return tz, _saat(bas), _saat(bit)


def simdi(tz: str) -> pd.Timestamp:
    return pd.Timestamp.now(tz=tz).tz_localize(None)


def piyasa_acik_mi(piyasa: str, A, an: pd.Timestamp | None = None, dk: int = 15) -> bool:
    """Seans saatinde mi? (ilk mum kapandıktan sonra, kapanıştan kısa süre sonrasına kadar)"""
    if piyasa == "kripto":
        return True
    tz, bas, bit = seans(piyasa, A)
    t = an if an is not None else simdi(tz)
    if t.weekday() >= 5:
        return False
    gecikme = pd.Timedelta(minutes=A.VERI_GECIKMESI_DK.get(piyasa, 0))
    gun = t.normalize()
    return gun + bas + pd.Timedelta(minutes=dk) + gecikme <= t <= gun + bit + gecikme + pd.Timedelta(minutes=2 * dk)


def kapanmamis_at(df: pd.DataFrame | None, piyasa: str, dk: int, A) -> pd.DataFrame | None:
    """Henüz kapanmamış (veya gecikme yüzünden eksik) son mumları atar."""
    if df is None or not len(df):
        return df
    sinir = simdi(saat_dilimi(piyasa, A)) - pd.Timedelta(minutes=A.VERI_GECIKMESI_DK.get(piyasa, 0))
    return df[df.index + pd.Timedelta(minutes=dk) <= sinir]


# ---------------------------------------------------------------------------
# Gün içi göstergeler
# ---------------------------------------------------------------------------
def seans_ekle(d: pd.DataFrame, piyasa: str, dk: int, A) -> tuple[pd.DataFrame, float]:
    idx = d.index
    gun = idx.normalize()
    d["SEANS"] = gun
    s = d["SEANS"]
    d["SEANS_BAR"] = s.groupby(s).cumcount().to_numpy()

    # VWAP (her seans başında sıfırlanır)
    tp = (d["High"] + d["Low"] + d["Close"]) / 3
    kum_pv = (tp * d["Volume"]).groupby(gun).cumsum()
    kum_v = d["Volume"].groupby(gun).cumsum()
    d["VWAP"] = (kum_pv / kum_v.replace(0, np.nan)).fillna(d["Close"])

    # Önceki gün seviyeleri, pivot ve gap
    g = d.groupby("SEANS").agg(GO=("Open", "first"), GH=("High", "max"), GL=("Low", "min"), GC=("Close", "last"))
    onceki = g.shift(1)
    d["PDH"] = s.map(onceki["GH"])
    d["PDL"] = s.map(onceki["GL"])
    d["PDC"] = s.map(onceki["GC"])
    pivot = (d["PDH"] + d["PDL"] + d["PDC"]) / 3
    d["PIVOT"], d["R1"], d["S1"] = pivot, 2 * pivot - d["PDL"], 2 * pivot - d["PDH"]
    d["GAP"] = s.map(g["GO"] / onceki["GC"] - 1)
    d["GUN_DEGISIM"] = d["Close"] / d["PDC"] - 1

    # Açılış aralığı (ORB), seans sonu ve giriş yasağı (sadece hisseler)
    zaman = idx - gun
    bar_sonu = zaman + pd.Timedelta(minutes=dk)
    if piyasa != "kripto":
        _, bas, bit = seans(piyasa, A)
        orb_bit = bas + pd.Timedelta(minutes=A.ACILIS_ARALIGI_DK)
        orb_maske = np.asarray((zaman >= bas) & (zaman < orb_bit))
        orb = d[orb_maske].groupby("SEANS").agg(OH=("High", "max"), OL=("Low", "min"))
        tamam = np.asarray(zaman >= orb_bit)
        d["ORB_UST"] = s.map(orb["OH"]).where(tamam)
        d["ORB_ALT"] = s.map(orb["OL"]).where(tamam)
        d["GIRIS_YASAK"] = np.asarray(bar_sonu >= bit - pd.Timedelta(minutes=A.SON_GIRIS_DK))
        sonraki_farkli = (s != s.shift(-1)).to_numpy().copy()
        sonraki_farkli[-1] = False  # canlı son mum: saate göre karar verilir
        d["SON_BAR"] = np.asarray(bar_sonu >= bit) | sonraki_farkli
    else:
        d["ORB_UST"] = np.nan
        d["ORB_ALT"] = np.nan
        d["GIRIS_YASAK"] = False
        d["SON_BAR"] = False

    # Gün içi kümülatif RVOL: bugüne kadarki hacim / önceki 10 seansın aynı saatteki ortalaması
    kum = kum_v.to_numpy()
    bar_no = d["SEANS_BAR"].to_numpy()
    tablo = pd.DataFrame({"s": gun, "i": bar_no, "k": kum})
    piv = tablo.pivot_table(index="s", columns="i", values="k", aggfunc="last")
    ort = piv.shift(1).rolling(10, min_periods=3).mean()
    beklenen = ort.to_numpy()[ort.index.get_indexer(gun), ort.columns.get_indexer(bar_no)]
    d["GUNICI_RVOL"] = kum / np.where(beklenen > 0, beklenen, np.nan)

    # Üst zaman dilimi trendi (15 dk için 1 saat, 1 saat için 4 saat). Sadece kapanmış üst mumlar kullanılır.
    kural = "4h" if dk >= 60 else "1h"
    h = d[["Open", "High", "Low", "Close", "Volume"]].resample(kural).agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna(subset=["Close"])
    e21, e50 = ind.ema(h["Close"], 21), ind.ema(h["Close"], 50)
    trend = ((e21 > e50) & (h["Close"] > e50)).astype(float).where(e50.notna())
    d["UST_TREND"] = trend.shift(1).reindex(d.index, method="ffill")

    tutar = d["QuoteVolume"] if "QuoteVolume" in d.columns else d["Close"] * d["Volume"]
    gunluk = tutar.groupby(gun).sum()
    tam = gunluk.iloc[:-1] if len(gunluk) > 1 else gunluk
    return d, float(tam.tail(5).mean()) if len(tam) else np.nan


def olaylar_gunici(d: pd.DataFrame) -> pd.DataFrame:
    o = sig.olaylar(d)
    c = d["Close"]

    def ilk_kez_ust(seviye):
        return (c > seviye) & ~(c.shift(1) > seviye.shift(1))

    def ilk_kez_alt(seviye):
        return (c < seviye) & ~(c.shift(1) < seviye.shift(1))

    o["VWAP_UST"] = sig.kesisim_yukari(c, d["VWAP"])
    o["VWAP_ALT"] = sig.kesisim_asagi(c, d["VWAP"])
    o["ORB_YUKARI"] = ilk_kez_ust(d["ORB_UST"]) & (d["RVOL"] >= 1.2)
    o["ORB_ASAGI"] = ilk_kez_alt(d["ORB_ALT"]) & (d["RVOL"] >= 1.2)
    o["PDH_KIRILIM"] = ilk_kez_ust(d["PDH"])
    o["PDL_KIRILIM"] = ilk_kez_alt(d["PDL"])
    return o


def puan_gunici(d: pd.DataFrame, o: pd.DataFrame, A) -> pd.Series:
    c, r, v = d["Close"], d["RSI"], d["VWAP"]
    w = A.SINYAL_PENCERESI
    p = pd.Series(0.0, index=d.index)
    # Trend (35)
    p += 10 * (c > v)
    p += 7 * (d["EMA9"] > d["EMA21"])
    p += 5 * (c > d["EMA50"])
    p += 8 * (d["UST_TREND"] > 0.5)
    p += 5 * ((d["ADX"] > 20) & (d["ARTI_DI"] > d["EKSI_DI"]))
    # Momentum (25)
    p += 7 * (d["MACD"] > d["MACD_SINYAL"])
    p += 4 * (d["MACD_HIST"] > d["MACD_HIST"].shift(1))
    p += np.select([(r >= 50) & (r <= 70), (r >= 40) & (r < 50), (r > 70) & (r <= 80)], [10, 4, 4], 0)
    p += 4 * (r > r.shift(3))
    # Hacim (20)
    gr = d["GUNICI_RVOL"]
    p += np.where(gr >= 1.5, 8, np.where(gr >= 1.0, 4, 0))
    p += 6 * ((d["RVOL"] >= 1.5) & (c > c.shift(1)))
    p += 6 * (d["OBV"] > d["OBV_EMA"])
    # Kurulum (20)
    p += 8 * sig.son_n(o["ORB_YUKARI"] | o["KIRILIM_YUKARI"], w)
    p += 6 * sig.son_n(o["VWAP_UST"], w)
    p += 6 * sig.son_n(o["PDH_KIRILIM"], w)
    # Cezalar
    p -= 8 * (r > 80)
    p -= 6 * (c > v + 3 * d["ATR"])
    p -= 6 * sig.son_n(o["MACD_SAT"], w)
    p -= 6 * sig.son_n(o["VWAP_ALT"] & (d["RVOL"] >= 1.5), w)
    p -= 6 * sig.son_n(o["ORB_ASAGI"] | o["KIRILIM_ASAGI"], w)
    gecerli = d["MACD_SINYAL"].notna() & d["RSI"].notna() & d["ADX"].notna() & d["EMA50"].notna()
    return p.clip(0, 100).where(gecerli)


def trend_gunici(s: pd.Series) -> str:
    yukari, kisa = s["Close"] > s["VWAP"], s["EMA9"] > s["EMA21"]
    ust = s["UST_TREND"]
    if yukari and kisa and ust == 1:
        return "Güçlü Yükseliş"
    if not yukari and not kisa and ust == 0:
        return "Güçlü Düşüş"
    return "Yükseliş" if yukari else "Düşüş"


def seviye_stop(giris: float, atr_: float, yon: int, alt: np.ndarray, ust: np.ndarray, A) -> float:
    """ATR stop; yakında VWAP/ORB/önceki gün/pivot seviyesi varsa (en az 0,75 ATR uzakta) onun hemen ötesi."""
    k = A.GUNICI_ATR_STOP
    if yon == 1:
        stop = giris - k * atr_
        adaylar = [x - 0.25 * atr_ for x in alt if np.isfinite(x) and x < giris]
        adaylar = [x for x in adaylar if giris - x >= 0.75 * atr_ and x > stop]
        return max(adaylar) if adaylar else stop
    stop = giris + k * atr_
    adaylar = [x + 0.25 * atr_ for x in ust if np.isfinite(x) and x > giris]
    adaylar = [x for x in adaylar if x - giris >= 0.75 * atr_ and x < stop]
    return min(adaylar) if adaylar else stop


ALT_SEVIYELER = ["VWAP", "ORB_ALT", "PDL", "S1", "PIVOT"]
UST_SEVIYELER = ["VWAP", "ORB_UST", "PDH", "R1", "PIVOT"]


# ---------------------------------------------------------------------------
# Gün içi backtest (long + isteğe bağlı short, seans sonu kapatma)
# ---------------------------------------------------------------------------
def backtest_gunici(d: pd.DataFrame, puan: pd.Series, piyasa: str, A) -> tuple[dict, list[dict]]:
    o, h, l, c = (d[k].to_numpy(dtype=float) for k in ("Open", "High", "Low", "Close"))
    atr = d["ATR"].to_numpy(dtype=float)
    vw = d["VWAP"].to_numpy(dtype=float)
    alt = d[ALT_SEVIYELER].to_numpy(dtype=float)
    ust = d[UST_SEVIYELER].to_numpy(dtype=float)
    yasak = d["GIRIS_YASAK"].to_numpy(dtype=bool)
    son = d["SON_BAR"].to_numpy(dtype=bool)
    seans_ = d["SEANS"].to_numpy()
    p = puan.to_numpy(dtype=float)
    tarih = d.index
    n = len(d)
    G, C = A.GUNICI_GIRIS_PUANI, A.GUNICI_CIKIS_PUANI
    short_ok = A.GUNICI_SHORT.get(piyasa, False)
    gun_sonu = A.GUN_SONU_KAPAT and piyasa != "kripto"
    R, maks, kom, kayma = A.GUNICI_HEDEF_R[0], A.GUNICI_MAKS_MUM, A.KOMISYON, A.KAYMA

    gecerli = np.flatnonzero(np.isfinite(p) & np.isfinite(atr))
    if len(gecerli) < 30:
        return {"İşlem Sayısı": 0, "Not": "Yetersiz veri", "Bekleyen": None, "Açık Pozisyon": None}, []
    bas = int(gecerli[0]) + 1

    islemler: list[dict] = []
    pos = None
    bekleyen = None
    sermaye = 1.0
    ozs = np.full(n, np.nan)
    piyasada = 0

    def kapat(j, fiyat, neden):
        nonlocal pos, sermaye
        y = pos["yon"]
        cikis = fiyat * (1 - kayma * y)
        if y == 1:
            getiri = cikis * (1 - kom) / (pos["giris"] * (1 + kom)) - 1
        else:
            getiri = (pos["giris"] * (1 - kom) - cikis * (1 + kom)) / pos["giris"]
        sermaye *= 1 + getiri
        islemler.append({
            "Yön": "Long" if y == 1 else "Short", "Sinyal Tarihi": tarih[pos["sinyal"]],
            "Giriş Tarihi": tarih[pos["i"]], "Giriş": pos["giris"], "Stop": pos["stop"], "Hedef": pos["hedef"],
            "Çıkış Tarihi": tarih[j], "Çıkış": cikis, "Getiri %": getiri, "Mum": j - pos["i"] + 1,
            "Çıkış Nedeni": neden,
        })
        pos = None

    for j in range(bas, n):
        # 1) bir önceki kapanışta verilen emirler bu mumun açılışında
        if bekleyen in ("giris_long", "giris_short") and pos is None:
            if not (gun_sonu and seans_[j] != seans_[j - 1]) and np.isfinite(atr[j - 1]):
                y = 1 if bekleyen == "giris_long" else -1
                giris = o[j] * (1 + kayma * y)
                stop = seviye_stop(giris, atr[j - 1], y, alt[j - 1], ust[j - 1], A)
                risk = abs(giris - stop)
                pos = {"i": j, "sinyal": j - 1, "yon": y, "giris": giris, "stop": stop,
                       "hedef": giris + y * R * risk}
        elif bekleyen == "cikis" and pos is not None:
            kapat(j, o[j], "Puan döndü")
        bekleyen = None

        # 2) mum içi stop / hedef, seans sonu, süre
        if pos is not None:
            ilk = j == pos["i"]
            if pos["yon"] == 1:
                if l[j] <= pos["stop"]:
                    kapat(j, pos["stop"] if ilk else min(o[j], pos["stop"]), "Stop")
                elif h[j] >= pos["hedef"]:
                    kapat(j, pos["hedef"] if ilk else max(o[j], pos["hedef"]), "Hedef")
            else:
                if h[j] >= pos["stop"]:
                    kapat(j, pos["stop"] if ilk else max(o[j], pos["stop"]), "Stop")
                elif l[j] <= pos["hedef"]:
                    kapat(j, pos["hedef"] if ilk else min(o[j], pos["hedef"]), "Hedef")
            if pos is not None and gun_sonu and son[j]:
                kapat(j, c[j], "Gün sonu")
            elif pos is not None and j - pos["i"] + 1 >= maks:
                kapat(j, c[j], "Süre doldu")

        if pos is not None:
            piyasada += 1
            ozs[j] = sermaye * (1 + pos["yon"] * (c[j] - pos["giris"]) / pos["giris"])
        else:
            ozs[j] = sermaye

        # 3) kapanışta yeni sinyal
        if not (np.isfinite(p[j]) and np.isfinite(p[j - 1])):
            continue
        if pos is None:
            if yasak[j] or (gun_sonu and son[j]):
                continue
            if p[j] >= G > p[j - 1] and c[j] > vw[j]:
                bekleyen = "giris_long"
            elif short_ok and p[j] <= 100 - G < p[j - 1] and c[j] < vw[j]:
                bekleyen = "giris_short"
        elif (pos["yon"] == 1 and p[j] < C) or (pos["yon"] == -1 and p[j] > 100 - C):
            bekleyen = "cikis"

    acik = None
    if pos is not None:
        acik = {"Yön": "Long" if pos["yon"] == 1 else "Short", "Sinyal Tarihi": tarih[pos["sinyal"]],
                "Giriş Tarihi": tarih[pos["i"]], "Giriş": pos["giris"], "Stop": pos["stop"],
                "Hedef": pos["hedef"], "Güncel Getiri %": pos["yon"] * (c[-1] - pos["giris"]) / pos["giris"]}

    getiriler = np.array([t["Getiri %"] for t in islemler])
    oz = pd.Series(ozs[bas:]).ffill().fillna(1.0).to_numpy()
    tepe = np.maximum.accumulate(oz)
    kazanc, kayip = getiriler[getiriler > 0], getiriler[getiriler <= 0]
    ozet = {
        "İşlem Sayısı": int(len(getiriler)),
        "Long İşlem": sum(t["Yön"] == "Long" for t in islemler),
        "Short İşlem": sum(t["Yön"] == "Short" for t in islemler),
        "Kazanma Oranı": float(len(kazanc) / len(getiriler)) if len(getiriler) else np.nan,
        "Ort. Getiri": float(getiriler.mean()) if len(getiriler) else np.nan,
        "Ort. Kazanç": float(kazanc.mean()) if len(kazanc) else np.nan,
        "Ort. Kayıp": float(kayip.mean()) if len(kayip) else np.nan,
        "Kâr Faktörü": min(99.0, float(kazanc.sum() / -kayip.sum())) if len(kayip) and kayip.sum() < 0 else
                       (99.0 if len(kazanc) else np.nan),
        "Toplam Getiri": float(oz[-1] - 1) if len(oz) else np.nan,
        "Al-Tut Getirisi": float(c[-1] / o[bas] - 1),
        "Maks. Düşüş": float(np.min(oz / tepe - 1)) if len(oz) else 0.0,
        "Piyasada Kalma": piyasada / max(1, n - bas),
        "Test Başlangıcı": tarih[bas],
        "Açık Pozisyon": acik,
        "Bekleyen": bekleyen,
    }
    return ozet, islemler


def durum_gunici(bt: dict, islemler: list[dict], d: pd.DataFrame, A) -> str:
    w = A.SINYAL_PENCERESI
    tarihler = d.index
    son_w = set(tarihler[-w:])
    b = bt.get("Bekleyen")
    if b == "giris_long":
        return "YENİ AL"
    if b == "giris_short":
        return "YENİ SHORT"
    if b == "cikis":
        return "YENİ ÇIKIŞ"
    acik = bt.get("Açık Pozisyon")
    if acik:
        once = len(tarihler) - 1 - tarihler.get_loc(acik["Giriş Tarihi"])
        etiket = "AL" if acik["Yön"] == "Long" else "SHORT"
        if acik["Giriş Tarihi"] in son_w:
            return f"{etiket} ({'bu mum' if once == 0 else f'{once} mum önce'})"
        ek = "LONG'DA" if acik["Yön"] == "Long" else "SHORT'TA"
        return f"{ek} ({acik['Güncel Getiri %'] * 100:+.1f}%)"
    if islemler and islemler[-1]["Çıkış Tarihi"] in son_w:
        t = islemler[-1]
        once = len(tarihler) - 1 - tarihler.get_loc(t["Çıkış Tarihi"])
        return f"ÇIKIŞ ({'bu mum' if once == 0 else f'{once} mum önce'}, {t['Çıkış Nedeni']})"
    if bool(d["GIRIS_YASAK"].iloc[-1]):
        return "SEANS SONU"
    return "BEKLE"


# ---------------------------------------------------------------------------
# Tek sembol analizi
# ---------------------------------------------------------------------------
def analiz_et(piyasa: str, sembol: str, df: pd.DataFrame, kaynak: str, A, dk: int):
    if df is None or len(df) < 80:
        log.info("  %s: yetersiz gün içi veri (%s mum), atlandı", sembol, 0 if df is None else len(df))
        return None
    d = ind.hesapla(df, A)
    d, ort_gunluk = seans_ekle(d, piyasa, dk, A)
    o = olaylar_gunici(d)
    puan = puan_gunici(d, o, A)
    bt, islemler = backtest_gunici(d, puan, piyasa, A)
    s = d.iloc[-1]
    fiyat = float(s["Close"])
    puan_son = float(puan.iloc[-1]) if np.isfinite(puan.iloc[-1]) else np.nan
    karar = sig.karar(puan_son, A)
    short_ok = A.GUNICI_SHORT.get(piyasa, False)
    metinler, _ = sig.sinyal_metinleri(d, o, A, GUNICI_OLAY_TANIM)

    # Destek / direnç: pivot seviyeleri + gün içi seviyeler (VWAP, ORB, önceki gün, pivot)
    destek, direnc = sig.destek_direnc(d, A)
    alt_aday = [destek[0][0] if destek else np.nan] + [s[k] for k in ALT_SEVIYELER]
    ust_aday = [direnc[0][0] if direnc else np.nan] + [s[k] for k in UST_SEVIYELER]
    alt_aday = [float(x) for x in alt_aday if np.isfinite(x) and x < fiyat * 0.999]
    ust_aday = [float(x) for x in ust_aday if np.isfinite(x) and x > fiyat * 1.001]
    destek1 = max(alt_aday) if alt_aday else np.nan
    direnc1 = min(ust_aday) if ust_aday else np.nan

    # Yön, stop ve hedefler: açık pozisyon varsa onun seviyeleri, yoksa şu anki fiyattan
    acik = bt.get("Açık Pozisyon")
    bekleyen = bt.get("Bekleyen")
    R1, R2 = A.GUNICI_HEDEF_R
    if acik:
        yon = acik["Yön"]
        y = 1 if yon == "Long" else -1
        stop, hedef1 = acik["Stop"], acik["Hedef"]
        risk = abs(acik["Giriş"] - stop)
        hedef2 = acik["Giriş"] + y * R2 * risk
    else:
        if bekleyen == "giris_short" or (karar in ("SAT", "GÜÇLÜ SAT") and short_ok and bekleyen != "giris_long"):
            yon = "Short"
        elif bekleyen == "giris_long" or karar in ("AL", "GÜÇLÜ AL"):
            yon = "Long"
        else:
            yon = "-"
        y = -1 if yon == "Short" else 1
        if np.isfinite(s["ATR"]) and s["ATR"] > 0:
            stop = seviye_stop(fiyat, float(s["ATR"]), y, s[ALT_SEVIYELER].to_numpy(float),
                               s[UST_SEVIYELER].to_numpy(float), A)
            risk = abs(fiyat - stop)
            hedef1, hedef2 = fiyat + y * R1 * risk, fiyat + y * R2 * risk
        else:
            stop = hedef1 = hedef2 = risk = np.nan
    if y == 1:
        rr = (direnc1 - fiyat) / risk if np.isfinite(direnc1) and risk else np.nan
    else:
        rr = (fiyat - destek1) / risk if np.isfinite(destek1) and risk else np.nan

    min_hacim = A.GUNICI_MIN_GUNLUK_HACIM.get(piyasa, 0)
    c = d["Close"]
    satir = {
        "Piyasa": PIYASA_AD[piyasa], "Sembol": sembol, "Ad": "", "Fiyat": fiyat, "Tarih": d.index[-1],
        "Son Mum %": float(c.iloc[-1] / c.iloc[-2] - 1),
        "Gün Değişim %": float(s["GUN_DEGISIM"]), "Gap %": float(s["GAP"]),
        "Genel Puan": round(puan_son, 1) if np.isfinite(puan_son) else np.nan,
        "Teknik Puan": round(puan_son, 1) if np.isfinite(puan_son) else np.nan,
        "Temel Puan": np.nan, "Karar": karar, "Yön": yon,
        "Sinyal Durumu": durum_gunici(bt, islemler, d, A), "Trend": trend_gunici(s),
        "Sinyaller": "; ".join(metinler),
        "VWAP": float(s["VWAP"]), "VWAP Uzaklık %": fiyat / float(s["VWAP"]) - 1,
        "ORB Üst": float(s["ORB_UST"]), "ORB Alt": float(s["ORB_ALT"]),
        "Önceki Gün Yüksek": float(s["PDH"]), "Önceki Gün Düşük": float(s["PDL"]),
        "Pivot": float(s["PIVOT"]), "R1": float(s["R1"]), "S1": float(s["S1"]),
        "Gün İçi RVOL": float(s["GUNICI_RVOL"]), "RSI": float(s["RSI"]),
        "MACD": "Pozitif" if s["MACD"] > s["MACD_SINYAL"] else "Negatif",
        "ADX": float(s["ADX"]), "RVOL": float(s["RVOL"]), "ATR %": float(s["ATR"]) / fiyat,
        "Üst Zaman Trend": "Yukarı" if s["UST_TREND"] == 1 else ("Aşağı" if s["UST_TREND"] == 0 else "-"),
        "Destek 1": destek1, "Direnç 1": direnc1,
        "Stop": stop, "Stop %": stop / fiyat - 1 if np.isfinite(stop) else np.nan,
        "Hedef 1": hedef1, "Hedef 1 %": hedef1 / fiyat - 1 if np.isfinite(hedef1) else np.nan,
        "Hedef 2": hedef2, "Direnç R/R": rr,
        "Ort. İşlem Hacmi": ort_gunluk,
        "Likidite": "Yeterli" if np.isfinite(ort_gunluk) and ort_gunluk >= min_hacim else "Düşük",
        "BT İşlem": bt.get("İşlem Sayısı", 0), "BT Kazanma %": bt.get("Kazanma Oranı"),
        "BT Ort. Getiri": bt.get("Ort. Getiri"), "BT Toplam Getiri": bt.get("Toplam Getiri"),
        "BT Maks. Düşüş": bt.get("Maks. Düşüş"), "BT Kâr Faktörü": bt.get("Kâr Faktörü"),
        "Temel Yorum": "", "Kaynak": kaynak,
    }
    detay = {"d": d, "puan": puan, "islemler": islemler, "bt": bt, "piyasa": piyasa, "temel": None,
             "destek": [(destek1, 1)] if np.isfinite(destek1) else [],
             "direnc": [(direnc1, 1)] if np.isfinite(direnc1) else [],
             "sh": {"stop": stop, "hedef1": hedef1, "hedef2": hedef2} if np.isfinite(stop) else {}}
    return satir, detay


# ---------------------------------------------------------------------------
# Bildirimler (aynı sinyal iki kez gönderilmez)
# ---------------------------------------------------------------------------
class SinyalDefteri:
    def __init__(self, klasor: str):
        self.yol = os.path.join(klasor, "gunici_sinyaller.json")
        try:
            with open(self.yol, encoding="utf-8") as f:
                self.veri = json.load(f)
        except Exception:
            self.veri = {}

    def kaydet(self):
        try:
            os.makedirs(os.path.dirname(self.yol) or ".", exist_ok=True)
            with open(self.yol, "w", encoding="utf-8") as f:
                json.dump(self.veri, f, ensure_ascii=False, indent=1)
        except Exception as e:
            log.warning("Sinyal defteri kaydedilemedi: %s", e)


def _giris_mesaji(r: pd.Series, yon: str, giris: float | None) -> str:
    simge, etiket = ("🟢", "AL") if yon == "Long" else ("🔴", "SHORT")
    if giris is None:
        zaman = "sonraki mum açılışında giriş"
        fiyat_txt = f"Fiyat {bicim.fiyat(r['Fiyat'])}"
    else:
        zaman = "pozisyon açıldı"
        fiyat_txt = f"Giriş {bicim.fiyat(giris)} (şu an {bicim.fiyat(r['Fiyat'])})"
    satir = [f"{simge} <b>{etiket}</b> {r['Sembol']} ({r['Piyasa']}) — {zaman}",
             f"{fiyat_txt} | Stop {bicim.fiyat(r['Stop'])} | "
             f"H1 {bicim.fiyat(r['Hedef 1'])} | H2 {bicim.fiyat(r['Hedef 2'])}",
             f"Puan {bicim.sayi(r['Genel Puan'], 0)} · VWAP'a uzaklık {bicim.yuzde(r['VWAP Uzaklık %'])} · "
             f"Gün içi RVOL {bicim.sayi(r['Gün İçi RVOL'], 1)}"]
    if r["Sinyaller"]:
        satir.append(f"<i>{r['Sinyaller'][:300]}</i>")
    return "\n".join(satir)


def _cikis_mesaji(r: pd.Series, t: dict) -> str:
    return (f"⚪ <b>ÇIKIŞ</b> {r['Sembol']} ({r['Piyasa']}, {t['Yön']}) — {t['Çıkış Nedeni']} · "
            f"{bicim.yuzde(t['Getiri %'])}\nGiriş {bicim.fiyat(t['Giriş'])} → Çıkış {bicim.fiyat(t['Çıkış'])}")


def bildirimleri_uret(tablo: pd.DataFrame, detaylar: dict, defter: SinyalDefteri, A) -> list[str]:
    mesajlar = []
    w = A.SINYAL_PENCERESI
    for _, r in tablo.iterrows():
        det = detaylar.get((r["Piyasa"], r["Sembol"]))
        if not det:
            continue
        d, bt, isl = det["d"], det["bt"], det["islemler"]
        anahtar = f"{r['Piyasa']}:{r['Sembol']}"
        kayit = defter.veri.get(anahtar)
        son_zaman = d.index[-1]

        aktif = None  # (sinyal zamanı, yön, giriş fiyatı - yeni sinyalde None)
        if bt.get("Bekleyen") in ("giris_long", "giris_short"):
            aktif = (son_zaman, "Long" if bt["Bekleyen"] == "giris_long" else "Short", None)
        elif bt.get("Açık Pozisyon") and bt.get("Bekleyen") != "cikis":
            a = bt["Açık Pozisyon"]
            yas = len(d) - 1 - d.index.get_loc(a["Sinyal Tarihi"])
            if yas <= w:  # kaçırılmış çalıştırma: yakın zamanda açılmış pozisyonu yine bildir
                aktif = (a["Sinyal Tarihi"], a["Yön"], a["Giriş"])

        if aktif and r["Likidite"] == "Yeterli" and (kayit is None or pd.Timestamp(kayit["sinyal"]) < aktif[0]):
            mesajlar.append(_giris_mesaji(r, aktif[1], aktif[2]))
            defter.veri[anahtar] = {"sinyal": aktif[0].isoformat(), "yon": aktif[1], "kapandi": False}
            continue

        if kayit and not kayit.get("kapandi"):
            sinyal = pd.Timestamp(kayit["sinyal"])
            kapanan = next((t for t in reversed(isl) if t["Sinyal Tarihi"] == sinyal), None)
            acik = bt.get("Açık Pozisyon")
            if kapanan:
                mesajlar.append(_cikis_mesaji(r, kapanan))
                kayit["kapandi"] = True
            elif bt.get("Bekleyen") == "cikis" and acik and acik["Sinyal Tarihi"] == sinyal:
                mesajlar.append(f"⚪ <b>ÇIKIŞ SİNYALİ</b> {r['Sembol']} ({r['Piyasa']}, {acik['Yön']}) — puan döndü, "
                                f"sonraki mumda çıkış · şu an {bicim.yuzde(acik['Güncel Getiri %'])}")
                kayit["kapandi"] = True
            elif not acik and son_zaman > sinyal:
                kayit["kapandi"] = True  # giriş gerçekleşmedi (ör. seans bitti)
    return mesajlar


# ---------------------------------------------------------------------------
# Tarama
# ---------------------------------------------------------------------------
def tarama_yap(args, A) -> dict:
    import tarama

    t0 = time.time()
    evren = tarama.evren_olustur(args, A, varsayilan=A.GUNICI_PIYASALAR)
    satirlar: list[dict] = []
    detaylar: dict = {}
    eksikler: dict[str, list[str]] = {}
    zaman_dilimi: dict[str, str] = {}
    taranan: dict[str, int] = {}

    for p, semboller in evren.items():
        aralik = args.zaman if args.zaman in ARALIK_DK else A.GUNICI_ZAMAN.get(p, "15m")
        dk = aralik_dk(aralik)
        if args.acik and not args.demo and not piyasa_acik_mi(p, A, dk=dk):
            log.info("%s seansı kapalı, atlandı", PIYASA_AD[p])
            continue
        log.info("%s gün içi tarama: %d sembol (%s)", PIYASA_AD[p], len(semboller), aralik)
        if args.demo:
            import demo
            veriler, kaynak = demo.gunici_veri(p, semboller, dk)
        else:
            try:
                veriler, kaynak = veri.piyasa_indir(p, semboller, A, aralik=aralik, gun=A.GUNICI_GECMIS_GUN)
            except Exception as e:
                log.error("%s verisi alınamadı: %s", PIYASA_AD[p], e)
                continue
            veriler = {k: kapanmamis_at(v, p, dk, A) for k, v in veriler.items()}
            if args.acik and p != "kripto":
                bugun = simdi(saat_dilimi(p, A)).normalize()
                if not any(v is not None and len(v) and v.index[-1].normalize() == bugun for v in veriler.values()):
                    log.info("%s: bugün işlem verisi yok (tatil olabilir), atlandı", PIYASA_AD[p])
                    continue
        zaman_dilimi[PIYASA_AD[p]] = aralik
        taranan[PIYASA_AD[p]] = len(semboller)
        eksikler[PIYASA_AD[p]] = [s for s in semboller if s not in veriler]
        log.info("  Veri alındı: %d/%d", len(veriler), len(semboller))

        for s in semboller:
            if s not in veriler:
                continue
            try:
                sonuc = analiz_et(p, s, veriler[s], kaynak.get(s, ""), A, dk)
            except Exception as e:
                log.warning("  %s analiz hatası: %s", s, e)
                log.debug("ayrıntı", exc_info=True)
                continue
            if sonuc:
                satir, det = sonuc
                satirlar.append(satir)
                detaylar[(satir["Piyasa"], s)] = det

    if not satirlar:
        log.info("Taranacak açık piyasa ya da sonuç yok.")
        return {}

    tablo = pd.DataFrame(satirlar)[GUNICI_KOLONLAR]
    tablo = tablo.sort_values("Genel Puan", ascending=False, na_position="last").reset_index(drop=True)
    zaman = pd.Timestamp.now(tz="Europe/Istanbul").tz_localize(None).to_pydatetime()
    meta = {"zaman": zaman, "demo": bool(args.demo), "sure": time.time() - t0, "mod": "gunici",
            "zaman_dilimi": zaman_dilimi, "taranan": taranan, "eksikler": eksikler}

    dosyalar = []
    formatlar = args.cikti or A.GUNICI_CIKTI
    if "yok" not in formatlar:
        os.makedirs(A.CIKTI_KLASORU, exist_ok=True)
        taban = os.path.join(A.CIKTI_KLASORU, f"gunici{'_DEMO' if args.demo else ''}_{zaman:%Y%m%d_%H%M}")
        if "excel" in formatlar:
            import rapor_excel
            dosyalar.append(rapor_excel.olustur(tablo, detaylar, meta, f"{taban}.xlsx", A))
            log.info("Excel kaydedildi: %s", dosyalar[-1])
        if "pdf" in formatlar:
            import rapor_pdf
            dosyalar.append(rapor_pdf.olustur(tablo, detaylar, meta, f"{taban}.pdf", A))
            log.info("PDF kaydedildi: %s", dosyalar[-1])

    defter = SinyalDefteri(A.GUNICI_DURUM_KLASORU)
    mesajlar = bildirimleri_uret(tablo, detaylar, defter, A)
    if not args.demo:
        defter.kaydet()
        import telegram_komut
        telegram_komut.son_tarama_kaydet(tablo, meta, A)
    konsol_ozeti(tablo, meta, mesajlar)

    if mesajlar and A.TELEGRAM_TOKEN and A.TELEGRAM_CHAT_ID and not args.telegram_yok:
        import telegram_bildirim
        baslik = f"<b>Gün İçi Sinyaller</b>  {zaman:%d.%m.%Y %H:%M}" + ("  <i>(DEMO)</i>" if args.demo else "")
        telegram_bildirim.metin_gonder([baslik] + mesajlar + ["<i>Yatırım tavsiyesi değildir.</i>"], A)
    return {"tablo": tablo, "detaylar": detaylar, "dosyalar": dosyalar, "meta": meta, "mesajlar": mesajlar}


def konsol_ozeti(tablo: pd.DataFrame, meta: dict, mesajlar: list[str]):
    import re
    print()
    print("=" * 100)
    print(f" GÜN İÇİ TARAMA  {meta['zaman']:%d.%m.%Y %H:%M}  ({meta['sure']:.0f} sn)  " +
          ", ".join(f"{k} {v}" for k, v in meta["zaman_dilimi"].items()) +
          ("   [DEMO - SENTETİK VERİ]" if meta["demo"] else ""))
    print("=" * 100)
    print(f"{'#':>2} {'Sembol':<10} {'Piyasa':<7} {'Fiyat':>12} {'Puan':>5} {'Karar':<10} {'Yön':<6} "
          f"{'Durum':<30} {'VWAP%':>7} {'RVOL':>5}")
    print("-" * 100)
    goster = tablo[tablo["Likidite"] == "Yeterli"].head(12)
    for i, (_, r) in enumerate(goster.iterrows(), 1):
        print(f"{i:>2} {r['Sembol']:<10} {r['Piyasa']:<7} {bicim.fiyat(r['Fiyat']):>12} "
              f"{bicim.sayi(r['Genel Puan'], 0):>5} {r['Karar']:<10} {r['Yön']:<6} {r['Sinyal Durumu']:<30} "
              f"{bicim.yuzde(r['VWAP Uzaklık %']):>7} {bicim.sayi(r['Gün İçi RVOL'], 1):>5}")
    print("-" * 100)
    if mesajlar:
        print("YENİ BİLDİRİMLER:")
        for m in mesajlar:
            print("  " + re.sub(r"<[^>]+>", "", m).replace("\n", "\n    "))
    else:
        print("Yeni bildirim yok.")
    print("Not: Yatırım tavsiyesi değildir.")
    print()


def sonraki_calisma(dakika: float) -> float:
    """Bir sonraki mum kapanışına hizalı bekleme süresi (saniye)."""
    simdi_s = time.time()
    adim = dakika * 60
    return (simdi_s // adim + 1) * adim + 45 - simdi_s
