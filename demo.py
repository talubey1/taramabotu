"""
Demo modu: internet bağlantısı olmadan botu denemek için sentetik (uydurma) veri üretir.
Semboller bilerek gerçek dışı adlandırılmıştır (ORNEK01, DEMO01, COIN01...).
"""
from __future__ import annotations

import zlib
from datetime import datetime

import numpy as np
import pandas as pd

_ONEK = {"bist": "ORNEK", "abd": "DEMO", "kripto": "COIN"}


def semboller(piyasa: str, adet: int = 12) -> list[str]:
    return [f"{_ONEK[piyasa]}{i:02d}" for i in range(1, adet + 1)]


def _tohum(ad: str) -> int:
    return zlib.crc32(ad.encode())


def _seri(ad: str, n: int, siklik: str, baslangic: float) -> pd.DataFrame:
    rng = np.random.default_rng(_tohum(ad))
    egilim = np.zeros(n)
    i = 0
    while i < n:
        uzunluk = int(rng.integers(40, 140))
        egilim[i:i + uzunluk] = rng.choice([0.0018, -0.0014, 0.0002, 0.0028, -0.0022, 0.0008])
        i += uzunluk
    oynaklik = rng.uniform(0.012, 0.03) * (1.6 if siklik == "D" else 1.0)
    getiri = egilim + oynaklik * rng.standard_t(5, n) / np.sqrt(5 / 3)
    kapanis = baslangic * np.exp(np.cumsum(getiri))
    acilis = np.empty(n)
    acilis[0] = baslangic
    acilis[1:] = kapanis[:-1] * np.exp(rng.normal(0, oynaklik * 0.3, n - 1))
    yuksek = np.maximum(acilis, kapanis) * np.exp(np.abs(rng.normal(0, oynaklik * 0.5, n)))
    dusuk = np.minimum(acilis, kapanis) * np.exp(-np.abs(rng.normal(0, oynaklik * 0.5, n)))
    taban_hacim = rng.uniform(2e5, 2e7)
    hacim = taban_hacim * np.exp(rng.normal(0, 0.35, n)) * (1 + 25 * np.abs(getiri))
    bitis = pd.Timestamp(datetime.now().date())
    idx = pd.bdate_range(end=bitis, periods=n) if siklik == "B" else pd.date_range(end=bitis, periods=n, freq="D")
    return pd.DataFrame({"Open": acilis, "High": yuksek, "Low": dusuk, "Close": kapanis, "Volume": hacim}, index=idx)


def veri(piyasa: str, liste: list[str]) -> tuple[dict, dict]:
    n, siklik = (730, "D") if piyasa == "kripto" else (520, "B")
    out = {}
    for s in liste:
        rng = np.random.default_rng(_tohum(s) + 7)
        baslangic = float(rng.choice([0.0004, 0.35, 4.2, 18.0, 95.0, 310.0, 2400.0]))
        out[s] = _seri(s, n, siklik, baslangic)
    return out, {s: "Demo" for s in out}


def endeks(piyasa: str) -> pd.DataFrame:
    n, siklik = (730, "D") if piyasa == "kripto" else (520, "B")
    return _seri(f"ENDEKS-{piyasa}", n, siklik, 1000.0)


def hisse_temel(s: str) -> dict:
    r = np.random.default_rng(_tohum(s) + 99)
    net = float(r.uniform(-2e8, 4e9))
    return {
        "Ad": f"{s} Örnek Sanayi A.Ş.", "Sektör": str(r.choice(["Sanayi", "Teknoloji", "Finans", "Enerji"])),
        "Endüstri": "Demo", "Para Birimi": "TRY",
        "Piyasa Değeri": float(r.uniform(5e9, 5e11)), "F/K": float(r.uniform(-5, 45)),
        "İleri F/K": float(r.uniform(4, 30)), "PD/DD": float(r.uniform(0.6, 7)),
        "ROE": float(r.uniform(-0.05, 0.45)), "ROA": float(r.uniform(-0.02, 0.15)),
        "Net Kâr Marjı": float(r.uniform(-0.05, 0.3)), "Faaliyet Marjı": float(r.uniform(0, 0.35)),
        "Gelir Büyümesi": float(r.uniform(-0.2, 0.8)), "Kâr Büyümesi": float(r.uniform(-0.5, 1.0)),
        "Borç/Özkaynak": float(r.uniform(0.1, 2.5)), "Cari Oran": float(r.uniform(0.6, 2.8)),
        "Temettü Verimi": float(r.choice([0.0, 0.012, 0.035, 0.06])),
        "Toplam Nakit": float(r.uniform(1e8, 2e10)), "Toplam Borç": float(r.uniform(1e8, 3e10)),
        "Net Kâr": net, "Faaliyet Nakit Akışı": net * float(r.uniform(-0.5, 1.8)),
        "Önceki Yıl FNA": net * float(r.uniform(0.3, 1.5)),
        "Yatırım Nakit Akışı": -abs(net) * float(r.uniform(0.2, 1.2)),
        "Finansman Nakit Akışı": net * float(r.uniform(-1, 0.5)),
        "Serbest Nakit Akışı": net * float(r.uniform(-0.8, 1.2)),
        "Yatırım Harcaması": -abs(net) * float(r.uniform(0.1, 0.8)),
        "Son Çeyrek FNA": net * float(r.uniform(-0.2, 0.5)),
        "İçeriden Pay": float(r.uniform(0, 0.6)), "Kurumsal Pay": float(r.uniform(0.05, 0.7)),
        "Halka Açıklık": float(r.uniform(0.15, 0.9)),
        "Büyük Kurumsal Ortaklar": "Demo Portföy %4.1; Örnek Fon %2.3",
        "Analist Önerisi": str(r.choice(["buy", "hold", "strong_buy", ""])),
        "Analist Hedef": np.nan, "Analist Sayısı": float(r.integers(0, 15)), "Beta": float(r.uniform(0.6, 1.6)),
        "_basarili": True,
    }


