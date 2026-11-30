"""Excel raporu (openpyxl)."""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

LACIVERT = "1F3864"
BASLIK_FONT = Font(bold=True, color="FFFFFF")
BASLIK_DOLGU = PatternFill("solid", fgColor=LACIVERT)
INCE = Side(style="thin", color="D9D9D9")
KENAR = Border(bottom=INCE)

YUZDE = {
    "Son Mum %", "1H %", "1A %", "3A %", "1Y %", "ATR %", "Endekse Göre 3A", "Stop %", "Hedef 1 %",
    "BT Kazanma %", "BT Ort. Getiri", "BT Toplam Getiri", "Al-Tut Getirisi", "BT Maks. Düşüş",
    "ROE", "ROA", "Net Kâr Marjı", "Faaliyet Marjı", "Gelir Büyümesi", "Kâr Büyümesi", "Temettü Verimi",
    "İçeriden Pay", "Kurumsal Pay", "Halka Açıklık", "Hedefe Potansiyel",
    "Hacim/PD", "Dolaşım Oranı", "ATH'den Uzaklık", "7G %", "30G %",
    "Kazanma Oranı", "Ort. Getiri", "Ort. Kazanç", "Ort. Kayıp", "Toplam Getiri", "Maks. Düşüş",
    "Piyasada Kalma", "Getiri %", "Güncel Getiri %", "Gün Değişim %", "Gap %", "VWAP Uzaklık %",
    "Strateji - AlTut",
}
FIYAT = {"Fiyat", "Destek 1", "Destek 2", "Direnç 1", "Direnç 2", "Stop", "Hedef 1", "Hedef 2",
         "Analist Hedef", "ATH", "Giriş", "Çıkış", "Hedef", "VWAP", "ORB Üst", "ORB Alt",
         "Önceki Gün Yüksek", "Önceki Gün Düşük", "Pivot", "R1", "S1"}
MILYON = {"Ort. İşlem Hacmi", "Piyasa Değeri", "Toplam Nakit", "Toplam Borç", "Net Kâr",
          "Faaliyet Nakit Akışı", "Önceki Yıl FNA", "Yatırım Nakit Akışı", "Finansman Nakit Akışı",
          "Serbest Nakit Akışı", "Yatırım Harcaması", "Son Çeyrek FNA", "FDV", "24s Hacim",
          "Dolaşımdaki Arz", "Toplam Arz", "Maks Arz"}
ONDALIK1 = {"RSI", "ADX", "F/K", "İleri F/K", "Genel Puan", "Teknik Puan", "Temel Puan", "Puan"}
ONDALIK2 = {"RVOL", "Direnç R/R", "BT Kâr Faktörü", "Kâr Faktörü", "PD/DD", "Borç/Özkaynak",
            "Cari Oran", "Beta", "FDV/PD", "Gün İçi RVOL"}
PUAN = {"Genel Puan", "Teknik Puan", "Temel Puan"}
ORTALI = {"Karar", "MACD", "Likidite", "Piyasa", "Açık Pozisyon", "Kaynak", "Yön", "Üst Zaman Trend"}

# Sinyal Durumu biçimlendirme: (koşul formülü, dolgu rengi veya None, yazı rengi)
DURUM_KURALLARI = [
    ('LEFT({h},2)="AL"', None, "006100"), ('LEFT({h},4)="LONG"', None, "006100"),
    ('LEFT({h},3)="SAT"', None, "9C0006"), ('LEFT({h},5)="SHORT"', None, "9C0006"),
    ('LEFT({h},5)="ÇIKIŞ"', None, "C65911"),
    ('{h}="YENİ AL"', "00B050", "FFFFFF"), ('{h}="YENİ SAT"', "C00000", "FFFFFF"),
    ('{h}="YENİ SHORT"', "C00000", "FFFFFF"), ('{h}="YENİ ÇIKIŞ"', "ED7D31", "FFFFFF"),
]
AL_DURUMLARI = ("YENİ AL", "AL (")
SAT_DURUMLARI = ("YENİ SAT", "SAT (")
SHORT_DURUMLARI = ("YENİ SHORT", "SHORT (")
CIKIS_DURUMLARI = ("YENİ ÇIKIŞ", "ÇIKIŞ (")
GENIS = {"Sinyaller": 70, "Temel Yorum": 70, "Ad": 28, "Büyük Kurumsal Ortaklar": 45,
         "Sinyal Durumu": 26, "Endüstri": 26, "Sektör": 18}

