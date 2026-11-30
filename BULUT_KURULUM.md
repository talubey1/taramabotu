# Botu Bulutta Çalıştırma (GitHub Actions) — Adım Adım

Bu kurulumdan sonra bot **GitHub'ın sunucularında** kendiliğinden çalışır: **her 15 dakikada bir** gün içi
(day trade) tarama yapar, yeni bir AL / SHORT / ÇIKIŞ sinyali oluştuğunda **Telegram'ınıza anında bildirim**
gönderir. Bilgisayarınızın açık olması gerekmez.

> **Deponuz Public (herkese açık) kalsın.** Bot günde ~96 kez çalıştığı için Private depoda ücretsiz
> kota (ayda 2.000 dakika) birkaç haftada biter; Public depoda sınırsız ve ücretsizdir. Token'larınız
> koda yazılmadığı (Secrets'ta durduğu) için güvenlik sorunu yoktur.

Toplam süre: yaklaşık 15 dakika.

---

## Adım 1 — Telegram botunuzu oluşturun (5 dk)

1. Telegram'da **@BotFather**'ı açın, `/newbot` yazın.
2. Bota bir ad verin (ör. `Tarama Botum`), sonra `bot` ile biten bir kullanıcı adı (ör. `ahmet_tarama_bot`).
3. BotFather size bir **token** verir (ör. `7412345678:AAH...`). Bir yere kopyalayın.
4. Oluşturduğunuz botu açıp **Başlat (/start)** düğmesine basın. (Bunu yapmazsanız bot size yazamaz.)
5. **@userinfobot**'u açın, `/start` yazın. Size gösterdiği **Id** numarası sizin **chat id**'nizdir.

## Adım 2 — GitHub hesabı ve depo (3 dk)

1. https://github.com adresinden ücretsiz hesap açın (zaten varsa giriş yapın).
2. Sağ üstteki **+** → **New repository**.
3. Repository name: `tarama-botu` → **Public** bırakın → **Create repository**.

## Adım 3 — Dosyaları yükleyin (3 dk)

1. Size gönderilen zip'i bilgisayarınızda açın.
2. Yeni deponun sayfasında **"uploading an existing file"** bağlantısına tıklayın
   (veya **Add file → Upload files**).
3. `tarama_botu` klasörünün **içindeki her şeyi** seçip sayfaya sürükleyin —
   **`.github` klasörü dahil**. Aşağıdaki **Commit changes** düğmesine basın.
4. Kontrol: Deponun ana sayfasında `.github`, `tarama.py`, `ayarlar.py`, `requirements.txt` ... görünmeli.

> **Mac kullanıyorsanız:** `.github` klasörü Finder'da gizlidir. Görmek için **Cmd + Shift + .** tuşlarına basın.
>
> **`.github` yüklenmediyse:** **Add file → Create new file** deyin, dosya adı kutusuna tam olarak
> `.github/workflows/tarama.yml` yazın, zip'teki aynı dosyanın içeriğini yapıştırıp **Commit changes** deyin.

## Adım 4 — Telegram bilgilerini gizli olarak ekleyin (2 dk)

Token kodun içine yazılmaz; GitHub'ın şifreli "Secrets" bölümüne konur.

1. Depoda **Settings** → soldan **Secrets and variables** → **Actions** → **New repository secret**.
2. Name: `TELEGRAM_TOKEN`  —  Secret: BotFather'ın verdiği token → **Add secret**.
3. Tekrar **New repository secret**. Name: `TELEGRAM_CHAT_ID`  —  Secret: @userinfobot'taki Id → **Add secret**.

## Adım 5 — İlk taramayı başlatın (1 dk + 3-6 dk bekleme)

1. Depoda üstteki **Actions** sekmesine girin. (Uyarı çıkarsa **"I understand my workflows, go ahead and enable them"** deyin.)
2. Soldan **Tarama** → sağda **Run workflow** → yeşil **Run workflow** düğmesi.
3. Birkaç dakika sonra yeşil tik çıkar ve **Telegram'ınıza özet + Excel + PDF** gelir.
4. Raporlar ayrıca o çalıştırmanın sayfasının en altındaki **Artifacts** bölümünde 14 gün durur.

Bu kadar. Bundan sonra bot kendiliğinden çalışır.

---

## Otomatik çalışma (gün içi)

Bot her saatin **07, 22, 37 ve 52.** dakikalarında çalışır ve o an seansı açık piyasaları tarar:

| Piyasa | Ne zaman taranır (Türkiye saati) |
|---|---|
| BIST | Hafta içi ~10:30 – 18:45 (Yahoo verisi ~15 dk gecikmeli) |
| ABD | Hafta içi kışın ~17:45 – 00:30, yazın ~16:45 – 23:30 (yaz/kış saati otomatik) |
| Kripto | 7/24 |

Telegram'a sadece **yeni** bir olay olduğunda mesaj gelir (yeni AL, yeni SHORT, stop/hedef/puan nedeniyle
çıkış). Aynı sinyal iki kez gönderilmez. Hisselerde pozisyonlar seans sonunda kapatılmış sayılır.