def coingecko(liste: list[str]) -> dict:
    out = {}
    for i, s in enumerate(liste):
        r = np.random.default_rng(_tohum(s) + 5)
        mcap = float(r.uniform(5e7, 8e11))
        maks = float(r.choice([np.nan, 1e9, 6e8]))
        out[s.upper()] = {
            "name": f"{s} Demo Token", "market_cap_rank": int(r.integers(1, 400)), "market_cap": mcap,
            "fully_diluted_valuation": mcap * float(r.uniform(1.0, 4.0)),
            "total_volume": mcap * float(r.uniform(0.005, 0.2)),
            "circulating_supply": 5e8, "total_supply": 5e8 / float(r.uniform(0.3, 1.0)), "max_supply": maks,
            "ath": 100.0, "ath_change_percentage": float(r.uniform(-90, -2)),
            "price_change_percentage_7d_in_currency": float(r.uniform(-20, 20)),
            "price_change_percentage_30d_in_currency": float(r.uniform(-40, 40)),
        }
    return out


# ---------------------------------------------------------------------------
# Gün içi demo verisi
# ---------------------------------------------------------------------------
_DEMO_SEANS = {"bist": ("10:00", "18:00"), "abd": ("09:30", "16:00")}


def _gunici_index(piyasa: str, dk: int, gun_sayisi: int) -> pd.DatetimeIndex:
    bugun = pd.Timestamp(datetime.now().date())
    if piyasa == "kripto":
        bitis = pd.Timestamp(datetime.now()).floor(f"{dk}min") - pd.Timedelta(minutes=dk)
        return pd.date_range(end=bitis, periods=gun_sayisi * (1440 // dk), freq=f"{dk}min")
    bas, bit = _DEMO_SEANS[piyasa]
    gunler = pd.bdate_range(end=bugun, periods=gun_sayisi)
    parcalar = [pd.date_range(g + pd.Timedelta(bas + ":00"), g + pd.Timedelta(bit + ":00") - pd.Timedelta(minutes=dk),
                              freq=f"{dk}min") for g in gunler]
    return parcalar[0].append(parcalar[1:])


def gunici_veri(piyasa: str, liste: list[str], dk: int = 15) -> tuple[dict, dict]:
    idx = _gunici_index(piyasa, dk, 20 if piyasa == "kripto" else 30)
    n = len(idx)
    gun = idx.normalize()
    yeni_gun = np.r_[True, gun[1:] != gun[:-1]]
    gun_no = np.cumsum(yeni_gun) - 1
    gun_ici = (idx - gun).total_seconds().to_numpy() / 3600
    out = {}
    for s in liste:
        rng = np.random.default_rng(_tohum(s) + 11)
        bar_vol = rng.uniform(0.002, 0.006) * np.sqrt(dk / 15)
        gun_egilim = rng.normal(0, 0.0012, gun_no.max() + 1)[gun_no] * np.sqrt(dk / 15)
        getiri = gun_egilim + bar_vol * rng.standard_t(5, n) / np.sqrt(5 / 3)
        if piyasa != "kripto":
            getiri[yeni_gun] += rng.normal(0, bar_vol * 3, yeni_gun.sum())  # açılış boşlukları
        baslangic = float(rng.choice([0.35, 4.2, 18.0, 95.0, 310.0, 2400.0]))
        kapanis = baslangic * np.exp(np.cumsum(getiri))
        acilis = np.r_[baslangic, kapanis[:-1]] * np.exp(rng.normal(0, bar_vol * 0.2, n))
        yuksek = np.maximum(acilis, kapanis) * np.exp(np.abs(rng.normal(0, bar_vol * 0.6, n)))
        dusuk = np.minimum(acilis, kapanis) * np.exp(-np.abs(rng.normal(0, bar_vol * 0.6, n)))
        orta = gun_ici.mean() if piyasa != "kripto" else 12
        u_sekli = 1 + 1.5 * ((gun_ici - orta) / max(1e-9, np.ptp(gun_ici) / 2)) ** 2
        hacim = rng.uniform(2e4, 2e6) * u_sekli * np.exp(rng.normal(0, 0.4, n)) * (1 + 60 * np.abs(getiri))
        out[s] = pd.DataFrame({"Open": acilis, "High": yuksek, "Low": dusuk, "Close": kapanis,
                               "Volume": hacim}, index=idx)
    return out, {s: "Demo" for s in out}