KARAR_RENK = {"GÜÇLÜ AL": ("00B050", "FFFFFF"), "AL": ("C6EFCE", "006100"), "NÖTR": ("F2F2F2", "404040"),
              "SAT": ("FFC7CE", "9C0006"), "GÜÇLÜ SAT": ("C00000", "FFFFFF")}


def _hucre_degeri(v):
    if v is None:
        return None
    if isinstance(v, (float, np.floating)):
        return None if not np.isfinite(v) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.to_pydatetime()
    if isinstance(v, (dict, list)):
        return None
    return v


def _fiyat_bicimi(x) -> str:
    if x is None:
        return "#,##0.00"
    a = abs(x)
    if a < 0.01:
        return "0.00000000"
    if a < 1:
        return "0.000000"
    if a < 100:
        return "#,##0.0000"
    return "#,##0.00"


def tablo_yaz(ws, df: pd.DataFrame, satir: int = 1, sutun: int = 1, filtre: bool = True,
              dondur: str | None = None, karar_kolonu: str = "Karar") -> int:
    """DataFrame'i biçimlendirerek yazar. Bir sonraki boş satır numarasını döndürür."""
    kolonlar = list(df.columns)
    for j, k in enumerate(kolonlar):
        h = ws.cell(row=satir, column=sutun + j, value=k)
        h.font, h.fill = BASLIK_FONT, BASLIK_DOLGU
        h.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[satir].height = 30

    for i, kayit in enumerate(df.itertuples(index=False), start=satir + 1):
        for j, (k, v) in enumerate(zip(kolonlar, kayit)):
            deger = _hucre_degeri(v)
            c = ws.cell(row=i, column=sutun + j, value=deger)
            c.border = KENAR
            if k in YUZDE:
                c.number_format = '0.0%;[Red]-0.0%'
            elif k in FIYAT:
                c.number_format = _fiyat_bicimi(deger if isinstance(deger, (int, float)) else None)
            elif k in MILYON:
                c.number_format = '#,##0.0,,"mn";[Red]-#,##0.0,,"mn"'
            elif k in ONDALIK1:
                c.number_format = "0.0"
            elif k in ONDALIK2:
                c.number_format = "0.00"
            elif isinstance(deger, datetime):
                c.number_format = "dd.mm.yyyy hh:mm" if (deger.hour or deger.minute) else "dd.mm.yyyy"
            if k in ORTALI:
                c.alignment = Alignment(horizontal="center")

    son = satir + len(df)
    # sütun genişlikleri
    for j, k in enumerate(kolonlar):
        harf = get_column_letter(sutun + j)
        if k in GENIS:
            gen = GENIS[k]
        else:
            ornek = [len(str(k))] + [len(str(x)) for x in df[k].head(50) if isinstance(x, str)]
            gen = min(22, max(9, max(ornek) + 2)) if k not in YUZDE | FIYAT | MILYON else 12
        ws.column_dimensions[harf].width = max(ws.column_dimensions[harf].width or 0, gen)

    if len(df):
        for k in PUAN & set(kolonlar):
            harf = get_column_letter(sutun + kolonlar.index(k))
            ws.conditional_formatting.add(
                f"{harf}{satir + 1}:{harf}{son}",
                ColorScaleRule(start_type="num", start_value=0, start_color="F8696B",
                               mid_type="num", mid_value=50, mid_color="FFEB84",
                               end_type="num", end_value=100, end_color="63BE7B"))
        if karar_kolonu in kolonlar:
            harf = get_column_letter(sutun + kolonlar.index(karar_kolonu))
            for etiket, (dolgu, yazi) in KARAR_RENK.items():
                ws.conditional_formatting.add(
                    f"{harf}{satir + 1}:{harf}{son}",
                    FormulaRule(formula=[f'${harf}{satir + 1}="{etiket}"'],
                                fill=PatternFill("solid", fgColor=dolgu, bgColor=dolgu),
                                font=Font(color=yazi, bold=True)))
        if "Sinyal Durumu" in kolonlar:
            harf = get_column_letter(sutun + kolonlar.index("Sinyal Durumu"))
            hucre = f"${harf}{satir + 1}"
            for formul, dolgu, yazi in DURUM_KURALLARI:
                ek = {"fill": PatternFill("solid", fgColor=dolgu, bgColor=dolgu)} if dolgu else {}
                ws.conditional_formatting.add(
                    f"{harf}{satir + 1}:{harf}{son}",
                    FormulaRule(formula=[formul.format(h=hucre)], font=Font(color=yazi, bold=True), **ek))

    if filtre and len(df):
        ws.auto_filter.ref = f"{get_column_letter(sutun)}{satir}:{get_column_letter(sutun + len(kolonlar) - 1)}{son}"
    if dondur:
        ws.freeze_panes = dondur
    return son + 1


