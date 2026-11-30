"""
TARAMA BOTU - AYARLAR
=====================
Botu bu dosyadan yönetirsiniz. Değiştirdikten sonra kaydedip `python tarama.py`
ile tekrar çalıştırmanız yeterli.
"""
import os

# ---------------------------------------------------------------------------
# 1) TARANACAK PİYASALAR VE SEMBOLLER
# ---------------------------------------------------------------------------
# Komut satırında --piyasa verilmezse bu listedekiler taranır.
PIYASALAR = ["bist", "abd", "kripto"]

# BIST 30 (1 Ekim - 31 Aralık 2026 dönemi bileşimi). ".IS" eki otomatik eklenir.
# Endeks her çeyrek güncellenir; listeyi dilediğiniz gibi değiştirebilirsiniz.
BIST_HISSELERI = [
    "AEFES", "AKBNK", "ASELS", "ASTOR", "BIMAS", "EKGYO", "ENKAI", "EREGL",
    "FROTO", "GARAN", "GUBRF", "ISCTR", "KCHOL", "KRDMD", "MGROS", "PETKM",
    "PGSUS", "SAHOL", "SASA", "SISE", "TAVHL", "TCELL", "THYAO", "TOASO",
    "TRALT", "TRMET", "TTKOM", "TUPRS", "VAKBN", "YKBNK",
]
# İsteğe bağlı ek BIST hisseleri (BIST 50/100'den). Boş bırakabilirsiniz.
BIST_EKSTRA = [
    "HALKB", "ULKER", "OYAKC", "BTCIM", "TURSG", "PASEU", "CIMSA", "ENJSA",
    "ALARK", "TSKB", "SOKM", "DOAS", "MAVI", "TKFEN", "OTKAR", "CCOLA",
]

ABD_HISSELERI = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "AMD",
    "NFLX", "ORCL", "CRM", "ADBE", "PLTR", "INTC", "JPM", "BAC", "V", "MA",
    "UNH", "LLY", "JNJ", "MRK", "ABBV", "XOM", "CVX", "PG", "KO", "PEP",
    "WMT", "COST", "HD", "DIS", "BA", "CAT",
]

# Kripto: Binance'te KRIPTO_KARSI paritesiyle taranır (BTC -> BTCUSDT).
KRIPTO_COINLER = [
    "BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "TRX", "AVAX", "LINK",
    "DOT", "TON", "LTC", "BCH", "NEAR", "SUI", "APT", "ARB", "OP", "ATOM",
    "UNI", "AAVE", "INJ", "FET", "RENDER", "PEPE", "SHIB", "HBAR", "XLM", "FIL",
]
KRIPTO_KARSI = "USDT"
# 0'dan büyükse liste yerine Binance'te son 24 saat hacmi en yüksek N coin
# otomatik seçilir (stablecoin ve kaldıraçlı tokenlar hariç).
KRIPTO_OTOMATIK_ILK_N = 0

# Endekse göre güç (göreli performans) için karşılaştırma sembolleri
KARSILASTIRMA = {"bist": "XU100.IS", "abd": "SPY", "kripto": "BTC"}

# ---------------------------------------------------------------------------
# 2) VERİ
# ---------------------------------------------------------------------------
# Zaman dilimi: hisseler için "1d", "1wk", "1h", "4h"; kripto için
# "1h", "4h", "1d", "1w". (Yahoo'da 1h/4h verisi en fazla ~730 gün geriye gider.)
ZAMAN_DILIMI = {"bist": "1d", "abd": "1d", "kripto": "1d"}
GECMIS_GUN = 730                 # kaç günlük geçmiş indirilsin
KAPANMAMIS_MUMU_AT = True        # kriptoda henüz kapanmamış son mumu hesaba katma
ESZAMANLI_ISTEK = 4              # aynı anda yapılacak istek sayısı (artırırsanız Yahoo engelleyebilir)
ONBELLEK_KLASORU = "onbellek"
TEMEL_ONBELLEK_SAAT = 24         # temel veriler kaç saat önbellekte tutulsun

