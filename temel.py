"""
Temel analiz
- Hisseler (Yahoo Finance): değerleme, kârlılık, büyüme, borçluluk, nakit akışları
  (faaliyet / yatırım / finansman / serbest nakit akışı) ve ortaklık yapısı.
- Kripto (CoinGecko): piyasa değeri sırası, likidite, dolaşımdaki arz oranı, FDV.

Not: Yahoo'nun BIST şirketleri için temel veri kapsamı ABD'ye göre daha sınırlıdır;
eksik kalemler puanlamaya katılmaz (puan mevcut kalemler üzerinden hesaplanır).
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

from veri import Onbellek, yahoo_sembol

log = logging.getLogger("tarama")

NAKIT_SATIRLARI = {
    "faaliyet": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities",
                 "Total Cash From Operating Activities"],
    "yatirim": ["Investing Cash Flow", "Cash Flow From Continuing Investing Activities",
                "Total Cashflows From Investing Activities"],
    "finansman": ["Financing Cash Flow", "Cash Flow From Continuing Financing Activities",
                  "Total Cash From Financing Activities"],
    "serbest": ["Free Cash Flow"],
    "capex": ["Capital Expenditure", "Capital Expenditures"],
}


def _f(x) -> float:
    try:
        v = float(x)
        return v if np.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


def _satir(df, adlar: list[str], sira: int = 0) -> float:
    """Finansal tablodan bir kalemi okur. sira=0 en son dönem, 1 bir önceki dönem."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return np.nan
    for ad in adlar:
        if ad in df.index:
            seri = df.loc[ad]
            if isinstance(seri, pd.DataFrame):
                seri = seri.iloc[0]
            seri = pd.to_numeric(seri, errors="coerce")
            try:
                seri = seri.sort_index(ascending=False)
            except TypeError:
                pass
            degerler = seri.dropna()
            if len(degerler) > sira:
                return float(degerler.iloc[sira])
    return np.nan


def _ilk(*degerler) -> float:
    for d in degerler:
        if np.isfinite(_f(d)):
            return _f(d)
    return np.nan


def _kurumsal_ortaklar(df) -> str:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty or "Holder" not in df.columns:
        return ""
    yuzde_kolon = next((k for k in ("pctHeld", "% Out") if k in df.columns), None)
    parcalar = []
    for _, r in df.head(3).iterrows():
        if yuzde_kolon and np.isfinite(_f(r[yuzde_kolon])):
            parcalar.append(f"{r['Holder']} %{_f(r[yuzde_kolon]) * 100:.1f}")
        else:
            parcalar.append(str(r["Holder"]))
    return "; ".join(parcalar)


