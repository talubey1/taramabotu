"""
Veri katmanı
- BIST ve ABD hisseleri: Yahoo Finance (yfinance)
- Kripto: Binance herkese açık API (anahtar gerekmez), ulaşılamazsa Yahoo
- Kripto piyasa verisi (piyasa değeri, arz vb.): CoinGecko herkese açık API
"""
from __future__ import annotations

import logging
import os
import pickle
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import requests

log = logging.getLogger("tarama")
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

OHLCV = ["Open", "High", "Low", "Close", "Volume"]
_HTTP = requests.Session()
_HTTP.headers.update({"User-Agent": "tarama-botu/1.0", "Accept": "application/json"})


# ---------------------------------------------------------------------------
# Ortak yardımcılar
# ---------------------------------------------------------------------------
def normalize(df: pd.DataFrame | None) -> pd.DataFrame | None:
    """Her kaynaktan gelen mum verisini tek biçime getirir: Open/High/Low/Close/Volume."""
    if df is None or len(df) == 0:
        return None
    df = df.copy()
    ren = {}
    for c in df.columns:
        if isinstance(c, str) and c.lower() in ("open", "high", "low", "close", "volume"):
            ren[c] = c.lower().title()
    df = df.rename(columns=ren)
    if "Close" not in df.columns and "Adj Close" in df.columns:
        df["Close"] = df["Adj Close"]
    if "Close" not in df.columns:
        return None
    if "Volume" not in df.columns:
        df["Volume"] = 0.0
    for c in ("Open", "High", "Low"):
        if c not in df.columns:
            df[c] = df["Close"]
    cols = OHLCV + (["QuoteVolume"] if "QuoteVolume" in df.columns else [])
    df = df[cols].apply(pd.to_numeric, errors="coerce")
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)  # yerel saat korunur (BIST günlük tarihleri kaymaz)
    df.index = idx
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["Close"])
    for c in ("Open", "High", "Low"):
        df[c] = df[c].fillna(df["Close"])
    df["Volume"] = df["Volume"].fillna(0.0)
    df = df[df["Close"] > 0]
    return df if len(df) else None


def yeniden_ornekle(df: pd.DataFrame, kural: str) -> pd.DataFrame:
    agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    if "QuoteVolume" in df.columns:
        agg["QuoteVolume"] = "sum"
    return df.resample(kural).agg(agg).dropna(subset=["Close"])


class Onbellek:
    """Basit dosya önbelleği (temel veriler için). Süresi dolan kayıt yeniden çekilir."""

    def __init__(self, klasor: str, ad: str, saat: float):
        self.yol = os.path.join(klasor, f"{ad}.pkl")
        self.ttl = saat * 3600
        try:
            with open(self.yol, "rb") as f:
                self.veri = pickle.load(f)
        except Exception:
            self.veri = {}

    def al(self, anahtar):
        kayit = self.veri.get(anahtar)
        if kayit and time.time() - kayit[0] < self.ttl:
            return kayit[1]
        return None

    def koy(self, anahtar, deger):
        self.veri[anahtar] = (time.time(), deger)

    def kaydet(self):
        try:
            os.makedirs(os.path.dirname(self.yol) or ".", exist_ok=True)
            with open(self.yol, "wb") as f:
                pickle.dump(self.veri, f)
        except Exception as e:  # önbellek kritik değil
            log.debug("Önbellek kaydedilemedi: %s", e)


# ---------------------------------------------------------------------------
# Yahoo Finance (BIST + ABD, ayrıca kripto yedeği)
# ---------------------------------------------------------------------------
def _yahoo_aralik(aralik: str) -> tuple[str, str | None]:
    """Ayarlardaki zaman dilimini Yahoo aralığına çevirir. (aralık, yeniden örnekleme kuralı)"""
    a = aralik.lower()
    if a in ("1d", "1g"):
        return "1d", None
    if a in ("1wk", "1w", "1h_hafta"):
        return "1wk", None
    if a in ("1h", "60m"):
        return "60m", None
    if a == "4h":
        return "60m", "4h"
    if a in ("5m", "15m", "30m"):
        return a, None
    raise ValueError(f"Desteklenmeyen zaman dilimi: {aralik}")


