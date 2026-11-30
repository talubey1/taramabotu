"""
Teknik göstergeler - saf pandas/numpy (TA-Lib gerekmez).
Hesaplamalar TradingView'daki yöntemlerle uyumludur (RSI/ATR/ADX için Wilder ortalaması).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def rma(s: pd.Series, n: int) -> pd.Series:
    """Wilder ortalaması (RSI, ATR, ADX'te kullanılan)."""
    return s.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    kazanc = rma(d.clip(lower=0), n)
    kayip = rma((-d).clip(lower=0), n)
    rs = kazanc / kayip.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out = out.where(~((kayip == 0) & kazanc.notna()), 100.0)
    return out


def macd(close: pd.Series, hizli: int = 12, yavas: int = 26, sinyal: int = 9):
    m = ema(close, hizli) - ema(close, yavas)
    s = m.ewm(span=sinyal, adjust=False, min_periods=sinyal).mean()
    return m, s, m - s


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0):
    orta = sma(close, n)
    std = close.rolling(n, min_periods=n).std(ddof=0)
    ust, alt = orta + k * std, orta - k * std
    yuzde_b = (close - alt) / (ust - alt).replace(0, np.nan)
    genislik = (ust - alt) / orta
    return orta, ust, alt, yuzde_b, genislik


def true_range(df: pd.DataFrame) -> pd.Series:
    onceki = df["Close"].shift(1)
    return pd.concat([df["High"] - df["Low"], (df["High"] - onceki).abs(),
                      (df["Low"] - onceki).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return rma(true_range(df), n)


def adx(df: pd.DataFrame, n: int = 14):
    yukari = df["High"].diff()
    asagi = -df["Low"].diff()
    arti_dm = pd.Series(np.where((yukari > asagi) & (yukari > 0), yukari, 0.0), index=df.index)
    eksi_dm = pd.Series(np.where((asagi > yukari) & (asagi > 0), asagi, 0.0), index=df.index)
    tr = rma(true_range(df), n).replace(0, np.nan)
    arti_di = 100 * rma(arti_dm, n) / tr
    eksi_di = 100 * rma(eksi_dm, n) / tr
    dx = 100 * (arti_di - eksi_di).abs() / (arti_di + eksi_di).replace(0, np.nan)
    return rma(dx, n), arti_di, eksi_di


def obv(df: pd.DataFrame) -> pd.Series:
    yon = np.sign(df["Close"].diff()).fillna(0)
    return (yon * df["Volume"]).cumsum()


def hesapla(df: pd.DataFrame, A) -> pd.DataFrame:
    """Tüm göstergeleri ekler ve yeni bir DataFrame döndürür."""
    d = df.copy()
    c = d["Close"]
    # 9/21/50/200 puanlamada kullanıldığı için her zaman hesaplanır
    for n in sorted(set(A.EMA_PERIYOTLARI) | {9, 21, 50, 200}):
        d[f"EMA{n}"] = ema(c, n)
    for n in A.SMA_PERIYOTLARI:
        d[f"SMA{n}"] = sma(c, n)

    d["MACD"], d["MACD_SINYAL"], d["MACD_HIST"] = macd(c, *A.MACD)
    d["RSI"] = rsi(c, A.RSI_PERIYOT)
    (d["BB_ORTA"], d["BB_UST"], d["BB_ALT"], d["BB_YUZDE"], d["BB_GENISLIK"]) = bollinger(c, *A.BOLLINGER)
    d["ATR"] = atr(d, A.ATR_PERIYOT)
    d["ADX"], d["ARTI_DI"], d["EKSI_DI"] = adx(d, A.ADX_PERIYOT)

    d["OBV"] = obv(d)
    d["OBV_EMA"] = ema(d["OBV"], 20)
    n = A.HACIM_ORTALAMA
    d["HACIM_ORT"] = d["Volume"].rolling(n, min_periods=max(5, n // 2)).mean().shift(1)
    d["RVOL"] = d["Volume"] / d["HACIM_ORT"].replace(0, np.nan)
    tutar = d["QuoteVolume"] if "QuoteVolume" in d.columns else c * d["Volume"]
    d["ISLEM_TUTARI_ORT"] = tutar.rolling(n, min_periods=max(5, n // 2)).mean()

    k = A.KIRILIM_PENCERESI
    d["ONCEKI_ZIRVE"] = d["High"].rolling(k, min_periods=k).max().shift(1)
    d["ONCEKI_DIP"] = d["Low"].rolling(k, min_periods=k).min().shift(1)
    # Bollinger sıkışması: bant genişliği son 120 mumun en dar %10'unda
    d["BB_SIKISMA"] = d["BB_GENISLIK"] <= d["BB_GENISLIK"].rolling(120, min_periods=60).quantile(0.10)
    return d