# ---------------------------------------------------------------------------
# 3) GÖSTERGE PARAMETRELERİ (TradingView varsayılanlarıyla aynı)
# ---------------------------------------------------------------------------
EMA_PERIYOTLARI = (9, 21, 50, 200)
SMA_PERIYOTLARI = (20, 50, 200)
MACD = (12, 26, 9)
RSI_PERIYOT = 14
BOLLINGER = (20, 2.0)
ATR_PERIYOT = 14
ADX_PERIYOT = 14
HACIM_ORTALAMA = 20
KIRILIM_PENCERESI = 20           # "kırılım" için bakılan önceki zirve/dip mum sayısı
SINYAL_PENCERESI = 3             # son kaç mumdaki olaylar "yeni sinyal" sayılır
PIVOT_GENISLIK = 5               # destek/direnç için pivot penceresi (her iki yanda mum)
DESTEK_DIRENC_GERIYE = 250       # destek/direnç aranacak mum sayısı

# ---------------------------------------------------------------------------
# 4) PUANLAMA VE KARAR
# ---------------------------------------------------------------------------
# Genel Puan = Teknik x TEKNIK_AGIRLIK + Temel x (1 - TEKNIK_AGIRLIK)
# Temel veri yoksa Genel Puan = Teknik Puan.
TEKNIK_AGIRLIK = 0.70
GUCLU_AL = 75
AL = 60
SAT = 40
GUCLU_SAT = 25

# Minimum ortalama günlük işlem hacmi (yerel para birimi). Altındakiler
# "Düşük" likidite olarak işaretlenir ve Özet'teki en iyiler listesine girmez.
MIN_ISLEM_HACMI = {"bist": 50_000_000, "abd": 20_000_000, "kripto": 10_000_000}

# ---------------------------------------------------------------------------
# 5) RİSK YÖNETİMİ (sadece alış yönlü)
# ---------------------------------------------------------------------------
ATR_STOP_CARPANI = 2.0           # Stop = Fiyat - 2 x ATR (yakında destek varsa onun altı)
HEDEF_R = (2.0, 3.0)             # Hedef 1 ve Hedef 2 = risk mesafesinin 2 ve 3 katı

# ---------------------------------------------------------------------------
# 6) TEMEL ANALİZ
# ---------------------------------------------------------------------------
TEMEL_ANALIZ = True
# Hız için temel veri, her piyasada teknik puanı en yüksek N sembol için çekilir.
# 0 yazarsanız tüm semboller için çekilir (daha yavaş).
TEMEL_ANALIZ_ILK_N = 30

# ---------------------------------------------------------------------------
# 7) BACKTEST (geriye dönük test)
# ---------------------------------------------------------------------------
BACKTEST = True
BACKTEST_GIRIS_PUANI = 60        # Teknik puan bu değerin üstüne çıkınca ertesi açılışta AL
BACKTEST_CIKIS_PUANI = 45        # Puan bunun altına inerse ertesi açılışta SAT
BACKTEST_HEDEF_R = 2.0           # Kâr al = risk x 2
BACKTEST_MAKS_MUM = 40           # Pozisyon en fazla kaç mum tutulsun
KOMISYON = 0.001                 # tek yön komisyon (%0,1)
KAYMA = 0.0005                   # tek yön kayma (%0,05)

# ---------------------------------------------------------------------------
# 8) ÇIKTI
# ---------------------------------------------------------------------------
CIKTI_KLASORU = "raporlar"
CIKTI_FORMATLARI = ["excel", "pdf"]
OZET_ILK_N = 20                  # Özet sayfasında listelenecek en iyi sembol sayısı
PDF_GRAFIK_SAYISI = 10           # PDF'te grafikli detay sayfası çıkarılacak sembol sayısı
GRAFIK_MUM_SAYISI = 160          # grafiklerde gösterilecek son mum sayısı

