"""PDF raporu (reportlab + matplotlib grafikleri)."""
from __future__ import annotations

import os
import shutil
import tempfile
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

import bicim
import grafik

LACIVERT = colors.HexColor("#1F3864")
KARAR_RENK = {"GÜÇLÜ AL": ("#00B050", colors.white), "AL": ("#C6EFCE", colors.HexColor("#006100")),
              "NÖTR": ("#F2F2F2", colors.HexColor("#404040")), "SAT": ("#FFC7CE", colors.HexColor("#9C0006")),
              "GÜÇLÜ SAT": ("#C00000", colors.white)}


def _font_kaydet() -> tuple[str, str]:
    """Türkçe karakterler için DejaVu Sans (matplotlib ile birlikte gelir)."""
    try:
        import matplotlib
        from reportlab.lib.fonts import addMapping
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        klasor = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
        pdfmetrics.registerFont(TTFont("DejaVu", os.path.join(klasor, "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", os.path.join(klasor, "DejaVuSans-Bold.ttf")))
        addMapping("DejaVu", 0, 0, "DejaVu")
        addMapping("DejaVu", 1, 0, "DejaVu-Bold")
        return "DejaVu", "DejaVu-Bold"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


def _stiller(f, fb):
    return {
        "baslik": ParagraphStyle("baslik", fontName=fb, fontSize=17, leading=21, textColor=LACIVERT),
        "alt": ParagraphStyle("alt", fontName=fb, fontSize=11.5, leading=15, textColor=LACIVERT,
                              spaceBefore=8, spaceAfter=4),
        "normal": ParagraphStyle("normal", fontName=f, fontSize=8.5, leading=11),
        "kucuk": ParagraphStyle("kucuk", fontName=f, fontSize=7, leading=8.6),
        "hucre": ParagraphStyle("hucre", fontName=f, fontSize=7.2, leading=8.8),
        "hucre_b": ParagraphStyle("hucre_b", fontName=fb, fontSize=7.4, leading=9),
    }


def _tablo_stili(f, fb, baslik_satiri=True, kucuk=7.4):
    stil = [
        ("FONTNAME", (0, 0), (-1, -1), f),
        ("FONTSIZE", (0, 0), (-1, -1), kucuk),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9D9D9")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if baslik_satiri:
        stil += [("BACKGROUND", (0, 0), (-1, 0), LACIVERT), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                 ("FONTNAME", (0, 0), (-1, 0), fb)]
    return stil


def _karar_boya(stil, satir_no, kolon_no, karar):
    if karar in KARAR_RENK:
        arka, yazi = KARAR_RENK[karar]
        stil += [("BACKGROUND", (kolon_no, satir_no), (kolon_no, satir_no), colors.HexColor(arka)),
                 ("TEXTCOLOR", (kolon_no, satir_no), (kolon_no, satir_no), yazi)]


def _puan_rengi(p):
    if not bicim.gecerli(p):
        return colors.HexColor("#808080")
    if p >= 70:
        return colors.HexColor("#00843D")
    if p >= 55:
        return colors.HexColor("#5B9F3B")
    if p >= 45:
        return colors.HexColor("#B8860B")
    return colors.HexColor("#C00000")


def _liste_tablosu(df: pd.DataFrame, S, f, fb, sinyal_genislik=6.7, gunici_mod=False) -> Table:
    basliklar = ["#", "Sembol", "Piyasa", "Fiyat", "Genel", "Teknik", "Temel", "Karar", "Durum", "Trend",
                 "RSI", "Stop", "Hedef 1", "R/R", "Sinyaller"]
    if gunici_mod:
        basliklar[5:7] = ["VWAP", "Yön"]
    veri = [basliklar]
    stil = _tablo_stili(f, fb)
    for i, (_, r) in enumerate(df.iterrows(), 1):
        veri.append([
            str(i), Paragraph(f"<b>{escape(r['Sembol'])}</b>", S["hucre"]), r["Piyasa"], bicim.fiyat(r["Fiyat"]),
            bicim.sayi(r["Genel Puan"], 0),
            *([bicim.yuzde(r["VWAP Uzaklık %"]), r["Yön"]] if gunici_mod else
              [bicim.sayi(r["Teknik Puan"], 0), bicim.sayi(r["Temel Puan"], 0)]),
            r["Karar"], Paragraph(escape(r["Sinyal Durumu"]), S["hucre"]), r["Trend"],
            bicim.sayi(r["RSI"], 0),
            f"{bicim.fiyat(r['Stop'])}\n({bicim.yuzde(r['Stop %'])})" if bicim.gecerli(r["Stop"]) else "-",
            f"{bicim.fiyat(r['Hedef 1'])}\n({bicim.yuzde(r['Hedef 1 %'])})" if bicim.gecerli(r["Hedef 1"]) else "-",
            bicim.sayi(r["Direnç R/R"], 1),
            Paragraph(escape(r["Sinyaller"] or "-"), S["kucuk"]),
        ])
        _karar_boya(stil, i, 7, r["Karar"])
        stil.append(("TEXTCOLOR", (4, i), (4, i), _puan_rengi(r["Genel Puan"])))
        stil.append(("FONTNAME", (4, i), (4, i), fb))
    gen = [0.6, 1.7, 1.2, 1.9, 1.05, 1.15, 1.1, 1.6, 2.5, 2.0, 0.8, 2.0, 2.0, 0.8]
    gen = [g * cm for g in gen] + [sinyal_genislik * cm]
    t = Table(veri, colWidths=gen, repeatRows=1)
    stil += [("ALIGN", (3, 1), (7, -1), "RIGHT"), ("ALIGN", (10, 1), (13, -1), "RIGHT"),
             ("ALIGN", (7, 1), (7, -1), "CENTER")]
    t.setStyle(TableStyle(stil))
    return t


def _kv_tablo(satirlar: list[tuple[str, str]], f, fb, genislik=(3.7, 4.6)) -> Table:
    veri, stil = [], _tablo_stili(f, fb, baslik_satiri=False, kucuk=7)
    stil += [("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2)]
    for i, (k, v) in enumerate(satirlar):
        if v is None:  # bölüm başlığı
            veri.append([k, ""])
            stil += [("SPAN", (0, i), (1, i)), ("BACKGROUND", (0, i), (-1, i), LACIVERT),
                     ("TEXTCOLOR", (0, i), (-1, i), colors.white), ("FONTNAME", (0, i), (-1, i), fb)]
        else:
            veri.append([k, v])
            stil.append(("FONTNAME", (0, i), (0, i), fb))
    t = Table(veri, colWidths=[g * cm for g in genislik])
    stil.append(("ALIGN", (1, 0), (1, -1), "RIGHT"))
    t.setStyle(TableStyle(stil))
    return t


def _detay_gunici(r: pd.Series, det: dict) -> list[tuple[str, str | None]]:
    bt = det.get("bt") or {}
    return [
        ("PUAN VE KARAR", None),
        ("Puan / Karar", f"{bicim.sayi(r['Genel Puan'], 0)} / {r['Karar']}"),
        ("Yön / Durum", f"{r['Yön']} / {r['Sinyal Durumu']}"), ("Trend (1s trend)", f"{r['Trend']} ({r['Üst Zaman Trend']})"),
        ("GÜN İÇİ", None),
        ("VWAP (uzaklık)", f"{bicim.fiyat(r['VWAP'])} ({bicim.yuzde(r['VWAP Uzaklık %'])})"),
        ("ORB üst / alt", f"{bicim.fiyat(r['ORB Üst'])} / {bicim.fiyat(r['ORB Alt'])}"),
        ("Önceki gün Y / D", f"{bicim.fiyat(r['Önceki Gün Yüksek'])} / {bicim.fiyat(r['Önceki Gün Düşük'])}"),
        ("Pivot / R1 / S1", f"{bicim.fiyat(r['Pivot'])} / {bicim.fiyat(r['R1'])} / {bicim.fiyat(r['S1'])}"),
        ("Gap / Gün değişimi", f"{bicim.yuzde(r['Gap %'])} / {bicim.yuzde(r['Gün Değişim %'])}"),
        ("Gün içi RVOL / RVOL", f"{bicim.sayi(r['Gün İçi RVOL'], 2)} / {bicim.sayi(r['RVOL'], 2)}"),
        ("RSI / ADX / MACD", f"{bicim.sayi(r['RSI'], 0)} / {bicim.sayi(r['ADX'], 0)} / {r['MACD']}"),
        ("ATR (mum)", bicim.yuzde(r["ATR %"], False, 2)),
        ("SEVİYELER", None),
        ("Destek / Direnç", f"{bicim.fiyat(r['Destek 1'])} / {bicim.fiyat(r['Direnç 1'])}"),
        ("Stop", f"{bicim.fiyat(r['Stop'])} ({bicim.yuzde(r['Stop %'])})"),
        ("Hedef 1 / 2", f"{bicim.fiyat(r['Hedef 1'])} / {bicim.fiyat(r['Hedef 2'])}"),
        ("R/R", bicim.sayi(r["Direnç R/R"], 2)),
        ("BACKTEST (gün içi)", None),
        ("İşlem (long / short)", f"{int(bt.get('İşlem Sayısı', 0))} ({bt.get('Long İşlem', 0)} / {bt.get('Short İşlem', 0)})"),
        ("Kazanma / Ort. getiri", f"{bicim.yuzde(bt.get('Kazanma Oranı'), False, 0)} / {bicim.yuzde(bt.get('Ort. Getiri'), ondalik=2)}"),
        ("Toplam / Maks. düşüş", f"{bicim.yuzde(bt.get('Toplam Getiri'), ondalik=1)} / {bicim.yuzde(bt.get('Maks. Düşüş'), ondalik=1)}"),
        ("Kâr faktörü", bicim.sayi(bt.get("Kâr Faktörü"), 2)),
    ]


def _detay_satirlari(r: pd.Series, det: dict) -> list[tuple[str, str | None]]:
    if "VWAP" in r.index:
        return _detay_gunici(r, det)
    bt = det.get("bt") or {}
    s = [
        ("PUAN VE KARAR", None),
        ("Genel / Teknik / Temel", f"{bicim.sayi(r['Genel Puan'], 0)} / {bicim.sayi(r['Teknik Puan'], 0)} / "
                                   f"{bicim.sayi(r['Temel Puan'], 0)}"),
        ("Karar", r["Karar"]), ("Sinyal durumu", r["Sinyal Durumu"]), ("Trend", r["Trend"]),
        ("TEKNİK", None),
        ("RSI / ADX", f"{bicim.sayi(r['RSI'], 0)} / {bicim.sayi(r['ADX'], 0)}"),
        ("MACD", r["MACD"]), ("RVOL", bicim.sayi(r["RVOL"], 2)), ("ATR (oynaklık)", bicim.yuzde(r["ATR %"], False)),
        ("1A / 3A / 1Y", f"{bicim.yuzde(r['1A %'], ondalik=0)} / {bicim.yuzde(r['3A %'], ondalik=0)} / "
                         f"{bicim.yuzde(r['1Y %'], ondalik=0)}"),
        ("Endekse göre (3A)", bicim.yuzde(r["Endekse Göre 3A"])),
        ("SEVİYELER", None),
        ("Destek 1 / 2", f"{bicim.fiyat(r['Destek 1'])} / {bicim.fiyat(r['Destek 2'])}"),
        ("Direnç 1 / 2", f"{bicim.fiyat(r['Direnç 1'])} / {bicim.fiyat(r['Direnç 2'])}"),
        ("Stop", f"{bicim.fiyat(r['Stop'])} ({bicim.yuzde(r['Stop %'])})"),
        ("Hedef 1 / 2", f"{bicim.fiyat(r['Hedef 1'])} / {bicim.fiyat(r['Hedef 2'])}"),
        ("Dirence R/R", bicim.sayi(r["Direnç R/R"], 2)),
        ("BACKTEST", None),
        ("İşlem / Kazanma", f"{int(bt.get('İşlem Sayısı', 0))} / {bicim.yuzde(bt.get('Kazanma Oranı'), False, 0)}"),
        ("Strateji / Al-Tut", f"{bicim.yuzde(bt.get('Toplam Getiri'), ondalik=0)} / "
                              f"{bicim.yuzde(bt.get('Al-Tut Getirisi'), ondalik=0)}"),
        ("Maks. düşüş / PF", f"{bicim.yuzde(bt.get('Maks. Düşüş'), ondalik=0)} / {bicim.sayi(bt.get('Kâr Faktörü'), 2)}"),
    ]
    v = det.get("temel") or {}
    if v and r["Piyasa"] != "Kripto":
        s += [
            ("TEMEL", None),
            ("F/K / PD/DD", f"{bicim.sayi(v.get('F/K'), 1)} / {bicim.sayi(v.get('PD/DD'), 2)}"),
            ("ROE / Net marj", f"{bicim.yuzde(v.get('ROE'), False, 0)} / {bicim.yuzde(v.get('Net Kâr Marjı'), False, 0)}"),
            ("Borç/Özkaynak", bicim.sayi(v.get("Borç/Özkaynak"), 2)),
            ("Faaliyet nakit akışı", bicim.buyuk(v.get("Faaliyet Nakit Akışı"))),
            ("Yatırım / Finansman NA", f"{bicim.buyuk(v.get('Yatırım Nakit Akışı'))} / "
                                       f"{bicim.buyuk(v.get('Finansman Nakit Akışı'))}"),
            ("Serbest nakit akışı", bicim.buyuk(v.get("Serbest Nakit Akışı"))),
            ("Kurumsal / İçeriden pay", f"{bicim.yuzde(v.get('Kurumsal Pay'), False, 0)} / "
                                        f"{bicim.yuzde(v.get('İçeriden Pay'), False, 0)}"),
        ]
    elif v:
        s += [
            ("KRİPTO PİYASA VERİSİ", None),
            ("Sıra / Piyasa değeri", f"#{bicim.sayi(v.get('Sıra'), 0)} / {bicim.buyuk(v.get('Piyasa Değeri'))}"),
            ("FDV / PD", bicim.sayi(v.get("FDV/PD"), 2)),
            ("Dolaşım oranı", bicim.yuzde(v.get("Dolaşım Oranı"), False, 0)),
            ("24s hacim / PD", bicim.yuzde(v.get("Hacim/PD"), False, 1)),
            ("ATH'den uzaklık", bicim.yuzde(v.get("ATH'den Uzaklık"), ondalik=0)),
        ]
    return s


def olustur(tablo: pd.DataFrame, detaylar: dict, meta: dict, yol: str, A) -> str:
    f, fb = _font_kaydet()
    S = _stiller(f, fb)
    gecici = tempfile.mkdtemp(prefix="tarama_grafik_")
    zaman_txt = f"{meta['zaman']:%d.%m.%Y %H:%M}"

    def sayfa_sus(canv, doc):
        canv.saveState()
        canv.setFont(f, 7)
        canv.setFillColor(colors.HexColor("#808080"))
        alt = f"Tarama Botu  •  {zaman_txt}  •  Yatırım tavsiyesi değildir"
        if meta["demo"]:
            alt += "  •  DEMO: SENTETİK VERİ"
        canv.drawString(1.2 * cm, 0.7 * cm, alt)
        canv.drawRightString(landscape(A4)[0] - 1.2 * cm, 0.7 * cm, f"Sayfa {doc.page}")
        canv.restoreState()

    doc = SimpleDocTemplate(yol, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                            topMargin=1.0 * cm, bottomMargin=1.2 * cm, title="Tarama Raporu",
                            author="Tarama Botu")
    h = []
    gunici_mod = meta.get("mod") == "gunici"
    baslik = ("Gün İçi (Day Trade) Tarama Raporu" if gunici_mod else "Hisse &amp; Kripto Tarama Raporu") + \
        (" — DEMO (sentetik veri)" if meta["demo"] else "")
    h.append(Paragraph(baslik, S["baslik"]))
    h.append(Paragraph(f"{zaman_txt}  |  Zaman dilimi: " +
                       ", ".join(f"{k} {v}" for k, v in meta["zaman_dilimi"].items()) +
                       f"  |  Taranan: " + ", ".join(f"{k} {v}" for k, v in meta["taranan"].items()),
                       S["normal"]))
    h.append(Spacer(1, 6))

    # Piyasa özeti
    ozet = [["Piyasa", "Analiz", "GÜÇLÜ AL", "AL", "NÖTR", "SAT", "GÜÇLÜ SAT", "Yeni AL", "Yeni SAT",
             "Ort. Puan", "Yükseliş Trendinde"]]
    for piyasa, g in tablo.groupby("Piyasa", sort=False):
        k = g["Karar"].value_counts()
        ozet.append([piyasa, len(g), k.get("GÜÇLÜ AL", 0), k.get("AL", 0), k.get("NÖTR", 0), k.get("SAT", 0),
                     k.get("GÜÇLÜ SAT", 0), int((g["Sinyal Durumu"] == "YENİ AL").sum()),
                     int((g["Sinyal Durumu"] == "YENİ SAT").sum()), bicim.sayi(g["Genel Puan"].mean(), 1),
                     bicim.yuzde(g["Trend"].isin(["Yükseliş", "Güçlü Yükseliş"]).mean(), False, 0)])
    t = Table(ozet, colWidths=[2.2 * cm] + [1.9 * cm] * 8 + [2.0 * cm, 3.0 * cm])
    t.setStyle(TableStyle(_tablo_stili(f, fb, kucuk=8) + [("ALIGN", (1, 0), (-1, -1), "CENTER")]))
    h.append(t)

    yeterli = tablo[tablo["Likidite"] == "Yeterli"]
    h.append(Paragraph(f"En Yüksek Puanlı {A.OZET_ILK_N}", S["alt"]))
    h.append(_liste_tablosu(yeterli.head(A.OZET_ILK_N), S, f, fb, gunici_mod=gunici_mod))

    import rapor_excel as rx
    if gunici_mod:
        bolumler = [("Yeni AL (Long) Sinyalleri", rx.AL_DURUMLARI), ("Yeni SHORT Sinyalleri", rx.SHORT_DURUMLARI),
                    ("Son Çıkışlar", rx.CIKIS_DURUMLARI)]
    else:
        bolumler = [("Yeni AL Sinyalleri", rx.AL_DURUMLARI), ("Yeni SAT / Çıkış Sinyalleri", rx.SAT_DURUMLARI)]
    for baslik_, onekler in bolumler:
        alt_tablo = tablo[rx.durum_maskesi(tablo, onekler)]
        h.append(Paragraph(baslik_, S["alt"]))
        h.append(_liste_tablosu(alt_tablo, S, f, fb, gunici_mod=gunici_mod) if len(alt_tablo)
                 else Paragraph("Yok", S["normal"]))

    # Detay sayfaları
    for _, r in yeterli.head(A.PDF_GRAFIK_SAYISI).iterrows():
        det = detaylar.get((r["Piyasa"], r["Sembol"]))
        if not det:
            continue
        h.append(PageBreak())
        ad = f" — {escape(r['Ad'])}" if r["Ad"] else ""
        h.append(Paragraph(f"{escape(r['Sembol'])}{ad} <font size=9 color='#808080'>({r['Piyasa']}, "
                           f"{r['Tarih']:%d.%m.%Y})</font>", S["alt"]))
        resim = os.path.join(gecici, f"{r['Piyasa']}_{r['Sembol']}.png".replace("/", "_"))
        try:
            grafik.ciz(r.to_dict(), det, A, resim)
            gw, gh = ImageReader(resim).getSize()
            genislik = 18.3 * cm
            yukseklik = min(genislik * gh / gw, 13.6 * cm)
            img = Image(resim, width=yukseklik * gw / gh, height=yukseklik)
        except Exception as e:
            img = Paragraph(f"Grafik çizilemedi: {escape(str(e))}", S["normal"])
        sol = [img, Spacer(1, 4),
               Paragraph(f"<b>Sinyaller:</b> {escape(r['Sinyaller'] or '-')}", S["normal"])]
        if r["Temel Yorum"]:
            sol += [Spacer(1, 3), Paragraph(f"<b>Temel:</b> {escape(r['Temel Yorum'])}", S["normal"])]
        kv = _kv_tablo(_detay_satirlari(r, det), f, fb)
        ikili = Table([[sol, kv]], colWidths=[18.7 * cm, 8.5 * cm])
        ikili.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0),
                                   ("RIGHTPADDING", (0, 0), (0, 0), 6)]))
        h.append(ikili)

    # Yöntem
    h.append(PageBreak())
    h.append(Paragraph("Yöntem ve Uyarılar", S["alt"]))
    metin = _gunici_yontem(A) if gunici_mod else [
        f"<b>Genel Puan</b> = Teknik Puan × {A.TEKNIK_AGIRLIK:.0%} + Temel Puan × {1 - A.TEKNIK_AGIRLIK:.0%} "
        f"(temel veri yoksa yalnız teknik). <b>Karar</b>: ≥{A.GUCLU_AL} GÜÇLÜ AL, ≥{A.AL} AL, ≤{A.SAT} SAT, "
        f"≤{A.GUCLU_SAT} GÜÇLÜ SAT, arası NÖTR.",
        "<b>Teknik Puan (0-100)</b>: Trend 35 (EMA21/50/200 dizilimi, ADX/DI), Momentum 30 (MACD, RSI), "
        "Hacim 15 (göreli hacim, OBV), Sinyal 20 (yeni MACD kesişimi, RSI dönüşü, Bollinger konumu, hacimli "
        "kırılım); aşırı alım, aşırı uzama, MACD SAT kesişimi ve hacimli destek kırılımı puan düşürür.",
        "<b>Temel Puan</b>: hisselerde ROE, kâr marjı, büyüme, borçluluk, cari oran, faaliyet ve serbest nakit "
        "akışı, F/K, PD/DD, temettü ve ortaklık yapısı; kriptoda piyasa değeri sırası, likidite, dolaşımdaki "
        "arz oranı ve FDV. Yalnızca mevcut kalemler puanlanır.",
        f"<b>Stop</b>: fiyat − {A.ATR_STOP_CARPANI}×ATR veya yakındaki desteğin hemen altı (hangisi daha "
        f"sıkıysa). <b>Hedefler</b>: risk mesafesinin {A.HEDEF_R[0]} ve {A.HEDEF_R[1]} katı.",
        f"<b>Backtest</b>: puan {A.BACKTEST_GIRIS_PUANI} eşiğini yukarı kesince ertesi açılışta alım, ATR stop, "
        f"{A.BACKTEST_HEDEF_R}R hedef, puan {A.BACKTEST_CIKIS_PUANI} altına inince veya {A.BACKTEST_MAKS_MUM} "
        f"mum dolunca çıkış; tek yön %{A.KOMISYON * 100:.2f} komisyon ve %{A.KAYMA * 100:.2f} kayma. Grafikteki "
        "▲/▼ işaretleri bu kurallara göre oluşan AL/SAT noktalarıdır.",
        "<b>Veri</b>: hisseler Yahoo Finance (BIST verisi gecikmeli olabilir, temel veri kapsamı sınırlıdır), "
        "kripto Binance ve CoinGecko.",
        "<b>Uyarı</b>: Bu rapor otomatik üretilmiştir ve yatırım tavsiyesi değildir. Geçmiş performans "
        "gelecekteki sonuçların garantisi değildir. Kararlarınızı kendi araştırmanızla ve risk toleransınıza "
        "göre verin.",
    ]
    for m in metin:
        h.append(Paragraph(m, S["normal"]))
        h.append(Spacer(1, 4))

    try:
        doc.build(h, onFirstPage=sayfa_sus, onLaterPages=sayfa_sus)
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
    return yol