def _yahoo_ayir(ham: pd.DataFrame | None, grup: list[str]) -> dict[str, pd.DataFrame]:
    """yf.download çıktısını sembol bazında ayırır (eski/yeni yfinance sürümleriyle uyumlu)."""
    out: dict[str, pd.DataFrame] = {}
    if ham is None or len(ham) == 0:
        return out
    if isinstance(ham.columns, pd.MultiIndex):
        seviye0 = {str(x) for x in ham.columns.get_level_values(0)}
        alanlar = {"Open", "High", "Low", "Close", "Adj Close", "Volume"}
        if seviye0 & alanlar and not (seviye0 & set(grup)):
            ham = ham.swaplevel(0, 1, axis=1)
        mevcut = set(ham.columns.get_level_values(0))
        for s in grup:
            if s in mevcut:
                d = normalize(ham[s])
                if d is not None:
                    out[s] = d
    elif len(grup) == 1:
        d = normalize(ham)
        if d is not None:
            out[grup[0]] = d
    return out


def yahoo_indir(semboller: list[str], aralik: str = "1d", gun: int = 730,
                parca: int = 25) -> dict[str, pd.DataFrame]:
    try:
        import yfinance as yf
    except ImportError as e:
        raise RuntimeError("yfinance kurulu değil. Kurmak için: pip install -r requirements.txt") from e

    yf_aralik, kural = _yahoo_aralik(aralik)
    if yf_aralik == "60m":
        gun = min(gun, 729)
    elif yf_aralik in ("5m", "15m", "30m"):
        gun = min(gun, 59)  # Yahoo 1 saatten kısa mumlarda en fazla 60 gün verir
    baslangic = (datetime.now() - timedelta(days=gun)).strftime("%Y-%m-%d")
    sonuc: dict[str, pd.DataFrame] = {}
    semboller = list(dict.fromkeys(semboller))

    for i in range(0, len(semboller), parca):
        grup = semboller[i:i + parca]
        try:
            ham = yf.download(grup, start=baslangic, interval=yf_aralik, group_by="ticker",
                              auto_adjust=True, progress=False, threads=True)
        except Exception as e:
            log.warning("Yahoo toplu indirme hatası (%s...): %s", grup[0], e)
            ham = None
        sonuc.update(_yahoo_ayir(ham, grup))
        time.sleep(0.4)

    # Toplu indirmede gelmeyenleri tek tek tekrar dene
    for s in [x for x in semboller if x not in sonuc]:
        for deneme in range(2):
            try:
                h = yf.Ticker(s).history(start=baslangic, interval=yf_aralik, auto_adjust=True)
                d = normalize(h)
                if d is not None:
                    sonuc[s] = d
                break
            except Exception as e:
                log.debug("Yahoo tekrar deneme %s: %s", s, e)
                time.sleep(1.5 * (deneme + 1))

    if kural:
        sonuc = {k: yeniden_ornekle(v, kural) for k, v in sonuc.items()}
    return sonuc


# ---------------------------------------------------------------------------
# Binance (kripto)
# ---------------------------------------------------------------------------
# data-api.binance.vision: Binance'in sadece piyasa verisi sunan adresi. ABD'deki bulut
# sunucularından (GitHub, Streamlit vb.) api.binance.com 451 hatası verdiğinde de çalışır.
BINANCE_SUNUCULARI = ["https://data-api.binance.vision", "https://api.binance.com",
                      "https://api1.binance.com", "https://api2.binance.com"]
_calisan_sunucu: list[str] = []
_BINANCE_ARALIK = {"5m": "5m", "15m": "15m", "30m": "30m", "1h": "1h", "4h": "4h", "1d": "1d",
                  "1g": "1d", "1w": "1w", "1wk": "1w"}

STABIL_COINLER = {
    "USDT", "USDC", "FDUSD", "TUSD", "DAI", "USDP", "BUSD", "USDE", "USD1", "PYUSD", "AEUR",
    "EUR", "EURI", "XUSD", "BFUSD", "RLUSD", "USDS", "TRY", "BRL", "GBP", "PAXG", "WBTC", "WBETH",
}


