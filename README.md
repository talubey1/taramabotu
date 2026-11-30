# Hisse & Kripto Tarama Botu

BIST, ABD hisseleri ve kripto paraları tarar. İki modu vardır:

- **Gün içi / day trade (varsayılan):** 15 dakikalık mumlar, VWAP, açılış aralığı (ORB) kırılımı, önceki gün
  zirve/dip, pivot, gün içi hacim; **long ve short** sinyalleri, gün içi stop/hedef, seans sonu kapatmalı
  backtest ve yeni sinyalde **anlık Telegram bildirimi**.
- **Günlük / swing (`--mod gunluk`):** günlük mumlarla **teknik + temel analiz**, AL/SAT, stop/hedef,
  backtest; Excel ve PDF rapor.

> Bu program yatırım tavsiyesi vermez. Ürettiği puan ve sinyaller karar destek amaçlıdır.

---

## 1. Kurulum

1. **Python 3.10 veya üstü** kurun: https://www.python.org/downloads/
   (Windows'ta kurulumda **"Add Python to PATH"** kutusunu işaretleyin.)
2. Bu klasörü bilgisayarınıza çıkarın.
3. Paketleri kurun:
   - **Windows:** `kurulum.bat` dosyasına çift tıklayın.
   - **Mac / Linux:** terminalde klasöre girip `pip install -r requirements.txt`

## 2. Çalıştırma

- **Windows:** `calistir.bat` dosyasına çift tıklayın.
- **Terminal:** `python tarama.py`

Raporlar `raporlar/` klasörüne `tarama_YYYYAAGG_SSDD.xlsx` ve `.pdf` olarak kaydedilir.

| Komut | Ne yapar |
|---|---|
| `python tarama.py` | gün içi (day trade) tarama, ayarlar.py'deki tüm piyasalar |
| `python tarama.py --her 15` | **canlı mod:** her 15 dakikada (mum kapanışına hizalı) tarar, sadece açık piyasalar, yeni sinyalleri Telegram'a gönderir |
| `python tarama.py --acik` | sadece şu an seansı açık piyasaları tara |
| `python tarama.py --mod gunluk` | günlük mumlarla swing taraması + temel analiz |
| `python tarama.py --piyasa bist` | sadece BIST (birden fazla: `--piyasa bist kripto`) |
| `python tarama.py --bist THYAO ASELS --abd NVDA --kripto BTC SOL` | sadece verdiğiniz semboller |
| `python tarama.py --zaman 5m --piyasa kripto` | gün içi 5 dakikalık mumlar (`5m`, `15m`, `30m`, `1h`) |
| `python tarama.py --mod gunluk --zaman 4h` | günlük modda 4 saatlik mumlar (`1h`, `4h`, `1d`, `1wk`) |
| `python tarama.py --cikti excel` | sadece Excel (veya `pdf`) |
| `python tarama.py --temel-yok` | temel analizi atla (çok daha hızlı) |
| `python tarama.py --her 60` | her 60 dakikada bir otomatik tekrar tara |
| `python tarama.py --demo` | internetsiz deneme (uydurma veriyle) |
| `python tarama.py -v` | ayrıntılı günlük (hata ararken) |

## 3. Ayarlar (`ayarlar.py`)

Dosyayı Not Defteri / VS Code ile açıp düzenleyin. En sık değiştirilenler:

- `BIST_HISSELERI`, `BIST_EKSTRA`, `ABD_HISSELERI`, `KRIPTO_COINLER` → taranacak semboller
  (BIST listesi 1 Ekim–31 Aralık 2026 BIST 30 bileşimidir; her çeyrek güncellenir).
- `KRIPTO_OTOMATIK_ILK_N = 50` → liste yerine Binance'te en çok işlem gören 50 coin.
- `ZAMAN_DILIMI` → piyasa başına mum periyodu.
- `GUCLU_AL / AL / SAT / GUCLU_SAT` → karar eşikleri.
- `TEKNIK_AGIRLIK` → genel puanda teknik/temel ağırlığı (varsayılan %70 / %30).
- `ATR_STOP_CARPANI`, `HEDEF_R` → stop ve hedef mesafeleri.
- `TEMEL_ANALIZ_ILK_N` → temel veri, teknik puanı en yüksek kaç sembol için çekilsin.
- `BACKTEST_*`, `KOMISYON`, `KAYMA` → geriye dönük test kuralları ve maliyetler.
- `MIN_ISLEM_HACMI` → düşük likiditeli sembolleri özet listesinden eler.

## 4. Gün içi (day trade) modu

**Göstergeler (15 dk, ayarlanabilir):** VWAP (her seans sıfırlanır), açılış aralığı (ilk 30 dk) üst/alt,
önceki gün yüksek/düşük/kapanış, pivot P/R1/S1, gap, gün içi kümülatif RVOL (bugünkü hacim / önceki 10
seansın aynı saatteki ortalaması), 1 saatlik trend filtresi, EMA 9/21/50, MACD, RSI, ADX, ATR, OBV.

**Gün İçi Puan (0-100):** Trend 35 (VWAP, EMA'lar, 1s trend, ADX) · Momentum 25 (MACD, RSI) · Hacim 20 ·
Kurulum 20 (ORB/20 mum kırılımı, VWAP'ı geri alma, önceki gün zirvesi) − cezalar. Yüksek puan yükseliş,
düşük puan düşüş yönünde uyumdur.

**Sinyaller:** Long = puan 65'i yukarı keser ve fiyat VWAP üstündeyse; Short = puan 35'i aşağı keser ve
fiyat VWAP altındaysa (short; BIST'te kapalı, ABD ve kriptoda açık — `GUNICI_SHORT`). Giriş sonraki mum
açılışında. Stop: 1,5 ATR veya yakındaki VWAP/ORB/önceki gün/pivot seviyesinin hemen ötesi. Hedef 1 / 2:
riskin 1,5 / 2,5 katı. Çıkış: stop, Hedef 1, puanın dönmesi, en fazla 24 mum; hisselerde seans sonunda
kapatılır, kapanışa 30 dk kala yeni giriş yok.

**Bildirimler:** Telegram'a sadece yeni olaylar gider (yeni AL, yeni SHORT, çıkış). Gönderilenler
`durum/` klasöründe tutulur, aynı sinyal iki kez gelmez. Likiditesi düşük semboller için bildirim gitmez.

**Veri gecikmesi:** Kripto (Binance) ve ABD (Yahoo) gerçek zamanlıya yakındır. Yahoo'nun BIST verisi ~15 dk
gecikmelidir; bot bunu hesaba katar ama BIST sinyalleri gerçek fiyatın gerisinde kalır. Gerçek zamanlı BIST
verisi ücretli veri dağıtıcılarından (lisanslı) alınabilir.

## 5. Günlük (swing) mod — neye bakıyor?

**Teknik (TradingView ile aynı formüller):** EMA 9/21/50/200, SMA 20/50/200, MACD (12,26,9),
RSI (14), Bollinger (20,2) ve sıkışma, ATR (14), ADX/+DI/-DI (14), OBV, göreli hacim (RVOL),
20 mumluk zirve/dip kırılımları, pivot tabanlı destek/direnç, endekse göre göreli güç.

**Sinyaller:** MACD AL/SAT kesişimi, Golden/Death Cross, EMA9-EMA21 kesişimi, fiyatın EMA200'ü
kesmesi, RSI 30/70 dönüşleri, Bollinger alt bant dönüşü, hacimli direnç/destek kırılımı,
yüksek hacim. Hacim desteği olan sinyaller "hacim teyitli" diye işaretlenir.

**Teknik Puan (0-100):**

| Bileşen | Puan | Ölçüt |
|---|---|---|
| Trend | 35 | Fiyat>EMA200, EMA50>EMA200, EMA21>EMA50, Fiyat>EMA21, ADX>20 ve +DI>-DI |
| Momentum | 30 | MACD>Sinyal, histogram artışı, MACD>0, RSI 50-70 bölgesi, RSI yükselişi |
| Hacim | 15 | Yükselen mumda yüksek RVOL, OBV yükseliş eğilimi |
| Sinyal | 20 | Yeni MACD AL, RSI dönüşü, Bollinger konumu, hacimli kırılım |
| Ceza | − | RSI>80, aşırı uzama, yeni MACD SAT, hacimli destek kırılımı |

**Temel (hisseler, Yahoo Finance):** F/K, PD/DD, ROE, kâr marjları, gelir/kâr büyümesi,
borç/özkaynak, cari oran, **faaliyet / yatırım / finansman / serbest nakit akışları**, temettü,
**ortaklık yapısı** (kurumsal pay, içeriden pay, halka açıklık, en büyük kurumsal ortaklar),
analist hedef fiyatı.

**Temel (kripto, CoinGecko):** piyasa değeri sırası, 24s hacim / piyasa değeri, dolaşımdaki arz
oranı (kilit açılımı riski), FDV / piyasa değeri (seyrelme riski), ATH'den uzaklık.

**Genel Puan** = Teknik × 0,70 + Temel × 0,30 → **GÜÇLÜ AL (≥75) / AL (≥60) / NÖTR / SAT (≤40) / GÜÇLÜ SAT (≤25)**

**Stop / Hedef:** Stop = fiyat − 2×ATR veya yakındaki desteğin hemen altı (daha sıkı olan).
Hedef 1 / 2 = risk mesafesinin 2 / 3 katı. "Direnç R/R", en yakın dirence kadar kazanç/risk oranıdır.

**Backtest:** Teknik puan 60'ı yukarı kesince ertesi açılışta alım; ATR stop, 2R hedef, puan
45'in altına inince veya 40 mum dolunca çıkış; komisyon ve kayma düşülür. Kazanma oranı, ortalama
getiri, kâr faktörü, toplam getiri, al-tut karşılaştırması ve maksimum düşüş raporlanır.
Grafiklerdeki ▲/▼ işaretleri bu kurala göre oluşan AL/SAT noktalarıdır.

## 6. Çıktılar

**Excel:** Özet (piyasa özeti, en iyi 20, yeni AL/SAT sinyalleri) · BIST · ABD · Kripto (tüm
göstergeler, filtrelenebilir) · Temel Analiz · Kripto Temel · Backtest · İşlemler · Açıklamalar

**PDF:** Özet tablolar + en iyi 10 sembol için grafik sayfası (mum grafiği, EMA'lar, Bollinger,
destek/direnç, stop/hedef çizgileri, AL/SAT noktaları, hacim, MACD, RSI) ve tüm metrikler.

## 7. Telegram'a gönderme (isteğe bağlı)

1. Telegram'da **@BotFather**'a `/newbot` yazın, verdiği **token**'ı kopyalayın.
2. Oluşan botunuza bir mesaj atın, sonra **@userinfobot**'tan **chat id**'nizi öğrenin.
3. `ayarlar.py` içinde `TELEGRAM_TOKEN` ve `TELEGRAM_CHAT_ID` alanlarını doldurun.

Her taramadan sonra en iyi sembollerin özeti ve Excel/PDF dosyaları Telegram'a gelir.

## 8. Otomatik çalıştırma

- **Bulutta, bilgisayar kapalıyken (önerilen):** GitHub Actions ile her gün kendiliğinden tarar ve
  Telegram'a gönderir. Adım adım anlatım: **`BULUT_KURULUM.md`**
- **Basit yol:** `python tarama.py --her 60` (bilgisayar açık kaldıkça her saat tarar).
- **Windows Görev Zamanlayıcı:** "Temel Görev Oluştur" → Günlük, örn. 18:30 (BIST kapanışı sonrası)
  → Program: `calistir.bat` (veya `python`, bağımsız değişken `tarama.py`, başlangıç klasörü bu klasör).
- **Mac/Linux cron:** `30 18 * * 1-5 cd /klasor/yolu && python3 tarama.py`

## 9. Bilinmesi gerekenler

- **BIST verisi** Yahoo Finance'ten gelir ve gün içinde ~15 dk gecikmelidir. Gün içinde çalıştırırsanız
  son mum henüz kapanmamış olabilir; en sağlıklı sonuç için kapanıştan sonra çalıştırın.
- Yahoo'nun **BIST temel verisi** (özellikle nakit akışı ve ortaklık yapısı) eksik olabilir;
  eksik kalemler puanlamaya katılmaz. Ayrıntılı ortaklık yapısı için KAP'a bakın.
- Çok sık çalıştırırsanız Yahoo geçici olarak istek sınırlayabilir. `ESZAMANLI_ISTEK` değerini
  düşürün veya biraz bekleyin. Temel veriler 24 saat önbellekte tutulur (`onbellek/`).
- **Kripto** verisi Binance'in herkese açık API'sinden alınır (hesap/anahtar gerekmez);
  ulaşılamazsa otomatik olarak Yahoo'ya geçilir.
- Backtest geçmiş veriye dayanır; gelecekteki sonuçları garanti etmez.

## 10. Dosyalar

| Dosya | Görev |
|---|---|
| `tarama.py` | ana program |
| `gunici.py` | gün içi (day trade) modu: göstergeler, puan, long/short backtest, bildirimler |
| `ayarlar.py` | tüm ayarlar |
| `veri.py` | Yahoo / Binance / CoinGecko veri çekme |
| `indikatorler.py` | teknik göstergeler |
| `sinyaller.py` | sinyaller, puanlama, destek/direnç, stop/hedef |
| `temel.py` | temel analiz ve puanı |
| `backtest.py` | geriye dönük test |
| `rapor_excel.py`, `rapor_pdf.py`, `grafik.py` | raporlar |
| `telegram_bildirim.py` | Telegram gönderimi |
| `demo.py` | internetsiz deneme verisi |