def _baslik(ws, satir, metin, boyut=12):
    c = ws.cell(row=satir, column=1, value=metin)
    c.font = Font(bold=True, size=boyut, color=LACIVERT)
    return satir + 1


OZET_KOLONLAR = ["Piyasa", "Sembol", "Ad", "Fiyat", "Genel Puan", "Teknik Puan", "Temel Puan", "Karar",
                 "Sinyal Durumu", "Trend", "RSI", "Stop", "Stop %", "Hedef 1", "Hedef 1 %", "Direnç R/R",
                 "BT Kazanma %", "Sinyaller"]
GUNICI_OZET_KOLONLAR = ["Piyasa", "Sembol", "Fiyat", "Tarih", "Genel Puan", "Karar", "Yön", "Sinyal Durumu",
                        "Trend", "VWAP Uzaklık %", "Gün İçi RVOL", "Gün Değişim %", "RSI", "Stop", "Stop %",
                        "Hedef 1", "Hedef 1 %", "Hedef 2", "Direnç R/R", "BT Kazanma %", "Sinyaller"]


def durum_maskesi(tablo: pd.DataFrame, onekler: tuple) -> pd.Series:
    return tablo["Sinyal Durumu"].astype(str).str.startswith(onekler)


def olustur(tablo: pd.DataFrame, detaylar: dict, meta: dict, yol: str, A) -> str:
    wb = Workbook()
    ws = wb.active
    ws.title = "Özet"

    gunici_mod = meta.get("mod") == "gunici"
    ozet_kolon = GUNICI_OZET_KOLONLAR if gunici_mod else OZET_KOLONLAR
    # ---------------- Özet ----------------
    baslik = "GÜN İÇİ (DAY TRADE) TARAMA RAPORU" if gunici_mod else "HİSSE & KRİPTO TARAMA RAPORU"
    r = _baslik(ws, 1, baslik + ("  —  DEMO (SENTETİK VERİ)" if meta["demo"] else ""), 16)
    ws.cell(row=r, column=1, value=f"Tarih: {meta['zaman']:%d.%m.%Y %H:%M}   |   Zaman dilimi: " +
            ", ".join(f"{k} {v}" for k, v in meta["zaman_dilimi"].items()) +
            f"   |   Süre: {meta['sure']:.0f} sn")
    r += 2

    ozet_satirlari = []
    for piyasa, grup in tablo.groupby("Piyasa", sort=False):
        kararlar = grup["Karar"].value_counts()
        ozet_satirlari.append({
            "Piyasa": piyasa, "Taranan": meta["taranan"].get(piyasa, len(grup)), "Analiz Edilen": len(grup),
            "GÜÇLÜ AL": int(kararlar.get("GÜÇLÜ AL", 0)), "AL": int(kararlar.get("AL", 0)),
            "NÖTR": int(kararlar.get("NÖTR", 0)), "SAT": int(kararlar.get("SAT", 0)),
            "GÜÇLÜ SAT": int(kararlar.get("GÜÇLÜ SAT", 0)),
            "Yeni AL": int((grup["Sinyal Durumu"] == "YENİ AL").sum()),
            ("Yeni SHORT" if gunici_mod else "Yeni SAT"):
                int((grup["Sinyal Durumu"] == ("YENİ SHORT" if gunici_mod else "YENİ SAT")).sum()),
            "Ort. Genel Puan": float(grup["Genel Puan"].mean()),
            ("VWAP Üstü %" if gunici_mod else "EMA200 Üstü %"):
                float((grup["Trend"].isin(["Yükseliş", "Güçlü Yükseliş"])).mean()),
        })
    r = _baslik(ws, r, "Piyasa Özeti")
    ozet_df = pd.DataFrame(ozet_satirlari)
    r = tablo_yaz(ws, ozet_df, satir=r, filtre=False)
    for i in range(len(ozet_df)):
        ws.cell(row=r - len(ozet_df) + i, column=ozet_df.columns.get_loc("Ort. Genel Puan") + 1).number_format = "0.0"
        ws.cell(row=r - len(ozet_df) + i, column=len(ozet_df.columns)).number_format = "0%"
    r += 1

    yeterli = tablo[tablo["Likidite"] == "Yeterli"]
    r = _baslik(ws, r, f"En Yüksek Puanlı {A.OZET_ILK_N} (likiditesi yeterli olanlar)")
    r = tablo_yaz(ws, yeterli.head(A.OZET_ILK_N)[ozet_kolon], satir=r, filtre=False)

    if gunici_mod:
        bolumler = [("Yeni AL (Long) Sinyalleri", AL_DURUMLARI), ("Yeni SHORT Sinyalleri", SHORT_DURUMLARI),
                    ("Son Çıkışlar", CIKIS_DURUMLARI)]
    else:
        bolumler = [("Yeni AL Sinyalleri (son mumlarda)", AL_DURUMLARI),
                    ("Yeni SAT / Çıkış Sinyalleri", SAT_DURUMLARI)]
    for baslik_, onekler in bolumler:
        r += 1
        alt_tablo = tablo[durum_maskesi(tablo, onekler)]
        r = _baslik(ws, r, baslik_)
        if len(alt_tablo):
            r = tablo_yaz(ws, alt_tablo[ozet_kolon], satir=r, filtre=False)
        else:
            ws.cell(row=r, column=1, value="Yok")
            r += 1

    eksik = {k: v for k, v in meta.get("eksikler", {}).items() if v}
    if eksik:
        r += 1
        r = _baslik(ws, r, "Verisi Alınamayan Semboller")
        for k, v in eksik.items():
            ws.cell(row=r, column=1, value=k)
            ws.cell(row=r, column=2, value=", ".join(v))
            r += 1
    ws.freeze_panes = "A4"

    # ---------------- Piyasa sayfaları ----------------
    for piyasa in ("BIST", "ABD", "Kripto"):
        alt = tablo[tablo["Piyasa"] == piyasa]
        if not len(alt):
            continue
        sayfa = wb.create_sheet(piyasa)
        tablo_yaz(sayfa, alt.drop(columns=["Piyasa"]), dondur="C2")

    # ---------------- Temel analiz ----------------
    hisse_satir, kripto_satir = [], []
    for (piyasa, sembol), det in detaylar.items():
        v = det.get("temel")
        if not v:
            continue
        ana = tablo[(tablo["Piyasa"] == piyasa) & (tablo["Sembol"] == sembol)]
        tp = float(ana["Temel Puan"].iloc[0]) if len(ana) else np.nan
        yorum = ana["Temel Yorum"].iloc[0] if len(ana) else ""
        fiyat = float(ana["Fiyat"].iloc[0]) if len(ana) else np.nan
        satir = {"Piyasa": piyasa, "Sembol": sembol, "Temel Puan": tp}
        satir.update({k: val for k, val in v.items() if not k.startswith("_")})
        if piyasa != "Kripto":
            hedef = satir.get("Analist Hedef", np.nan)
            satir["Hedefe Potansiyel"] = hedef / fiyat - 1 if np.isfinite(hedef) and fiyat else np.nan
        satir["Temel Yorum"] = yorum
        (kripto_satir if piyasa == "Kripto" else hisse_satir).append(satir)

    if hisse_satir:
        sayfa = wb.create_sheet("Temel Analiz")
        df = pd.DataFrame(hisse_satir).sort_values("Temel Puan", ascending=False, na_position="last")
        tablo_yaz(sayfa, df, dondur="C2")
    if kripto_satir:
        sayfa = wb.create_sheet("Kripto Temel")
        df = pd.DataFrame(kripto_satir).sort_values("Temel Puan", ascending=False, na_position="last")
        tablo_yaz(sayfa, df, dondur="C2")

    # ---------------- Backtest ----------------
    bt_satir, islem_satir = [], []
    for (piyasa, sembol), det in detaylar.items():
        bt = det.get("bt") or {}
        if not bt.get("İşlem Sayısı"):
            continue
        acik = bt.get("Açık Pozisyon")
        bt_satir.append({
            "Piyasa": piyasa, "Sembol": sembol, "İşlem Sayısı": bt["İşlem Sayısı"],
            **({"Long İşlem": bt["Long İşlem"], "Short İşlem": bt["Short İşlem"]} if "Long İşlem" in bt else {}),
            "Kazanma Oranı": bt["Kazanma Oranı"], "Ort. Getiri": bt["Ort. Getiri"],
            "Ort. Kazanç": bt["Ort. Kazanç"], "Ort. Kayıp": bt["Ort. Kayıp"], "Kâr Faktörü": bt["Kâr Faktörü"],
            "Toplam Getiri": bt["Toplam Getiri"], "Al-Tut Getirisi": bt["Al-Tut Getirisi"],
            "Strateji - AlTut": bt["Toplam Getiri"] - bt["Al-Tut Getirisi"],
            "Maks. Düşüş": bt["Maks. Düşüş"], "Piyasada Kalma": bt["Piyasada Kalma"],
            "Test Başlangıcı": bt["Test Başlangıcı"],
            "Açık Pozisyon": "Var" if acik else "Yok",
            "Güncel Getiri %": acik["Güncel Getiri %"] if acik else np.nan,
        })
        for t in det.get("islemler", []):
            islem_satir.append({"Piyasa": piyasa, "Sembol": sembol, **t})
    if bt_satir:
        sayfa = wb.create_sheet("Backtest")
        df = pd.DataFrame(bt_satir).sort_values("Toplam Getiri", ascending=False)
        tablo_yaz(sayfa, df, dondur="C2")
    if islem_satir:
        sayfa = wb.create_sheet("İşlemler")
        df = pd.DataFrame(islem_satir).sort_values("Giriş Tarihi", ascending=False)
        tablo_yaz(sayfa, df, dondur="C2")

    # ---------------- Açıklamalar ----------------
    aciklamalar_yaz(wb.create_sheet("Açıklamalar"), A, gunici_mod)

    # Yazdırma: yatay ve sayfa genişliğine sığdır
    for sayfa in wb.worksheets:
        sayfa.page_setup.orientation = "landscape"
        sayfa.page_setup.paperSize = sayfa.PAPERSIZE_A4
        sayfa.sheet_properties.pageSetUpPr.fitToPage = True
        sayfa.page_setup.fitToWidth = 1
        sayfa.page_setup.fitToHeight = 0
    wb.save(yol)
    return yol