# ---------------------------------------------------------------------------
# 9) TELEGRAM (isteğe bağlı)
# ---------------------------------------------------------------------------
# @BotFather'dan bot oluşturup token'ı, @userinfobot'tan chat id'nizi yazın.
# Boş bırakırsanız Telegram'a gönderim yapılmaz.
# Bulutta (GitHub) çalışırken bu alanları BOŞ bırakın; değerler GitHub'daki
# gizli ayarlardan (Secrets) otomatik okunur, böylece token kodda görünmez.
TELEGRAM_TOKEN = "" or os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = "" or os.environ.get("TELEGRAM_CHAT_ID", "")
TELEGRAM_DOSYA_GONDER = True     # Excel/PDF dosyalarını da gönder
TELEGRAM_ILK_N = 10              # mesajda listelenecek sembol sayısı

# ---------------------------------------------------------------------------
# 10) GÜN İÇİ (DAY TRADE) MODU
# ---------------------------------------------------------------------------
# "gunici" = gün içi / day trade (varsayılan), "gunluk" = günlük mumlarla swing taraması.
# Komut satırından değiştirmek için: python tarama.py --mod gunluk
VARSAYILAN_MOD = "gunici"

GUNICI_PIYASALAR = ["bist", "abd", "kripto"]
GUNICI_ZAMAN = {"bist": "15m", "abd": "15m", "kripto": "15m"}   # 5m, 15m, 30m veya 1h
GUNICI_GECMIS_GUN = 30           # Yahoo, 1 saatten kısa mumlarda en fazla ~60 gün geriye gider

# Seans saatleri (borsanın kendi yerel saatiyle). ABD saatleri yaz/kış saatine göre otomatik ayarlanır.
SEANSLAR = {"bist": ("Europe/Istanbul", "10:00", "18:00"),
            "abd": ("America/New_York", "09:30", "16:00")}
VERI_GECIKMESI_DK = {"bist": 15, "abd": 0, "kripto": 0}        # Yahoo'nun BIST verisi ~15 dk gecikmeli
ACILIS_ARALIGI_DK = 30           # ORB: seansın ilk 30 dakikasının en yüksek/en düşük seviyesi
SON_GIRIS_DK = 30                # seans kapanışına 30 dakika kala yeni pozisyon açılmaz
GUN_SONU_KAPAT = True            # hisselerde pozisyon seans sonunda kapatılır (geceye taşınmaz)
GUNICI_SHORT = {"bist": False, "abd": True, "kripto": True}    # açığa satış (short) sinyalleri

GUNICI_ATR_STOP = 1.5            # Stop = giriş -/+ 1,5 x ATR (yakında VWAP/ORB/pivot seviyesi varsa onun ötesi)
GUNICI_HEDEF_R = (1.5, 2.5)      # Hedef 1 (kâr al) ve Hedef 2 = risk mesafesinin 1,5 ve 2,5 katı
GUNICI_GIRIS_PUANI = 65          # Long: puan 65'i yukarı keserse | Short: 35'i (100-65) aşağı keserse
GUNICI_CIKIS_PUANI = 45          # Long: puan 45'in altına inerse | Short: 55'in (100-45) üstüne çıkarsa
GUNICI_MAKS_MUM = 24             # pozisyon en fazla 24 mum tutulur (15 dakikalıkta 6 saat)

# Ortalama günlük işlem hacmi bunun altındakiler "Düşük" likidite sayılır, bildirim gönderilmez
GUNICI_MIN_GUNLUK_HACIM = {"bist": 200_000_000, "abd": 100_000_000, "kripto": 50_000_000}
GUNICI_CIKTI = ["excel"]         # her taramada kaydedilecek rapor; "pdf" de eklenebilir
GUNICI_DURUM_KLASORU = "durum"   # gönderilen sinyallerin kaydı (aynı sinyal iki kez gelmesin diye)