class SembolYok(Exception):
    pass


def _binance_get(yol: str, parametre: dict, zaman_asimi: int = 15):
    sunucular = _calisan_sunucu + [s for s in BINANCE_SUNUCULARI if s not in _calisan_sunucu]
    son_hata = None
    for sunucu in sunucular:
        try:
            r = _HTTP.get(sunucu + yol, params=parametre, timeout=zaman_asimi)
        except requests.RequestException as e:
            son_hata = str(e)
            continue
        if r.status_code == 200:
            if sunucu not in _calisan_sunucu:
                _calisan_sunucu.insert(0, sunucu)
            return r.json()
        if r.status_code == 400:
            raise SembolYok(r.text[:200])
        if r.status_code in (418, 429):
            time.sleep(2)
        son_hata = f"HTTP {r.status_code}"
    raise ConnectionError(f"Binance'e ulaşılamadı: {son_hata}")


def binance_mum(sembol: str, aralik: str = "1d", gun: int = 730,
                kapanmamis_at: bool = True) -> pd.DataFrame | None:
    b_aralik = _BINANCE_ARALIK.get(aralik.lower())
    if not b_aralik:
        raise ValueError(f"Binance için desteklenmeyen zaman dilimi: {aralik}")
    simdi = int(time.time() * 1000)
    baslangic = simdi - gun * 86_400_000
    satirlar: list = []
    while True:
        veri = _binance_get("/api/v3/klines", {"symbol": sembol, "interval": b_aralik,
                                               "startTime": baslangic, "limit": 1000})
        if not veri:
            break
        satirlar.extend(veri)
        if len(veri) < 1000:
            break
        baslangic = int(veri[-1][0]) + 1
        if baslangic >= simdi:
            break
    if not satirlar:
        return None
    df = pd.DataFrame(satirlar, columns=["t", "Open", "High", "Low", "Close", "Volume", "ct",
                                         "QuoteVolume", "n", "tb", "tq", "x"])
    df["ct"] = pd.to_numeric(df["ct"])
    if kapanmamis_at and df["ct"].iloc[-1] > simdi:
        df = df.iloc[:-1]
    df.index = pd.to_datetime(pd.to_numeric(df["t"]), unit="ms")
    return normalize(df[["Open", "High", "Low", "Close", "Volume", "QuoteVolume"]])


def binance_en_hacimli(n: int, karsi: str = "USDT") -> list[str]:
    """Son 24 saatte en çok işlem gören N coini döndürür (stablecoinler hariç)."""
    veri = _binance_get("/api/v3/ticker/24hr", {})
    adaylar = []
    for s in veri:
        sym = s.get("symbol", "")
        if not sym.endswith(karsi):
            continue
        baz = sym[: -len(karsi)]
        if not baz or baz in STABIL_COINLER or baz.endswith(("DOWN", "BULL", "BEAR")):
            continue
        hacim = float(s.get("quoteVolume") or 0)
        if hacim <= 0 or int(s.get("count") or 0) == 0:
            continue
        adaylar.append((hacim, baz))
    adaylar.sort(reverse=True)
    return [b for _, b in adaylar[:n]]