def hisse_temel_cek(yahoo_sym: str) -> dict:
    import yfinance as yf

    t = yf.Ticker(yahoo_sym)
    info: dict = {}
    for deneme in range(2):
        try:
            info = t.info or {}
            break
        except Exception as e:
            log.debug("info %s: %s", yahoo_sym, e)
            time.sleep(1.5 * (deneme + 1))

    def guvenli(attr):
        try:
            return getattr(t, attr)
        except Exception as e:
            log.debug("%s %s: %s", attr, yahoo_sym, e)
            return None

    cf, qcf, kurumsal = guvenli("cashflow"), guvenli("quarterly_cashflow"), guvenli("institutional_holders")

    halka_acik, toplam_hisse = _f(info.get("floatShares")), _f(info.get("sharesOutstanding"))
    temettu = _f(info.get("trailingAnnualDividendYield"))
    if not np.isfinite(temettu) and np.isfinite(_f(info.get("dividendYield"))):
        temettu = _f(info.get("dividendYield")) / 100  # yeni Yahoo biçimi: yüzde cinsinden

    v = {
        "Ad": info.get("longName") or info.get("shortName") or "",
        "Sektör": info.get("sector") or "",
        "Endüstri": info.get("industry") or "",
        "Para Birimi": info.get("financialCurrency") or info.get("currency") or "",
        "Piyasa Değeri": _f(info.get("marketCap")),
        "F/K": _f(info.get("trailingPE")),
        "İleri F/K": _f(info.get("forwardPE")),
        "PD/DD": _f(info.get("priceToBook")),
        "ROE": _f(info.get("returnOnEquity")),
        "ROA": _f(info.get("returnOnAssets")),
        "Net Kâr Marjı": _f(info.get("profitMargins")),
        "Faaliyet Marjı": _f(info.get("operatingMargins")),
        "Gelir Büyümesi": _f(info.get("revenueGrowth")),
        "Kâr Büyümesi": _f(info.get("earningsGrowth")),
        "Borç/Özkaynak": _f(info.get("debtToEquity")) / 100,  # Yahoo yüzde verir (150 = 1,5x)
        "Cari Oran": _f(info.get("currentRatio")),
        "Temettü Verimi": temettu,
        "Toplam Nakit": _f(info.get("totalCash")),
        "Toplam Borç": _f(info.get("totalDebt")),
        "Net Kâr": _f(info.get("netIncomeToCommon")),
        "Faaliyet Nakit Akışı": _ilk(_satir(cf, NAKIT_SATIRLARI["faaliyet"]), info.get("operatingCashflow")),
        "Önceki Yıl FNA": _satir(cf, NAKIT_SATIRLARI["faaliyet"], 1),
        "Yatırım Nakit Akışı": _satir(cf, NAKIT_SATIRLARI["yatirim"]),
        "Finansman Nakit Akışı": _satir(cf, NAKIT_SATIRLARI["finansman"]),
        "Serbest Nakit Akışı": _ilk(_satir(cf, NAKIT_SATIRLARI["serbest"]), info.get("freeCashflow")),
        "Yatırım Harcaması": _satir(cf, NAKIT_SATIRLARI["capex"]),
        "Son Çeyrek FNA": _satir(qcf, NAKIT_SATIRLARI["faaliyet"]),
        "İçeriden Pay": _f(info.get("heldPercentInsiders")),
        "Kurumsal Pay": _f(info.get("heldPercentInstitutions")),
        "Halka Açıklık": halka_acik / toplam_hisse if toplam_hisse and np.isfinite(halka_acik) else np.nan,
        "Büyük Kurumsal Ortaklar": _kurumsal_ortaklar(kurumsal),
        "Analist Önerisi": info.get("recommendationKey") or "",
        "Analist Hedef": _f(info.get("targetMeanPrice")),
        "Analist Sayısı": _f(info.get("numberOfAnalystOpinions")),
        "Beta": _f(info.get("beta")),
    }
    sayisal = [x for x in v.values() if isinstance(x, float)]
    v["_basarili"] = sum(np.isfinite(x) for x in sayisal) >= 4
    return v


def hisse_temel_toplu(piyasa: str, semboller: list[str], A, onbellek: Onbellek) -> dict[str, dict]:
    sonuc: dict[str, dict] = {}

    def is_(s):
        ys = yahoo_sembol(piyasa, s)
        v = onbellek.al(ys)
        if v is None:
            v = hisse_temel_cek(ys)
            if v.get("_basarili"):
                onbellek.koy(ys, v)
        return s, v

    with ThreadPoolExecutor(max_workers=A.ESZAMANLI_ISTEK) as ex:
        for f in as_completed([ex.submit(is_, s) for s in semboller]):
            try:
                s, v = f.result()
                sonuc[s] = v
            except Exception as e:
                log.debug("Temel veri hatası: %s", e)
    onbellek.kaydet()
    return sonuc


# ---------------------------------------------------------------------------
# Puanlama
# ---------------------------------------------------------------------------
def _kademe(x: float, esikler: list[tuple[float, float]]) -> float:
    for esik, puan in esikler:
        if x >= esik:
            return puan
    return 0.0


