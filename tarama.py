#!/usr/bin/env python3
"""
HİSSE & KRİPTO TARAMA BOTU
==========================
BIST, ABD hisseleri ve kripto paraları teknik + temel analizle tarar,
puanlar, AL/SAT sinyali, stop ve hedef üretir, geriye dönük test yapar ve
sonuçları Excel / PDF olarak kaydeder (isteğe bağlı Telegram'a gönderir).

Örnekler:
  python tarama.py                         # gün içi (day trade) tarama, ayarlar.py'deki piyasalar
  python tarama.py --mod gunluk            # günlük mumlarla (swing) tarama
  python tarama.py --her 15                # gün içi: her 15 dk'da bir, sadece açık piyasalar
  python tarama.py --piyasa bist           # sadece BIST
  python tarama.py --bist THYAO ASELS --kripto BTC ETH
  python tarama.py --zaman 4h --piyasa kripto
  python tarama.py --cikti excel           # sadece Excel
  python tarama.py --her 60                # her 60 dakikada bir tekrar tara
  python tarama.py --demo                  # internetsiz deneme (sentetik veri)

Bu program yatırım tavsiyesi değildir.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

import ayarlar as A
import backtest
import indikatorler as ind
import sinyaller as sig
import temel
import veri

log = logging.getLogger("tarama")

PIYASA_AD = {"bist": "BIST", "abd": "ABD", "kripto": "Kripto"}

ANA_KOLONLAR = [
    "Piyasa", "Sembol", "Ad", "Fiyat", "Tarih", "Son Mum %", "1H %", "1A %", "3A %", "1Y %",
    "Genel Puan", "Teknik Puan", "Temel Puan", "Karar", "Sinyal Durumu", "Trend", "Sinyaller",
    "RSI", "MACD", "ADX", "RVOL", "ATR %", "Endekse Göre 3A",
    "Destek 1", "Destek 2", "Direnç 1", "Direnç 2", "Stop", "Stop %", "Hedef 1", "Hedef 1 %",
    "Hedef 2", "Direnç R/R", "Ort. İşlem Hacmi", "Likidite",
    "BT İşlem", "BT Kazanma %", "BT Ort. Getiri", "BT Toplam Getiri", "Al-Tut Getirisi",
    "BT Maks. Düşüş", "BT Kâr Faktörü", "Temel Yorum", "Kaynak",
]


# ---------------------------------------------------------------------------
# Tek sembol analizi
# ---------------------------------------------------------------------------
def sinyal_durumu(bt: dict, islemler: list[dict], d: pd.DataFrame, A) -> str:
    w = A.SINYAL_PENCERESI
    tarihler = d.index
    son_w = set(tarihler[-w:])
    if bt.get("Bekleyen") == "giris":
        return "YENİ AL"
    if bt.get("Bekleyen") == "cikis":
        return "YENİ SAT"
    acik = bt.get("Açık Pozisyon")
    if acik:
        once = len(tarihler) - 1 - tarihler.get_loc(acik["Giriş Tarihi"])
        g = acik["Güncel Getiri %"] * 100
        if acik["Giriş Tarihi"] in son_w:
            return "AL (bu mum)" if once == 0 else f"AL ({once} mum önce)"
        return f"POZİSYONDA ({g:+.1f}%)"
    if islemler and islemler[-1]["Çıkış Tarihi"] in son_w:
        t = islemler[-1]
        once = len(tarihler) - 1 - tarihler.get_loc(t["Çıkış Tarihi"])
        ne_zaman = "bu mum" if once == 0 else f"{once} mum önce"
        return f"SAT ({ne_zaman}, {t['Çıkış Nedeni']})"
    return "BEKLE"


def analiz_et(piyasa: str, sembol: str, df: pd.DataFrame, endeks: pd.DataFrame | None,
              kaynak: str, A) -> tuple[dict, dict] | None:
    if df is None or len(df) < 60:
        log.info("  %s: yetersiz veri (%s mum), atlandı", sembol, 0 if df is None else len(df))
        return None
    d = ind.hesapla(df, A)
    o = sig.olaylar(d)
    puan = sig.puan_serisi(d, o, A)
    s = d.iloc[-1]
    c = d["Close"]
    fiyat = float(s["Close"])
    destek, direnc = sig.destek_direnc(d, A)
    d1 = destek[0][0] if destek else None
    r1 = direnc[0][0] if direnc else None
    sh = sig.stop_hedef(fiyat, float(s["ATR"]), d1, A)
    metinler, _ = sig.sinyal_metinleri(d, o, A)
    if r1 is None:
        metinler.append("Yakın direnç yok (zirve bölgesi)")
    bt, islemler = backtest.calistir(d, puan, A)
    teknik = float(puan.iloc[-1]) if np.isfinite(puan.iloc[-1]) else np.nan
    hacim = float(s["ISLEM_TUTARI_ORT"])
    min_hacim = A.MIN_ISLEM_HACMI.get(piyasa, 0)

    satir = {
        "Piyasa": PIYASA_AD[piyasa], "Sembol": sembol, "Ad": "", "Fiyat": fiyat,
        "Tarih": d.index[-1],
        "Son Mum %": float(c.iloc[-1] / c.iloc[-2] - 1),
        "1H %": sig.degisim(c, 7), "1A %": sig.degisim(c, 30),
        "3A %": sig.degisim(c, 90), "1Y %": sig.degisim(c, 365),
        "Teknik Puan": round(teknik, 1) if np.isfinite(teknik) else np.nan,
        "Temel Puan": np.nan,
        "Genel Puan": round(teknik, 1) if np.isfinite(teknik) else np.nan,
        "Karar": sig.karar(teknik, A),
        "Sinyal Durumu": sinyal_durumu(bt, islemler, d, A),
        "Trend": sig.trend_etiketi(s),
        "Sinyaller": "; ".join(metinler),
        "RSI": float(s["RSI"]), "MACD": "Pozitif" if s["MACD"] > s["MACD_SINYAL"] else "Negatif",
        "ADX": float(s["ADX"]), "RVOL": float(s["RVOL"]),
        "ATR %": float(s["ATR"]) / fiyat,
        "Endekse Göre 3A": sig.goreli_guc(c, endeks["Close"] if endeks is not None else None),
        "Destek 1": d1, "Destek 2": destek[1][0] if len(destek) > 1 else np.nan,
        "Direnç 1": r1, "Direnç 2": direnc[1][0] if len(direnc) > 1 else np.nan,
        "Stop": sh.get("stop"), "Stop %": sh.get("stop_yuzde"),
        "Hedef 1": sh.get("hedef1"), "Hedef 1 %": sh.get("hedef1_yuzde"), "Hedef 2": sh.get("hedef2"),
        "Direnç R/R": (r1 - fiyat) / sh["risk"] if r1 is not None and sh.get("risk") else np.nan,
        "Ort. İşlem Hacmi": hacim,
        "Likidite": "Yeterli" if np.isfinite(hacim) and hacim >= min_hacim else "Düşük",
        "BT İşlem": bt.get("İşlem Sayısı", 0), "BT Kazanma %": bt.get("Kazanma Oranı"),
        "BT Ort. Getiri": bt.get("Ort. Getiri"), "BT Toplam Getiri": bt.get("Toplam Getiri"),
        "Al-Tut Getirisi": bt.get("Al-Tut Getirisi"), "BT Maks. Düşüş": bt.get("Maks. Düşüş"),
        "BT Kâr Faktörü": bt.get("Kâr Faktörü"),
        "Temel Yorum": "", "Kaynak": kaynak,
    }
    detay = {"d": d, "puan": puan, "islemler": islemler, "bt": bt, "destek": destek,
             "direnc": direnc, "sh": sh, "temel": None, "piyasa": piyasa}
    return satir, detay


# ---------------------------------------------------------------------------
# Temel analiz birleştirme
# ---------------------------------------------------------------------------
def temel_ekle(piyasa: str, satirlar: list[dict], detaylar: dict, A, demo_mod: bool):
    if not satirlar:
        return
    sirali = sorted(satirlar, key=lambda r: -(r["Teknik Puan"] if np.isfinite(r["Teknik Puan"]) else -1))
    n = A.TEMEL_ANALIZ_ILK_N or len(sirali)
    secilen = [r["Sembol"] for r in sirali[:n]]
    log.info("  Temel analiz: %d sembol", len(secilen))

    if piyasa == "kripto":
        if demo_mod:
            import demo
            cg = demo.coingecko(secilen)
        else:
            cg = veri.coingecko_piyasa()
        temel_veri = {s: temel.kripto_temel(cg.get(s.upper())) for s in secilen}
        puanla = temel.kripto_temel_puan
    else:
        if demo_mod:
            import demo
            temel_veri = {s: demo.hisse_temel(s) for s in secilen}
        else:
            onb = veri.Onbellek(A.ONBELLEK_KLASORU, f"temel_{piyasa}", A.TEMEL_ONBELLEK_SAAT)
            temel_veri = temel.hisse_temel_toplu(piyasa, secilen, A, onb)
        puanla = temel.hisse_temel_puan

    w = A.TEKNIK_AGIRLIK
    for r in satirlar:
        v = temel_veri.get(r["Sembol"])
        if not v:
            continue
        p, yorum = puanla(v)
        r["Ad"] = v.get("Ad") or r["Ad"]
        r["Temel Puan"] = p
        r["Temel Yorum"] = yorum
        if np.isfinite(p) and np.isfinite(r["Teknik Puan"]):
            r["Genel Puan"] = round(w * r["Teknik Puan"] + (1 - w) * p, 1)
            r["Karar"] = sig.karar(r["Genel Puan"], A)
        detaylar[(r["Piyasa"], r["Sembol"])]["temel"] = v


# ---------------------------------------------------------------------------
# Tarama
# ---------------------------------------------------------------------------
def evren_olustur(args, A, varsayilan: list[str] | None = None) -> dict[str, list[str]]:
    ozel = {"bist": args.bist, "abd": args.abd, "kripto": args.kripto}
    if args.piyasa:
        piyasalar = args.piyasa
    elif any(ozel.values()):
        piyasalar = [p for p, v in ozel.items() if v]
    else:
        piyasalar = varsayilan or A.PIYASALAR

    evren = {}
    for p in piyasalar:
        if ozel.get(p):
            liste = ozel[p]
        elif args.demo:
            import demo
            liste = demo.semboller(p)
        elif p == "bist":
            liste = A.BIST_HISSELERI + A.BIST_EKSTRA
        elif p == "abd":
            liste = A.ABD_HISSELERI
        elif p == "kripto":
            liste = A.KRIPTO_COINLER
            if A.KRIPTO_OTOMATIK_ILK_N:
                try:
                    liste = veri.binance_en_hacimli(A.KRIPTO_OTOMATIK_ILK_N, A.KRIPTO_KARSI)
                    log.info("Kripto: Binance hacim sıralamasından ilk %d coin seçildi", len(liste))
                except Exception as e:
                    log.warning("Otomatik coin listesi alınamadı, ayarlardaki liste kullanılıyor: %s", e)
        else:
            log.warning("Bilinmeyen piyasa: %s", p)
            continue
        evren[p] = list(dict.fromkeys(s.upper().replace(".IS", "") for s in liste))
    return evren


def tarama_yap(args, A) -> dict:
    t0 = time.time()
    evren = evren_olustur(args, A)
    satirlar: list[dict] = []
    detaylar: dict = {}
    eksikler: dict[str, list[str]] = {}

    for p, semboller in evren.items():
        log.info("%s taranıyor: %d sembol (%s)", PIYASA_AD[p], len(semboller), A.ZAMAN_DILIMI.get(p, "1d"))
        if args.demo:
            import demo
            veriler, kaynak = demo.veri(p, semboller)
            endeks = demo.endeks(p)
        else:
            try:
                veriler, kaynak = veri.piyasa_indir(p, semboller, A)
            except Exception as e:
                log.error("%s verisi alınamadı: %s", PIYASA_AD[p], e)
                continue
            endeks = veri.karsilastirma_indir(p, A)
        eksikler[PIYASA_AD[p]] = [s for s in semboller if s not in veriler]
        log.info("  Veri alındı: %d/%d", len(veriler), len(semboller))
        if eksikler[PIYASA_AD[p]]:
            log.info("  Verisi gelmeyenler: %s", ", ".join(eksikler[PIYASA_AD[p]]))

        piyasa_satir = []
        for s in semboller:
            if s not in veriler:
                continue
            try:
                sonuc = analiz_et(p, s, veriler[s], endeks, kaynak.get(s, ""), A)
            except Exception as e:
                log.warning("  %s analiz hatası: %s", s, e)
                log.debug("ayrıntı", exc_info=True)
                continue
            if sonuc:
                satir, detay = sonuc
                piyasa_satir.append(satir)
                detaylar[(satir["Piyasa"], s)] = detay

        if A.TEMEL_ANALIZ:
            try:
                temel_ekle(p, piyasa_satir, detaylar, A, args.demo)
            except Exception as e:
                log.warning("  Temel analiz yapılamadı: %s", e)
                log.debug("ayrıntı", exc_info=True)
        satirlar.extend(piyasa_satir)

    if not satirlar:
        log.error("Hiç sonuç üretilemedi. İnternet bağlantınızı ve sembol listelerini kontrol edin.")
        return {}

    tablo = pd.DataFrame(satirlar)[ANA_KOLONLAR]
    tablo = tablo.sort_values(["Genel Puan", "Teknik Puan"], ascending=False, na_position="last")
    tablo = tablo.reset_index(drop=True)

    zaman = datetime.now()
    meta = {
        "zaman": zaman, "demo": bool(args.demo), "sure": time.time() - t0, "mod": "gunluk",
        "zaman_dilimi": {PIYASA_AD[p]: A.ZAMAN_DILIMI.get(p, "1d") for p in evren},
        "taranan": {PIYASA_AD[p]: len(v) for p, v in evren.items()}, "eksikler": eksikler,
    }

    os.makedirs(A.CIKTI_KLASORU, exist_ok=True)
    ek = "_DEMO" if args.demo else ""
    taban = os.path.join(A.CIKTI_KLASORU, f"tarama{ek}_{zaman:%Y%m%d_%H%M}")
    dosyalar = []
    formatlar = args.cikti or A.CIKTI_FORMATLARI
    if "excel" in formatlar:
        import rapor_excel
        yol = rapor_excel.olustur(tablo, detaylar, meta, f"{taban}.xlsx", A)
        dosyalar.append(yol)
        log.info("Excel kaydedildi: %s", yol)
    if "pdf" in formatlar:
        import rapor_pdf
        yol = rapor_pdf.olustur(tablo, detaylar, meta, f"{taban}.pdf", A)
        dosyalar.append(yol)
        log.info("PDF kaydedildi: %s", yol)

    konsol_ozeti(tablo, meta, A)

    if A.TELEGRAM_TOKEN and A.TELEGRAM_CHAT_ID and not args.telegram_yok:
        import telegram_bildirim
        telegram_bildirim.gonder(tablo, meta, dosyalar if A.TELEGRAM_DOSYA_GONDER else [], A)
    return {"tablo": tablo, "detaylar": detaylar, "dosyalar": dosyalar, "meta": meta}


def konsol_ozeti(tablo: pd.DataFrame, meta: dict, A):
    print()
    print("=" * 96)
    baslik = f" TARAMA SONUCU  {meta['zaman']:%d.%m.%Y %H:%M}  ({meta['sure']:.0f} sn)"
    print(baslik + ("   [DEMO - SENTETİK VERİ]" if meta["demo"] else ""))
    print("=" * 96)
    goster = tablo[tablo["Likidite"] == "Yeterli"].head(15)
    print(f"{'#':>2} {'Sembol':<10} {'Piyasa':<7} {'Fiyat':>12} {'Genel':>6} {'Tekn.':>6} {'Temel':>6} "
          f"{'Karar':<10} {'Durum':<24}")
    print("-" * 96)
    def p(x):
        return f"{x:.0f}" if np.isfinite(x) else "-"

    for i, (_, r) in enumerate(goster.iterrows(), 1):
        print(f"{i:>2} {r['Sembol']:<10} {r['Piyasa']:<7} {_fiyat(r['Fiyat']):>12} {p(r['Genel Puan']):>6} "
              f"{p(r['Teknik Puan']):>6} {p(r['Temel Puan']):>6} {r['Karar']:<10} {r['Sinyal Durumu']:<24}")
    yeni_al = tablo[tablo["Sinyal Durumu"] == "YENİ AL"]["Sembol"].tolist()
    yeni_sat = tablo[tablo["Sinyal Durumu"] == "YENİ SAT"]["Sembol"].tolist()
    print("-" * 96)
    print("Yeni AL sinyali :", ", ".join(yeni_al) or "-")
    print("Yeni SAT sinyali:", ", ".join(yeni_sat) or "-")
    print("Not: Yatırım tavsiyesi değildir.")
    print()


def _fiyat(x: float) -> str:
    if not np.isfinite(x):
        return "-"
    if abs(x) < 1:
        return f"{x:.6f}"
    if abs(x) < 100:
        return f"{x:.4f}"
    return f"{x:,.2f}"


def argumanlar():
    ap = argparse.ArgumentParser(description="Hisse & kripto tarama botu",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--mod", choices=["gunici", "gunluk"],
                    help="gunici = gün içi / day trade, gunluk = günlük mumlarla swing (varsayılan: ayarlar.py)")
    ap.add_argument("--piyasa", nargs="+", choices=["bist", "abd", "kripto"], help="taranacak piyasalar")
    ap.add_argument("--bist", nargs="+", metavar="KOD", help="ayarlardaki BIST listesi yerine bu hisseler")
    ap.add_argument("--abd", nargs="+", metavar="KOD", help="ayarlardaki ABD listesi yerine bu hisseler")
    ap.add_argument("--kripto", nargs="+", metavar="COIN", help="ayarlardaki kripto listesi yerine bu coinler")
    ap.add_argument("--zaman", choices=["5m", "15m", "30m", "1h", "4h", "1d", "1wk"],
                    help="tüm piyasalar için zaman dilimi (gün içi modda 5m/15m/30m/1h)")
    ap.add_argument("--acik", action="store_true", help="gün içi modda sadece seansı açık piyasaları tara")
    ap.add_argument("--cikti", nargs="+", choices=["excel", "pdf", "yok"], help="çıktı biçimleri")
    ap.add_argument("--temel-yok", action="store_true", help="temel analizi atla (daha hızlı)")
    ap.add_argument("--telegram-yok", action="store_true", help="Telegram'a gönderme")
    ap.add_argument("--her", type=float, metavar="DAKIKA", help="taramayı her N dakikada bir tekrarla")
    ap.add_argument("--demo", action="store_true", help="internet olmadan sentetik veriyle dene")
    ap.add_argument("--komut", metavar="METIN", help="Telegram komutunu çalıştır (Cloudflare köprüsü kullanır)")
    ap.add_argument("-v", "--ayrintili", action="store_true", help="ayrıntılı günlük")
    return ap.parse_args()


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = argumanlar()
    logging.basicConfig(level=logging.DEBUG if args.ayrintili else logging.INFO,
                        format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    if not args.ayrintili:
        for gurultu in ("urllib3", "matplotlib", "PIL", "peewee"):
            logging.getLogger(gurultu).setLevel(logging.WARNING)

    if args.temel_yok:
        A.TEMEL_ANALIZ = False
    if args.komut:
        import telegram_komut
        telegram_komut.komut_calistir(args.komut, args, A)
        return
    mod = args.mod or getattr(A, "VARSAYILAN_MOD", "gunluk")
    if mod == "gunici":
        import gunici
        if args.zaman and args.zaman not in gunici.ARALIK_DK:
            log.error("Gün içi modda zaman dilimi 5m, 15m, 30m veya 1h olmalı (verilen: %s). "
                      "Günlük tarama için: --mod gunluk", args.zaman)
            return
        calistir = gunici.tarama_yap
        if args.her:
            args.acik = True  # döngüde kapalı piyasalar atlanır
    else:
        if args.zaman:
            A.ZAMAN_DILIMI = {p: ("1w" if p == "kripto" and args.zaman == "1wk" else args.zaman)
                              for p in ("bist", "abd", "kripto")}
        calistir = tarama_yap

    def komutlar():
        if args.demo or args.telegram_yok:
            return
        try:
            import telegram_komut
            telegram_komut.komutlari_isle(A)
        except Exception as e:
            log.warning("Telegram komutları işlenemedi: %s", e)

    if not args.her:
        calistir(args, A)
        komutlar()
        return
    log.info("Döngü modu (%s): her %.0f dakikada bir tarama (durdurmak için Ctrl+C)",
             "gün içi" if mod == "gunici" else "günlük", args.her)
    while True:
        try:
            calistir(args, A)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            log.error("Tarama hatası: %s", e, exc_info=args.ayrintili)
        komutlar()
        if mod == "gunici":
            import gunici
            bekle = gunici.sonraki_calisma(args.her)  # mum kapanışlarına hizalı
        else:
            bekle = args.her * 60
        log.info("Sonraki tarama %s", datetime.fromtimestamp(time.time() + bekle).strftime("%H:%M:%S"))
        time.sleep(bekle)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDurduruldu.")