def aciklamalar_yaz(ws, A, gunici_mod: bool = False):
    satirlar = gunici_aciklama(A) if gunici_mod else [
        ("GENEL", ""),
        ("Bu rapor", "Teknik ve temel göstergelerden otomatik üretilmiş bir taramadır; yatırım tavsiyesi değildir."),
        ("Genel Puan", f"Teknik Puan x {A.TEKNIK_AGIRLIK:.0%} + Temel Puan x {1 - A.TEKNIK_AGIRLIK:.0%}. "
                       "Temel veri yoksa Genel Puan = Teknik Puan."),
        ("Karar", f"Genel Puan ≥{A.GUCLU_AL}: GÜÇLÜ AL, ≥{A.AL}: AL, ≤{A.SAT}: SAT, ≤{A.GUCLU_SAT}: GÜÇLÜ SAT, "
                  "arası NÖTR. SAT = alım için uygun değil / elde varsa çıkış düşünülebilir."),
        ("Sinyal Durumu", f"Backtest kurallarına göre son durum. YENİ AL: son kapanışta puan {A.BACKTEST_GIRIS_PUANI}"
                          " eşiğini yukarı kesti (ertesi açılışta giriş). AL (n mum önce): yakın zamanda girildi. "
                          "POZİSYONDA: kurala göre hâlâ pozisyonda. YENİ SAT / SAT: çıkış sinyali. BEKLE: sinyal yok."),
        ("", ""),
        ("TEKNİK PUAN (0-100)", ""),
        ("Trend (35)", "Fiyat>EMA200 (10), EMA50>EMA200 (8), EMA21>EMA50 (7), Fiyat>EMA21 (5), ADX>20 ve +DI>-DI (5)"),
        ("Momentum (30)", "MACD>Sinyal (8), MACD histogramı artıyor (4), MACD>0 (4), RSI 50-70 (10) / 40-50 (5) / "
                          "70-80 (4), RSI son 3 mumda yükseliyor (4)"),
        ("Hacim (15)", "Yükselen mumda RVOL≥1,5 (7) veya ≥1 (3), OBV kendi 20 EMA'sının üstünde (8)"),
        ("Sinyal (20)", f"Son {A.SINYAL_PENCERESI} mumda MACD AL kesişimi (6), RSI 30 veya 50'yi yukarı kesti (3), "
                        "Bollinger %B 0,5-1 arası (3), hacimli direnç kırılımı (8)"),
        ("Cezalar", "RSI>80 (-8), fiyat EMA21'in 3 ATR üstünde / aşırı uzamış (-5), yeni MACD SAT kesişimi (-6), "
                    "hacimli destek kırılımı (-8)"),
        ("", ""),
        ("TEMEL PUAN (0-100)", ""),
        ("Hisseler", "ROE, net kâr marjı, gelir ve kâr büyümesi, borç/özkaynak, cari oran, faaliyet ve serbest "
                     "nakit akışı, F/K, PD/DD, temettü verimi, kurumsal/içeriden ortaklık payı. Sadece mevcut "
                     "kalemler puanlanır (en az 4 kalem gerekir)."),
        ("Kripto", "Piyasa değeri sırası, 24s hacim / piyasa değeri, dolaşımdaki arz oranı (kilit açılımı riski), "
                   "FDV / piyasa değeri (seyrelme riski). Kaynak: CoinGecko."),
        ("", ""),
        ("KOLONLAR", ""),
        ("RVOL", f"Göreli hacim: son mum hacmi / önceki {A.HACIM_ORTALAMA} mum ortalaması"),
        ("ATR %", f"{A.ATR_PERIYOT} mumluk ortalama gerçek aralığın fiyata oranı (oynaklık)"),
        ("Endekse Göre 3A", "Son 90 günde endekse (BIST: XU100, ABD: SPY, Kripto: BTC) göre göreli getiri"),
        ("Destek / Direnç", f"Son {A.DESTEK_DIRENC_GERIYE} mumdaki pivot tepe/diplerin kümelenmesiyle bulunan seviyeler"),
        ("Stop", f"Fiyat - {A.ATR_STOP_CARPANI} x ATR. Yakında destek varsa (en az 1 ATR uzakta) desteğin "
                 "0,25 ATR altı; ikisinden yüksek (daha sıkı) olanı."),
        ("Hedef 1 / 2", f"Fiyat + risk x {A.HEDEF_R[0]} / x {A.HEDEF_R[1]} (risk = fiyat - stop)"),
        ("Direnç R/R", "En yakın dirence kadar olan kazanç / risk oranı. 2'nin üstü tercih edilir."),
        ("Likidite", "Ortalama günlük işlem tutarı ayarlardaki eşiğin altındaysa 'Düşük'."),
        ("", ""),
        ("BACKTEST", ""),
        ("Kurallar", f"Teknik puan {A.BACKTEST_GIRIS_PUANI} eşiğini yukarı kesince ertesi açılışta AL; stop = giriş - "
                     f"{A.ATR_STOP_CARPANI} ATR; hedef = risk x {A.BACKTEST_HEDEF_R}; puan {A.BACKTEST_CIKIS_PUANI} "
                     f"altına inerse ertesi açılışta, en geç {A.BACKTEST_MAKS_MUM} mumda çıkış."),
        ("Maliyet", f"Her işlemde tek yön %{A.KOMISYON * 100:.2f} komisyon + %{A.KAYMA * 100:.2f} kayma düşülür."),
        ("Uyarı", "Geçmiş performans gelecekteki sonuçları garanti etmez. Backtest sonuçları aşırı uyum "
                  "(overfitting) içerebilir; tek başına karar aracı olarak kullanmayın."),
    ]
    _aciklama_yaz(ws, satirlar)