class _Puanlayici:
    def __init__(self):
        self.kalemler: list[tuple[float, float]] = []
        self.arti: list[str] = []
        self.eksi: list[str] = []

    def ekle(self, deger, en_cok, fonk, arti_txt=None, eksi_txt=None):
        if not np.isfinite(_f(deger)):
            return
        p = float(fonk(_f(deger)))
        self.kalemler.append((p, en_cok))
        if p >= 0.6 * en_cok and arti_txt:
            self.arti.append(arti_txt)
        elif p <= 0.2 * en_cok and eksi_txt:
            self.eksi.append(eksi_txt)

    def sonuc(self, en_az_kalem: int = 4) -> tuple[float, str]:
        if len(self.kalemler) < en_az_kalem:
            return np.nan, "Yetersiz temel veri"
        puan = 100 * sum(p for p, _ in self.kalemler) / sum(m for _, m in self.kalemler)
        parcalar = []
        if self.arti:
            parcalar.append("Güçlü: " + ", ".join(self.arti))
        if self.eksi:
            parcalar.append("Zayıf: " + ", ".join(self.eksi))
        return round(puan, 1), " | ".join(parcalar)


def _yuzde(x) -> str:
    return f"%{_f(x) * 100:.0f}"


def hisse_temel_puan(v: dict) -> tuple[float, str]:
    P = _Puanlayici()
    P.ekle(v.get("ROE"), 10, lambda x: _kademe(x, [(0.20, 10), (0.10, 6), (1e-9, 3)]),
           f"ROE {_yuzde(v.get('ROE'))}", f"ROE düşük ({_yuzde(v.get('ROE'))})")
    P.ekle(v.get("Net Kâr Marjı"), 8, lambda x: _kademe(x, [(0.15, 8), (0.05, 5), (1e-9, 2)]),
           f"net marj {_yuzde(v.get('Net Kâr Marjı'))}", "kâr marjı zayıf")
    P.ekle(v.get("Gelir Büyümesi"), 8, lambda x: _kademe(x, [(0.20, 8), (0.05, 5), (1e-9, 2)]),
           f"gelir büyümesi {_yuzde(v.get('Gelir Büyümesi'))}", "gelir küçülüyor")
    P.ekle(v.get("Kâr Büyümesi"), 7, lambda x: _kademe(x, [(0.20, 7), (1e-9, 4)]),
           f"kâr büyümesi {_yuzde(v.get('Kâr Büyümesi'))}", "kâr düşüyor")
    P.ekle(v.get("Borç/Özkaynak"), 8, lambda x: 8 if x < 0.5 else 5 if x < 1 else 2 if x < 2 else 0,
           f"düşük borç (B/Ö {_f(v.get('Borç/Özkaynak')):.1f})",
           f"yüksek borç (B/Ö {_f(v.get('Borç/Özkaynak')):.1f})")
    P.ekle(v.get("Cari Oran"), 6, lambda x: _kademe(x, [(1.5, 6), (1.0, 3)]),
           "likidite iyi", f"cari oran düşük ({_f(v.get('Cari Oran')):.2f})")

    fna, net = _f(v.get("Faaliyet Nakit Akışı")), _f(v.get("Net Kâr"))
    P.ekle(fna, 10, lambda x: (8 + (2 if np.isfinite(net) and 0 < net < x else 0)) if x > 0 else 0,
           "faaliyet nakit akışı pozitif", "faaliyet nakit akışı negatif")
    P.ekle(v.get("Serbest Nakit Akışı"), 8, lambda x: 8 if x > 0 else 0,
           "serbest nakit akışı pozitif", "serbest nakit akışı negatif")
    fk, pddd = _f(v.get("F/K")), _f(v.get("PD/DD"))
    P.ekle(fk, 8, lambda x: 8 if 0 < x <= 15 else 5 if 0 < x <= 25 else 2 if 0 < x <= 40 else 0,
           f"F/K makul ({fk:.1f})", "F/K negatif (zarar)" if fk <= 0 else f"F/K yüksek ({fk:.1f})")
    P.ekle(pddd, 6, lambda x: 6 if 0 < x <= 1.5 else 4 if 0 < x <= 3 else 1 if 0 < x <= 6 else 0,
           f"PD/DD düşük ({pddd:.1f})", "özkaynak negatif" if pddd <= 0 else f"PD/DD yüksek ({pddd:.1f})")
    P.ekle(v.get("Temettü Verimi"), 4, lambda x: _kademe(x, [(0.02, 4), (1e-9, 2)]),
           f"temettü verimi %{_f(v.get('Temettü Verimi')) * 100:.1f}")

    kurumsal, iceriden = _f(v.get("Kurumsal Pay")), _f(v.get("İçeriden Pay"))
    if np.isfinite(kurumsal) or np.isfinite(iceriden):
        ortak = (2 if np.isfinite(kurumsal) and kurumsal >= 0.30 else 0) + \
                (2 if np.isfinite(iceriden) and iceriden >= 0.10 else 0)
        P.ekle(ortak, 4, lambda x: x, "güçlü ortaklık yapısı")
    return P.sonuc()