**Önemli sınırlamalar:**
- GitHub zamanlanmış görevleri yoğun saatlerde **5-20 dakika geç** başlatabilir. Saniyelerin önemli
  olduğu işlemler için botu kendi bilgisayarınızda `python tarama.py --her 15` ile çalıştırın; mum
  kapanışlarına hizalı çalışır.
- BIST verisi gecikmeli olduğu için BIST sinyalleri gerçek fiyattan 15-20 dakika geride kalır.
- Depoda 60 gün hiç değişiklik yapılmazsa GitHub zamanlamayı durdurur; Actions sekmesinden
  **Enable workflow** ile tekrar açarsınız.

**Sıklığı değiştirmek için:** `.github/workflows/tarama.yml` dosyasındaki `cron: "7,22,37,52 * * * *"`
satırını değiştirin (ör. 30 dakikada bir: `"7,37 * * * *"`).

## Elle tarama (istediğiniz an)

**Actions → Tarama → Run workflow** ekranında:

- **Mod:** `gunici` (day trade) veya `gunluk` (günlük mumlarla swing raporu + temel analiz)
- **Piyasalar:** `bist`, `abd`, `kripto` (boşlukla, ör. `bist kripto`)
- **Zaman dilimi:** `ayarlar` (ayarlar.py'deki); gün içi için `5m`, `15m`, `30m`, `1h`; günlük için `1d`, `4h`, `1wk`
- **Semboller (isteğe bağlı):** ör. `--bist THYAO ASELS --abd NVDA --kripto BTC SOL`
  (doldurursanız sadece bunlar taranır)

GitHub'ın telefon uygulamasından da aynı şekilde çalıştırabilirsiniz. Elle çalıştırmada Excel + PDF rapor
üretilir; çalıştırmanın sayfasındaki **Artifacts** bölümünden 3 gün boyunca indirebilirsiniz.

## Ayarları değiştirmek

GitHub'da `ayarlar.py` dosyasını açın → kalem simgesi → değiştirin (sembol listeleri, eşikler, stop
çarpanı vb.) → **Commit changes**. Bir sonraki taramada geçerli olur. Telegram alanlarını bu dosyada
**boş bırakın**; değerler Adım 4'teki Secrets'tan okunur.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| Çalıştırma kırmızı ✗ oldu | Çalıştırmaya tıklayın → **tara** → **Taramayı çalıştır** adımını açın, hata satırlarını kopyalayıp bana gönderin. |
| Telegram'a bir şey gelmiyor | Botunuza /start yazdınız mı? Secret adları birebir `TELEGRAM_TOKEN` ve `TELEGRAM_CHAT_ID` mi? Çalıştırma günlüğünde "Telegram" geçen satıra bakın. |
| Bazı hisselerin verisi gelmedi | Yahoo bulut sunucularını zaman zaman kısıtlayabilir. Tekrar çalıştırın; sürerse `ayarlar.py`'de `ESZAMANLI_ISTEK = 2` yapın. Gelmeyenler Excel'in Özet sayfasında listelenir. |
| Kripto "Yahoo" kaynağından geldi | Binance o an ulaşılamadıysa bot otomatik Yahoo'ya geçer; tarama yine çalışır. |
| Zamanlanmış görev çalışmadı | Actions sekmesinde iş akışının **devre dışı** olmadığını kontrol edin (Enable workflow). |

> Bu bot yatırım tavsiyesi vermez; puan ve sinyaller karar destek amaçlıdır.