def gunici_aciklama(A):
    G, C = A.GUNICI_GIRIS_PUANI, A.GUNICI_CIKIS_PUANI
    return [
        ("GENEL", ""),
        ("Bu rapor", "Gün içi (day trade) teknik tarama; yatırım tavsiyesi değildir. Hisselerde Yahoo verisi kullanılır "
                     f"(BIST ~{A.VERI_GECIKMESI_DK.get('bist', 0)} dk gecikmeli), kriptoda Binance."),
        ("Puan", "0-100. Yüksek puan yükseliş yönünde, düşük puan düşüş yönünde uyum demektir."),
        ("Karar", f"≥{A.GUCLU_AL}: GÜÇLÜ AL, ≥{A.AL}: AL, ≤{A.SAT}: SAT, ≤{A.GUCLU_SAT}: GÜÇLÜ SAT, arası NÖTR."),
        ("Yön", "Long = alış yönlü, Short = açığa satış yönlü (short ayarlardan piyasa bazında açılıp kapatılır)."),
        ("Sinyal Durumu", f"YENİ AL: puan {G}'i yukarı kesti ve fiyat VWAP üstünde (sonraki mum açılışında giriş). "
                          f"YENİ SHORT: puan {100 - G}'i aşağı kesti ve fiyat VWAP altında. AL/SHORT (n mum önce): yakın "
                          "zamanda girildi. LONG'DA/SHORT'TA: pozisyon sürüyor. YENİ ÇIKIŞ: puan döndü. ÇIKIŞ (..): "
                          "stop, hedef, gün sonu veya süre nedeniyle kapandı. SEANS SONU: kapanışa az kaldığı için yeni "
                          "giriş yok."),
        ("", ""),
        ("GÜN İÇİ PUAN", ""),
        ("Trend (35)", "Fiyat>VWAP (10), EMA9>EMA21 (7), Fiyat>EMA50 (5), 1 saatlik trend yukarı (8), ADX>20 ve +DI>-DI (5)"),
        ("Momentum (25)", "MACD>Sinyal (7), histogram artıyor (4), RSI 50-70 (10) / 40-50 (4) / 70-80 (4), RSI yükseliyor (4)"),
        ("Hacim (20)", "Gün içi RVOL ≥1,5 (8) / ≥1 (4), yükselen mumda RVOL≥1,5 (6), OBV yükselişte (6)"),
        ("Kurulum (20)", "ORB veya 20 mum zirvesinin hacimli kırılımı (8), VWAP'ı yukarı kesme (6), önceki gün zirvesini aşma (6)"),
        ("Cezalar", "RSI>80 (-8), fiyat VWAP'ın 3 ATR üstünde (-6), MACD SAT kesişimi (-6), hacimli VWAP kaybı (-6), "
                    "ORB / 20 mum dibi aşağı kırılımı (-6)"),
        ("", ""),
        ("KOLONLAR", ""),
        ("VWAP", "Hacim ağırlıklı ortalama fiyat; her seans (kriptoda her UTC günü) başında sıfırlanır."),
        ("ORB Üst / Alt", f"Açılış aralığı: seansın ilk {A.ACILIS_ARALIGI_DK} dakikasının en yüksek / en düşük seviyesi."),
        ("Önceki Gün Y/D, Pivot", "Önceki seansın en yüksek / en düşük seviyesi; klasik pivot P, R1, S1."),
        ("Gün İçi RVOL", "Bugüne kadarki kümülatif hacim / önceki 10 seansın aynı saatteki ortalaması."),
        ("Gap %", "Bugünün açılışının önceki kapanışa göre farkı."),
        ("Stop", f"Giriş ∓ {A.GUNICI_ATR_STOP} ATR; yakında VWAP/ORB/önceki gün/pivot seviyesi varsa (en az 0,75 ATR uzakta) "
                 "o seviyenin 0,25 ATR ötesi. Açık pozisyonda pozisyonun kendi stop'u gösterilir."),
        ("Hedef 1 / 2", f"Risk x {A.GUNICI_HEDEF_R[0]} / x {A.GUNICI_HEDEF_R[1]}. Backtest ve bildirimlerde kâr al = Hedef 1."),
        ("Direnç R/R", "Long'da en yakın dirence, Short'ta en yakın desteğe kadar kazanç / risk."),
        ("Likidite", "Son 5 seansın ortalama günlük işlem tutarı ayarlardaki eşiğin altındaysa 'Düşük' (bildirim gitmez)."),
        ("", ""),
        ("BACKTEST", ""),
        ("Kurallar", f"Sinyal mumunun kapanışında karar, sonraki mumun açılışında giriş. Çıkış: stop, Hedef 1, puanın "
                     f"dönmesi (long'da <{C}, short'ta >{100 - C}), en fazla {A.GUNICI_MAKS_MUM} mum, hisselerde seans "
                     f"sonu (geceye pozisyon taşınmaz). Seans bitimine {A.SON_GIRIS_DK} dk kala yeni giriş yok."),
        ("Maliyet", f"Her işlemde tek yön %{A.KOMISYON * 100:.2f} komisyon + %{A.KAYMA * 100:.2f} kayma."),
        ("Uyarı", "Gün içi işlem yüksek risklidir; geçmiş performans geleceği garanti etmez. Veri gecikmesi, "
                  "kayma ve emir iletim süresi gerçek sonuçları değiştirir."),
    ]


def _aciklama_yaz(ws, satirlar):
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 130
    for i, (a, b) in enumerate(satirlar, 1):
        ca, cb = ws.cell(row=i, column=1, value=a), ws.cell(row=i, column=2, value=b)
        cb.alignment = Alignment(wrap_text=True, vertical="top")
        ca.alignment = Alignment(vertical="top")
        if a and not b:
            ca.font = Font(bold=True, color="FFFFFF")
            ca.fill = BASLIK_DOLGU
            cb.fill = BASLIK_DOLGU
        elif a:
            ca.font = Font(bold=True)