def _gunici_yontem(A) -> list[str]:
    G, C = A.GUNICI_GIRIS_PUANI, A.GUNICI_CIKIS_PUANI
    return [
        "<b>Gün İçi Puan (0-100)</b>: Trend 35 (VWAP, EMA9/21/50, 1 saatlik trend, ADX), Momentum 25 (MACD, RSI), "
        "Hacim 20 (gün içi kümülatif RVOL, mum RVOL, OBV), Kurulum 20 (ORB / 20 mum kırılımı, VWAP'ı geri alma, "
        "önceki gün zirvesini aşma); aşırı alım, VWAP'tan aşırı uzaklaşma, MACD SAT, hacimli VWAP kaybı ve aşağı "
        "kırılımlar puan düşürür. Yüksek puan yükseliş, düşük puan düşüş yönünde uyumdur.",
        f"<b>Sinyal</b>: Long, puan {G}'i yukarı kestiğinde ve fiyat VWAP üstündeyken; Short, puan {100 - G}'i aşağı "
        f"kestiğinde ve fiyat VWAP altındayken (short piyasa bazında açılıp kapatılır). Giriş sonraki mumun açılışında.",
        f"<b>Stop / Hedef</b>: Giriş ∓ {A.GUNICI_ATR_STOP} ATR veya yakındaki VWAP / ORB / önceki gün / pivot "
        f"seviyesinin hemen ötesi (daha sıkı olan). Hedef 1 = risk × {A.GUNICI_HEDEF_R[0]}, Hedef 2 = risk × "
        f"{A.GUNICI_HEDEF_R[1]}.",
        f"<b>Çıkış</b>: stop, Hedef 1, puanın dönmesi (long'da <{C}, short'ta >{100 - C}), en fazla "
        f"{A.GUNICI_MAKS_MUM} mum; hisselerde seans sonunda kapanış (geceye taşınmaz), kapanışa {A.SON_GIRIS_DK} dk "
        "kala yeni giriş yok. Grafikteki ▲/▼ işaretleri bu kurallara göre oluşan giriş ve çıkışlardır.",
        f"<b>Veri</b>: hisseler Yahoo Finance (BIST ~{A.VERI_GECIKMESI_DK.get('bist', 0)} dk gecikmeli), kripto "
        "Binance. Gecikmeli veriyle verilen sinyaller gerçek zamanlı fiyattan farklı olabilir.",
        "<b>Uyarı</b>: Gün içi işlem yüksek risklidir. Bu rapor otomatik üretilmiştir ve yatırım tavsiyesi "
        "değildir; geçmiş performans gelecekteki sonuçların garantisi değildir.",
    ]
