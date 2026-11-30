"""
Geriye dönük test (backtest) - sadece alış yönlü.

Kurallar (ayarlar.py'den):
  GİRİŞ : Teknik puan BACKTEST_GIRIS_PUANI'nın üstüne çıktığında ertesi mumun açılışında AL
  STOP  : Giriş - ATR_STOP_CARPANI x ATR
  HEDEF : Giriş + BACKTEST_HEDEF_R x risk
  ÇIKIŞ : Stop veya hedef görülürse o seviyeden; puan BACKTEST_CIKIS_PUANI'nın altına inerse
          ertesi açılıştan; BACKTEST_MAKS_MUM dolarsa kapanıştan.
  Aynı mumda hem stop hem hedef görülürse ihtiyatlı olarak stop kabul edilir.
  Komisyon ve kayma her iki yönde düşülür.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def calistir(d: pd.DataFrame, puan: pd.Series, A) -> tuple[dict, list[dict]]:
    o, h, l, c = (d[k].to_numpy(dtype=float) for k in ("Open", "High", "Low", "Close"))
    atr = d["ATR"].to_numpy(dtype=float)
    p = puan.to_numpy(dtype=float)
    tarih = d.index
    n = len(d)
    giris_esik, cikis_esik = A.BACKTEST_GIRIS_PUANI, A.BACKTEST_CIKIS_PUANI
    k_atr, hedef_r, maks = A.ATR_STOP_CARPANI, A.BACKTEST_HEDEF_R, A.BACKTEST_MAKS_MUM
    kom, kayma = A.KOMISYON, A.KAYMA

    gecerli = np.flatnonzero(np.isfinite(p) & np.isfinite(atr))
    if len(gecerli) < 30:
        return {"İşlem Sayısı": 0, "Not": "Yetersiz veri"}, []
    bas = int(gecerli[0]) + 1

    islemler: list[dict] = []
    pos = None
    bekleyen = None
    nakit = 1.0
    adet = 0.0
    ozsermaye = np.full(n, np.nan)
    piyasada = 0

    def kapat(j, fiyat, neden):
        nonlocal pos, nakit, adet
        cikis = fiyat * (1 - kayma)
        nakit = adet * cikis * (1 - kom)
        getiri = (cikis * (1 - kom)) / (pos["giris"] * (1 + kom)) - 1
        islemler.append({
            "Giriş Tarihi": tarih[pos["i"]], "Giriş": pos["giris"], "Stop": pos["stop"],
            "Hedef": pos["hedef"], "Çıkış Tarihi": tarih[j], "Çıkış": cikis,
            "Getiri %": getiri, "Mum": j - pos["i"] + 1, "Çıkış Nedeni": neden,
        })
        pos, adet = None, 0.0

    for j in range(bas, n):
        # 1) Bir önceki kapanışta verilen emirler bu mumun açılışında gerçekleşir
        if bekleyen == "giris" and pos is None and np.isfinite(atr[j - 1]):
            giris = o[j] * (1 + kayma)
            stop = giris - k_atr * atr[j - 1]
            pos = {"i": j, "giris": giris, "stop": stop, "hedef": giris + hedef_r * (giris - stop)}
            adet = nakit / (giris * (1 + kom))
            nakit = 0.0
        elif bekleyen == "cikis" and pos is not None:
            kapat(j, o[j], "Puan düştü")
        bekleyen = None

        # 2) Mum içi stop / hedef kontrolü
        if pos is not None:
            ilk_mum = j == pos["i"]
            if l[j] <= pos["stop"]:
                kapat(j, pos["stop"] if ilk_mum else min(o[j], pos["stop"]), "Stop")
            elif h[j] >= pos["hedef"]:
                kapat(j, pos["hedef"] if ilk_mum else max(o[j], pos["hedef"]), "Hedef")
            elif j - pos["i"] + 1 >= maks:
                kapat(j, c[j], "Süre doldu")

        if pos is not None:
            piyasada += 1
        ozsermaye[j] = nakit + adet * c[j]

        # 3) Kapanışta yeni sinyal (son mumda oluşursa "Yeni AL/SAT" olarak raporlanır)
        if pos is None and np.isfinite(p[j]) and np.isfinite(p[j - 1]) \
                and p[j] >= giris_esik and p[j - 1] < giris_esik:
            bekleyen = "giris"
        elif pos is not None and np.isfinite(p[j]) and p[j] < cikis_esik:
            bekleyen = "cikis"

    acik = None
    if pos is not None:
        acik = {"Giriş Tarihi": tarih[pos["i"]], "Giriş": pos["giris"], "Stop": pos["stop"],
                "Hedef": pos["hedef"], "Güncel Getiri %": c[-1] / pos["giris"] - 1}

    getiriler = np.array([t["Getiri %"] for t in islemler])
    oz = pd.Series(ozsermaye[bas:]).ffill().fillna(1.0).to_numpy()
    tepe = np.maximum.accumulate(oz)
    maks_dd = float(np.min(oz / tepe - 1)) if len(oz) else 0.0
    kazanc, kayip = getiriler[getiriler > 0], getiriler[getiriler <= 0]

    ozet = {
        "İşlem Sayısı": int(len(getiriler)),
        "Kazanma Oranı": float(len(kazanc) / len(getiriler)) if len(getiriler) else np.nan,
        "Ort. Getiri": float(getiriler.mean()) if len(getiriler) else np.nan,
        "Ort. Kazanç": float(kazanc.mean()) if len(kazanc) else np.nan,
        "Ort. Kayıp": float(kayip.mean()) if len(kayip) else np.nan,
        # kayıp yoksa 99 ile sınırlanır (Excel sonsuz değeri saklayamaz)
        "Kâr Faktörü": min(99.0, float(kazanc.sum() / -kayip.sum())) if len(kayip) and kayip.sum() < 0 else
                       (99.0 if len(kazanc) else np.nan),
        "Toplam Getiri": float(oz[-1] - 1) if len(oz) else np.nan,
        "Al-Tut Getirisi": float(c[-1] / o[bas] - 1),
        "Maks. Düşüş": maks_dd,
        "Piyasada Kalma": piyasada / max(1, n - bas),
        "Test Başlangıcı": tarih[bas],
        "Açık Pozisyon": acik,
        "Bekleyen": bekleyen,  # son kapanışta yeni giriş/çıkış sinyali
    }
    return ozet, islemler
