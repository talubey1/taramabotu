"""Telegram bildirimi: özet mesajı + (isteğe bağlı) Excel/PDF dosyaları."""
from __future__ import annotations

import logging
import os
from html import escape

import pandas as pd
import requests

import bicim

log = logging.getLogger("tarama")
API = "https://api.telegram.org/bot{token}/{metot}"


def mesaj_olustur(tablo: pd.DataFrame, meta: dict, A) -> str:
    satirlar = [f"<b>Tarama Raporu</b>  {meta['zaman']:%d.%m.%Y %H:%M}"]
    if meta.get("demo"):
        satirlar.append("<i>DEMO - sentetik veri</i>")
    satirlar.append("Taranan: " + ", ".join(f"{k} {v}" for k, v in meta["taranan"].items()))
    satirlar.append("")
    satirlar.append(f"<b>En iyi {A.TELEGRAM_ILK_N}</b>")
    iyi = tablo[(tablo["Likidite"] == "Yeterli") & tablo["Karar"].isin(["GÜÇLÜ AL", "AL"])].head(A.TELEGRAM_ILK_N)
    if not len(iyi):
        satirlar.append("AL kararı veren sembol yok.")
    for i, (_, r) in enumerate(iyi.iterrows(), 1):
        satirlar.append(
            f"{i}. <b>{escape(r['Sembol'])}</b> ({r['Piyasa']}) {bicim.sayi(r['Genel Puan'], 0)} puan, "
            f"{r['Karar']} | {bicim.fiyat(r['Fiyat'])} | Stop {bicim.fiyat(r['Stop'])} | "
            f"H1 {bicim.fiyat(r['Hedef 1'])} | {escape(r['Sinyal Durumu'])}")
    yeni_al = tablo[tablo["Sinyal Durumu"] == "YENİ AL"]["Sembol"].tolist()
    yeni_sat = tablo[tablo["Sinyal Durumu"] == "YENİ SAT"]["Sembol"].tolist()
    satirlar.append("")
    satirlar.append("<b>Yeni AL:</b> " + (escape(", ".join(yeni_al)) or "-"))
    satirlar.append("<b>Yeni SAT:</b> " + (escape(", ".join(yeni_sat)) or "-"))
    satirlar.append("<i>Yatırım tavsiyesi değildir.</i>")
    metin = "\n".join(satirlar)
    return metin[:4000]


def gonder(tablo: pd.DataFrame, meta: dict, dosyalar: list[str], A) -> bool:
    token, chat = A.TELEGRAM_TOKEN, A.TELEGRAM_CHAT_ID
    try:
        r = requests.post(API.format(token=token, metot="sendMessage"), timeout=20,
                          data={"chat_id": chat, "text": mesaj_olustur(tablo, meta, A), "parse_mode": "HTML",
                                "disable_web_page_preview": True})
        if r.status_code != 200:
            log.warning("Telegram mesajı gönderilemedi: %s", r.text[:200])
            return False
        for yol in dosyalar:
            with open(yol, "rb") as fh:
                r = requests.post(API.format(token=token, metot="sendDocument"), timeout=60,
                                  data={"chat_id": chat}, files={"document": (os.path.basename(yol), fh)})
            if r.status_code != 200:
                log.warning("Telegram dosya gönderimi başarısız (%s): %s", yol, r.text[:200])
        log.info("Telegram'a gönderildi.")
        return True
    except requests.RequestException as e:
        log.warning("Telegram'a ulaşılamadı: %s", e)
        return False


def metin_gonder(parcalar: list[str], A) -> bool:
    """Mesaj parçalarını Telegram'ın 4096 karakter sınırına göre bölerek gönderir."""
    paketler, mevcut = [], ""
    for p in parcalar:
        if len(mevcut) + len(p) + 2 > 3900 and mevcut:
            paketler.append(mevcut)
            mevcut = ""
        mevcut = f"{mevcut}\n\n{p}" if mevcut else p
    if mevcut:
        paketler.append(mevcut)
    tamam = True
    for metin in paketler:
        try:
            r = requests.post(API.format(token=A.TELEGRAM_TOKEN, metot="sendMessage"), timeout=20,
                              data={"chat_id": A.TELEGRAM_CHAT_ID, "text": metin[:4000], "parse_mode": "HTML",
                                    "disable_web_page_preview": True})
            if r.status_code != 200:
                log.warning("Telegram mesajı gönderilemedi: %s", r.text[:200])
                tamam = False
        except requests.RequestException as e:
            log.warning("Telegram'a ulaşılamadı: %s", e)
            return False
    if tamam:
        log.info("Telegram'a %d bildirim gönderildi.", len(parcalar) - 2)
    return tamam