def kripto_temel(cg: dict | None) -> dict:
    if not cg:
        return {}
    pd_ = _f(cg.get("market_cap"))
    fdv = _f(cg.get("fully_diluted_valuation"))
    hacim = _f(cg.get("total_volume"))
    dolasim, toplam, maks = _f(cg.get("circulating_supply")), _f(cg.get("total_supply")), _f(cg.get("max_supply"))
    payda = maks if np.isfinite(maks) and maks > 0 else toplam
    return {
        "Ad": cg.get("name", ""),
        "Sıra": _f(cg.get("market_cap_rank")),
        "Piyasa Değeri": pd_,
        "FDV": fdv,
        "24s Hacim": hacim,
        "Hacim/PD": hacim / pd_ if pd_ and np.isfinite(hacim) else np.nan,
        "Dolaşımdaki Arz": dolasim,
        "Toplam Arz": toplam,
        "Maks Arz": maks,
        "Dolaşım Oranı": dolasim / payda if np.isfinite(payda) and payda > 0 and np.isfinite(dolasim) else np.nan,
        "FDV/PD": fdv / pd_ if pd_ and np.isfinite(fdv) else np.nan,
        "ATH": _f(cg.get("ath")),
        "ATH'den Uzaklık": _f(cg.get("ath_change_percentage")) / 100,
        "7G %": _f(cg.get("price_change_percentage_7d_in_currency")) / 100,
        "30G %": _f(cg.get("price_change_percentage_30d_in_currency")) / 100,
    }


def kripto_temel_puan(v: dict) -> tuple[float, str]:
    if not v:
        return np.nan, "CoinGecko verisi yok"
    P = _Puanlayici()
    P.ekle(v.get("Sıra"), 10, lambda x: 10 if x <= 10 else 8 if x <= 30 else 5 if x <= 100 else 3 if x <= 250 else 1,
           f"piyasa değeri sırası #{_f(v.get('Sıra')):.0f}", "küçük piyasa değeri")
    P.ekle(v.get("Hacim/PD"), 6, lambda x: _kademe(x, [(0.10, 6), (0.03, 4), (0.01, 2)]),
           "likidite yüksek", "işlem hacmi zayıf")
    P.ekle(v.get("Dolaşım Oranı"), 8, lambda x: _kademe(x, [(0.90, 8), (0.70, 5), (0.50, 3)]),
           f"dolaşımdaki arz oranı {_yuzde(v.get('Dolaşım Oranı'))}",
           f"dolaşımdaki arz oranı düşük ({_yuzde(v.get('Dolaşım Oranı'))}, kilit açılımı riski)")
    P.ekle(v.get("FDV/PD"), 6, lambda x: 6 if x <= 1.1 else 4 if x <= 1.5 else 2 if x <= 2.5 else 0,
           "seyrelme riski düşük", f"FDV piyasa değerinin {_f(v.get('FDV/PD')):.1f} katı")
    return P.sonuc(en_az_kalem=2)
