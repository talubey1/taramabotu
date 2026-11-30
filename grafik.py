"""Sembol grafiği: mumlar + EMA + Bollinger + destek/direnç + stop/hedef + AL/SAT noktaları,
hacim, MACD ve RSI panelleri."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.gridspec import GridSpec  # noqa: E402

import bicim  # noqa: E402

YESIL, KIRMIZI = "#26a69a", "#ef5350"


def ciz(satir: dict, det: dict, A, yol: str) -> str:
    d = det["d"].iloc[-A.GRAFIK_MUM_SAYISI:]
    n = len(d)
    x = np.arange(n)
    o, h, l, c = (d[k].to_numpy() for k in ("Open", "High", "Low", "Close"))
    yukselen = c >= o
    renk = np.where(yukselen, YESIL, KIRMIZI)

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
    fig = plt.figure(figsize=(11, 7.4), dpi=120)
    gs = GridSpec(4, 1, height_ratios=[3.4, 0.9, 1.1, 1.0], hspace=0.05, figure=fig)
    ax = fig.add_subplot(gs[0])
    axv = fig.add_subplot(gs[1], sharex=ax)
    axm = fig.add_subplot(gs[2], sharex=ax)
    axr = fig.add_subplot(gs[3], sharex=ax)

    # Mumlar
    govde = np.abs(c - o)
    govde = np.maximum(govde, (h - l).mean() * 0.02)
    ax.vlines(x, l, h, color=renk, linewidth=0.7)
    ax.bar(x, govde, bottom=np.minimum(o, c), color=renk, width=0.7, linewidth=0)

    gun_ici_mod = "VWAP" in d.columns
    ax.fill_between(x, d["BB_UST"], d["BB_ALT"], color="#90a4ae", alpha=0.13, label="Bollinger (20,2)")
    cizgiler_ = ((("EMA9", "#f39c12", 1.0), ("EMA21", "#2962ff", 1.1), ("VWAP", "#8e24aa", 1.6)) if gun_ici_mod else
                 (("EMA21", "#f39c12", 1.0), ("EMA50", "#2962ff", 1.2), ("EMA200", "#8e24aa", 1.4)))
    for kolon, r, kalinlik in cizgiler_:
        if d[kolon].notna().any():
            ax.plot(x, d[kolon], color=r, lw=kalinlik, label=kolon)
    if gun_ici_mod:  # seans ayırıcıları
        yeni = np.flatnonzero(np.r_[False, d["SEANS"].to_numpy()[1:] != d["SEANS"].to_numpy()[:-1]])
        for i in yeni:
            for a in (ax,):
                a.axvline(i - 0.5, color="#bdbdbd", lw=0.7, ls=":")

    # Destek/direnç, stop ve hedef çizgileri (etiketler üst üste binmesin diye aralıklandırılır)
    cizgiler = [(s_, "#2e7d32", "--", "D") for s_, _ in det["destek"][:2]]
    cizgiler += [(s_, "#c62828", "--", "R") for s_, _ in det["direnc"][:2]]
    sh = det.get("sh") or {}
    if sh:
        cizgiler += [(sh["stop"], "#b71c1c", ":", "Stop"), (sh["hedef1"], "#1b5e20", ":", "H1"),
                     (sh["hedef2"], "#1b5e20", ":", "H2")]
    for seviye, r, stil, _ in cizgiler:
        ax.axhline(seviye, color=r, ls=stil, lw=0.9, alpha=0.85)
    alt_y, ust_y = ax.get_ylim()
    bosluk = (ust_y - alt_y) * 0.045
    son_y = -np.inf
    for seviye, r, _, etiket in sorted(cizgiler):
        y = max(seviye, son_y + bosluk)
        ax.text(n + 0.5, y, f" {etiket} {bicim.fiyat(seviye)}", color=r, fontsize=6.8, va="center")
        son_y = y

    # Backtest AL / SAT noktaları
    konum = {t: i for i, t in enumerate(d.index)}
    aralik = (h.max() - l.min()) * 0.03
    al_x, al_y, sat_x, sat_y = [], [], [], []

    def isaretle(t, giris_mi):
        short = t.get("Yön") == "Short"
        anahtar = "Giriş Tarihi" if giris_mi else "Çıkış Tarihi"
        if t.get(anahtar) not in konum:
            return
        i = konum[t[anahtar]]
        if giris_mi != short:   # long girişi veya short çıkışı = alım (▲)
            al_x.append(i)
            al_y.append(l[i] - aralik)
        else:                   # long çıkışı veya short girişi = satım (▼)
            sat_x.append(i)
            sat_y.append(h[i] + aralik)

    for t in det.get("islemler", []):
        isaretle(t, True)
        isaretle(t, False)
    acik = (det.get("bt") or {}).get("Açık Pozisyon")
    if acik:
        isaretle(acik, True)
    if al_x:
        ax.scatter(al_x, al_y, marker="^", color="#00c853", s=55, zorder=5, label="AL", edgecolors="#1b5e20")
    if sat_x:
        ax.scatter(sat_x, sat_y, marker="v", color="#d50000", s=55, zorder=5, label="SAT", edgecolors="#7f0000")

    ax.legend(loc="upper left", fontsize=7, ncol=6, frameon=False)
    ax.set_xlim(-1, n + 9)
    ax.grid(alpha=0.15)
    baslik = (f"{satir['Sembol']}  ({satir['Piyasa']})   Fiyat {bicim.fiyat(satir['Fiyat'])}   |   "
              f"Genel Puan {bicim.sayi(satir['Genel Puan'], 0)}  {satir['Karar']}   |   {satir['Sinyal Durumu']}")
    ax.set_title(baslik, fontsize=10, loc="left", fontweight="bold")

    # Hacim
    axv.bar(x, d["Volume"], color=renk, alpha=0.55, width=0.7)
    axv.plot(x, d["HACIM_ORT"], color="#424242", lw=0.8)
    axv.set_ylabel("Hacim", fontsize=7)
    axv.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: bicim.buyuk(v)))
    axv.grid(alpha=0.15)

    # MACD
    hist = d["MACD_HIST"].to_numpy()
    axm.bar(x, hist, color=np.where(hist >= 0, YESIL, KIRMIZI), width=0.7, alpha=0.55)
    axm.plot(x, d["MACD"], color="#2962ff", lw=1.0, label="MACD")
    axm.plot(x, d["MACD_SINYAL"], color="#ff6d00", lw=1.0, label="Sinyal")
    axm.axhline(0, color="#9e9e9e", lw=0.6)
    axm.set_ylabel("MACD", fontsize=7)
    axm.legend(loc="upper left", fontsize=6.5, ncol=2, frameon=False)
    axm.grid(alpha=0.15)

    # RSI
    axr.plot(x, d["RSI"], color="#7e57c2", lw=1.1)
    axr.axhspan(30, 70, color="#ede7f6", alpha=0.5)
    for seviye in (30, 50, 70):
        axr.axhline(seviye, color="#9e9e9e", lw=0.6, ls="--" if seviye != 50 else ":")
    axr.set_ylim(0, 100)
    axr.set_ylabel("RSI", fontsize=7)
    axr.grid(alpha=0.15)

    adim = np.linspace(0, n - 1, 8).astype(int)
    gun_ici = any((t.hour or t.minute) for t in d.index[-5:])
    axr.set_xticks(adim)
    axr.set_xticklabels([d.index[i].strftime("%d.%m %H:%M" if gun_ici else "%d.%m.%y") for i in adim])
    for a in (ax, axv, axm):
        plt.setp(a.get_xticklabels(), visible=False)

    fig.savefig(yol, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return yol
