"""
Telegram komutları: bota yazılan mesajları okuyup cevaplar.
Bot sürekli açık olmadığı için komutlar her taramada (bulutta 15 dakikada bir) işlenir.

Komutlar:
  /start, /yardim     -> komut listesi
  /durum              -> son taramanın özeti ve açık pozisyonlar
  /tara SEMBOL        -> tek sembol için anında gün içi analiz (ör. /tara THYAO, /tara BTC, /tara AAPL)

Güvenlik: sadece TELEGRAM_CHAT_ID'den gelen mesajlar cevaplanır.
"""
from __future__ import annotations

import json
import logging
import os
from html import escape

import requests

import bicim

log = logging.getLogger("tarama")
API = "https://api.telegram.org/bot{token}/{metot}"

YARDIM = ("<b>Hissetarama komutları</b>\n"
          "/start — BIST, ABD ve kriptoyu tara, sonucu gönder\n"
          "/durum — son taramanın özeti ve açık pozisyonlar\n"
          "/tara SEMBOL — tek sembol analizi (ör. /tara THYAO, /tara BTC, /tara AAPL)\n"
          "/yardim — bu liste")


def _yol(A, ad):
    return os.path.join(A.GUNICI_DURUM_KLASORU, ad)


def son_tarama_kaydet(tablo, meta, A):
    """Gün içi taramanın özetini /durum komutu için saklar."""
    try:
        acik_on = ("AL (", "LONG'DA", "SHORT (", "SHORT'TA", "YENİ AL", "YENİ SHORT")
        satir = lambda r: {"s": r["Sembol"], "p": r["Piyasa"], "f": float(r["Fiyat"]),
                           "puan": float(r["Genel Puan"]) if r["Genel Puan"] == r["Genel Puan"] else None,
                           "k": r["Karar"], "d": r["Sinyal Durumu"]}
        yeterli = tablo[tablo["Likidite"] == "Yeterli"]
        veri = {"zaman": f"{meta['zaman']:%d.%m.%Y %H:%M}",
                "piyasalar": ", ".join(meta["zaman_dilimi"]),
                "en_iyi": [satir(r) for _, r in yeterli.head(8).iterrows()],
                "acik": [satir(r) for _, r in yeterli.iterrows()
                         if str(r["Sinyal Durumu"]).startswith(acik_on)][:15]}
        os.makedirs(A.GUNICI_DURUM_KLASORU, exist_ok=True)
        with open(_yol(A, "son_tarama.json"), "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False)
    except Exception as e:
        log.debug("son tarama kaydedilemedi: %s", e)


def _durum_metni(A) -> str:
    try:
        with open(_yol(A, "son_tarama.json"), encoding="utf-8") as f:
            v = json.load(f)
    except Exception:
        return "Henüz kayıtlı bir tarama yok. Bir sonraki taramadan sonra tekrar deneyin."
    satirlar = [f"<b>Son tarama:</b> {v['zaman']} ({escape(v['piyasalar'])})", "", "<b>En yüksek puanlılar</b>"]
    for i, r in enumerate(v["en_iyi"], 1):
        satirlar.append(f"{i}. {escape(r['s'])} ({r['p']}) {bicim.sayi(r['puan'], 0)} · {r['k']} · "
                        f"{bicim.fiyat(r['f'])} · {escape(r['d'])}")
    satirlar += ["", "<b>Açık / yeni pozisyonlar</b>"]
    satirlar += [f"• {escape(r['s'])} ({r['p']}) {escape(r['d'])} · {bicim.fiyat(r['f'])}" for r in v["acik"]] or ["Yok"]
    satirlar.append("\n<i>Yatırım tavsiyesi değildir.</i>")
    return "\n".join(satirlar)


def _piyasa_bul(sembol: str, A) -> tuple[str, str]:
    s = sembol.upper().strip()
    if s.endswith(".IS"):
        return "bist", s[:-3]
    if s.endswith(A.KRIPTO_KARSI) and len(s) > len(A.KRIPTO_KARSI):
        return "kripto", s[: -len(A.KRIPTO_KARSI)]
    if s in {x.upper() for x in A.BIST_HISSELERI + A.BIST_EKSTRA}:
        return "bist", s
    if s in {x.upper() for x in A.KRIPTO_COINLER}:
        return "kripto", s
    if s in {x.upper() for x in A.ABD_HISSELERI}:
        return "abd", s
    return "", s


def _tara_metni(arg: str, A) -> str:
    import gunici
    import veri
    arg = (arg or "").split()[0] if (arg or "").split() else ""
    if not arg:
        return "Kullanım: /tara SEMBOL  (ör. /tara THYAO, /tara BTC, /tara AAPL)"
    piyasa, s = _piyasa_bul(arg, A)
    denenecek = [piyasa] if piyasa else ["bist", "abd", "kripto"]
    for p in denenecek:
        aralik = A.GUNICI_ZAMAN.get(p, "15m")
        dk = gunici.aralik_dk(aralik)
        try:
            d, kaynak = veri.piyasa_indir(p, [s], A, aralik=aralik, gun=A.GUNICI_GECMIS_GUN)
        except Exception as e:
            log.debug("tara %s %s: %s", p, s, e)
            continue
        df = gunici.kapanmamis_at(d.get(s), p, dk, A)
        if df is None or len(df) < 80:
            continue
        sonuc = gunici.analiz_et(p, s, df, kaynak.get(s, ""), A, dk)
        if not sonuc:
            continue
        r, _ = sonuc
        return (f"<b>{escape(s)}</b> ({r['Piyasa']} · {aralik}) — {r['Tarih']:%d.%m %H:%M} mumu\n"
                f"Fiyat {bicim.fiyat(r['Fiyat'])} · Gün {bicim.yuzde(r['Gün Değişim %'])}\n"
                f"Puan <b>{bicim.sayi(r['Genel Puan'], 0)}</b> · {r['Karar']} · Yön {r['Yön']} · {escape(r['Sinyal Durumu'])}\n"
                f"Trend {r['Trend']} · VWAP {bicim.yuzde(r['VWAP Uzaklık %'])} · RSI {bicim.sayi(r['RSI'], 0)} · "
                f"Gün içi RVOL {bicim.sayi(r['Gün İçi RVOL'], 1)}\n"
                f"Stop {bicim.fiyat(r['Stop'])} ({bicim.yuzde(r['Stop %'])}) · H1 {bicim.fiyat(r['Hedef 1'])} · "
                f"H2 {bicim.fiyat(r['Hedef 2'])}\n"
                f"<i>{escape((r['Sinyaller'] or '-')[:400])}</i>\n<i>Yatırım tavsiyesi değildir.</i>")
    return f"{escape(s)} için veri bulunamadı. BIST hissesi için THYAO, ABD için AAPL, kripto için BTC gibi yazın."


def _gonder(A, metin):
    try:
        requests.post(API.format(token=A.TELEGRAM_TOKEN, metot="sendMessage"), timeout=20,
                      data={"chat_id": A.TELEGRAM_CHAT_ID, "text": metin[:4000], "parse_mode": "HTML",
                            "disable_web_page_preview": True})
    except requests.RequestException as e:
        log.warning("Telegram cevabı gönderilemedi: %s", e)


def komutlari_isle(A) -> int:
    """Bekleyen komutları okur ve cevaplar. Dönüş: işlenen komut sayısı."""
    if not (A.TELEGRAM_TOKEN and A.TELEGRAM_CHAT_ID):
        return 0
    ofset_yolu = _yol(A, "telegram_ofset.json")
    try:
        with open(ofset_yolu, encoding="utf-8") as f:
            ofset = int(json.load(f).get("ofset", 0))
    except Exception:
        ofset = 0
    try:
        r = requests.get(API.format(token=A.TELEGRAM_TOKEN, metot="getUpdates"), timeout=20,
                         params={"offset": ofset, "timeout": 0, "allowed_updates": json.dumps(["message"])})
        guncellemeler = r.json().get("result", []) if r.status_code == 200 else []
    except Exception as e:
        log.warning("Telegram komutları okunamadı: %s", e)
        return 0

    islenen = 0
    yapilan: set[str] = set()
    for g in guncellemeler:
        ofset = max(ofset, int(g["update_id"]) + 1)
        mesaj = g.get("message") or {}
        if str((mesaj.get("chat") or {}).get("id")) != str(A.TELEGRAM_CHAT_ID):
            continue  # başkalarından gelen mesajlara cevap verilmez
        metin = (mesaj.get("text") or "").strip()
        if not metin:
            continue
        parca = metin.split(maxsplit=1)
        komut = parca[0].split("@")[0].lower().lstrip("/")
        arg = parca[1] if len(parca) > 1 else ""
        anahtar = f"{komut} {arg.upper()}"
        if anahtar in yapilan:  # aynı komut art arda yazıldıysa bir kez cevapla
            continue
        yapilan.add(anahtar)
        if komut in ("start", "yardim", "yardım", "help"):
            cevap = YARDIM
        elif komut in ("durum", "drum", "status"):
            cevap = _durum_metni(A)
        elif komut == "tara":
            cevap = _tara_metni(arg, A)
        else:
            cevap = "Anlamadım. " + YARDIM
        _gonder(A, cevap)
        islenen += 1

    try:
        os.makedirs(A.GUNICI_DURUM_KLASORU, exist_ok=True)
        with open(ofset_yolu, "w", encoding="utf-8") as f:
            json.dump({"ofset": ofset}, f)
    except Exception as e:
        log.warning("Telegram ofseti kaydedilemedi: %s", e)
    if islenen:
        log.info("Telegram: %d komut cevaplandı", islenen)
    return islenen


def komut_calistir(metin: str, args, A) -> None:
    """Cloudflare köprüsünden gelen tek bir komutu çalıştırır ve cevabı Telegram'a gönderir."""
    parca = (metin or "").strip().split(maxsplit=1)
    komut = parca[0].split("@")[0].lower().lstrip("/") if parca else ""
    arg = parca[1] if len(parca) > 1 else ""
    log.info("Telegram komutu: %s %s", komut, arg)
    if komut in ("start", "tarama"):
        import gunici
        args.mod, args.acik = "gunici", False
        args.cikti = args.cikti or ["pdf"]
        sonuc = gunici.tarama_yap(args, A)
        _gonder(A, _durum_metni(A))
        for yol in (sonuc or {}).get("dosyalar", []):
            try:
                with open(yol, "rb") as fh:
                    requests.post(API.format(token=A.TELEGRAM_TOKEN, metot="sendDocument"), timeout=60,
                                  data={"chat_id": A.TELEGRAM_CHAT_ID},
                                  files={"document": (os.path.basename(yol), fh)})
            except Exception as e:
                log.warning("Rapor gönderilemedi: %s", e)
    elif komut in ("durum", "drum", "status"):
        _gonder(A, _durum_metni(A))
    elif komut == "tara":
        _gonder(A, _tara_metni(arg, A))
    else:
        _gonder(A, YARDIM)