def kripto_indir(coinler: list[str], karsi: str = "USDT", aralik: str = "1d", gun: int = 730,
                 kapanmamis_at: bool = True, eszamanli: int = 4) -> tuple[dict, dict]:
    """Dönüş: ({coin: df}, {coin: kaynak})"""
    sonuc: dict[str, pd.DataFrame] = {}
    kaynak: dict[str, str] = {}
    try:
        _binance_get("/api/v3/time", {})
        binance_var = True
    except Exception as e:
        log.warning("%s", e)
        binance_var = False

    if binance_var:
        with ThreadPoolExecutor(max_workers=eszamanli) as ex:
            isler = {ex.submit(binance_mum, f"{c}{karsi}", aralik, gun, kapanmamis_at): c for c in coinler}
            for f in as_completed(isler):
                c = isler[f]
                try:
                    d = f.result()
                except SembolYok:
                    log.debug("Binance'te %s%s paritesi yok", c, karsi)
                    d = None
                except Exception as e:
                    log.debug("Binance %s hatası: %s", c, e)
                    d = None
                if d is not None:
                    sonuc[c] = d
                    kaynak[c] = "Binance"

    eksik = [c for c in coinler if c not in sonuc]
    if eksik:
        log.info("Kripto: %d coin Yahoo'dan deneniyor (%s)", len(eksik), ", ".join(eksik[:8]))
        try:
            y_aralik = "1wk" if aralik.lower() in ("1w", "1wk") else aralik
            y = yahoo_indir([f"{c}-USD" for c in eksik], y_aralik, gun)
            for c in eksik:
                d = y.get(f"{c}-USD")
                if d is not None:
                    sonuc[c] = d
                    kaynak[c] = "Yahoo"
        except Exception as e:
            log.warning("Yahoo kripto yedeği başarısız: %s", e)
    return sonuc, kaynak


def coingecko_piyasa(sayfa: int = 2) -> dict[str, dict]:
    """Piyasa değerine göre ilk 250*sayfa coinin piyasa verisi. Anahtar: sembol (BTC)."""
    url = "https://api.coingecko.com/api/v3/coins/markets"
    out: dict[str, dict] = {}
    for p in range(1, sayfa + 1):
        try:
            r = _HTTP.get(url, params={"vs_currency": "usd", "order": "market_cap_desc",
                                       "per_page": 250, "page": p,
                                       "price_change_percentage": "7d,30d"}, timeout=20)
        except requests.RequestException as e:
            log.warning("CoinGecko'ya ulaşılamadı: %s", e)
            break
        if r.status_code != 200:
            log.warning("CoinGecko HTTP %s (istek sınırı olabilir)", r.status_code)
            break
        for c in r.json():
            sym = str(c.get("symbol", "")).upper()
            if sym and sym not in out:  # aynı sembolden en büyük piyasa değerli olan kalır
                out[sym] = c
        time.sleep(1.5)
    return out


# ---------------------------------------------------------------------------
# Piyasa bazında indirme
# ---------------------------------------------------------------------------
def yahoo_sembol(piyasa: str, sembol: str) -> str:
    s = sembol.upper().strip()
    if piyasa == "bist" and not s.endswith(".IS"):
        return s + ".IS"
    return s


def piyasa_indir(piyasa: str, semboller: list[str], A, aralik: str | None = None,
                 gun: int | None = None) -> tuple[dict, dict]:
    """Dönüş: ({görünen sembol: df}, {görünen sembol: kaynak})"""
    aralik = aralik or A.ZAMAN_DILIMI.get(piyasa, "1d")
    gun = gun or A.GECMIS_GUN
    if piyasa == "kripto":
        return kripto_indir(semboller, A.KRIPTO_KARSI, aralik, gun,
                            A.KAPANMAMIS_MUMU_AT, A.ESZAMANLI_ISTEK)
    eslesme = {yahoo_sembol(piyasa, s): s.upper().replace(".IS", "") for s in semboller}
    ham = yahoo_indir(list(eslesme), aralik, gun)
    veri = {eslesme[k]: v for k, v in ham.items()}
    return veri, {k: "Yahoo" for k in veri}


def karsilastirma_indir(piyasa: str, A) -> pd.DataFrame | None:
    sembol = A.KARSILASTIRMA.get(piyasa)
    if not sembol:
        return None
    try:
        if piyasa == "kripto":
            d, _ = kripto_indir([sembol], A.KRIPTO_KARSI, A.ZAMAN_DILIMI.get(piyasa, "1d"),
                                A.GECMIS_GUN, A.KAPANMAMIS_MUMU_AT, 1)
            return d.get(sembol)
        d = yahoo_indir([sembol], A.ZAMAN_DILIMI.get(piyasa, "1d"), A.GECMIS_GUN)
        return d.get(sembol)
    except Exception as e:
        log.warning("Karşılaştırma verisi (%s) alınamadı: %s", sembol, e)
        return None
