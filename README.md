# SAÜ Endüstri Müh. duyuru + ÜMDE firma takibi

Her 30 dakikada bir şunları kontrol eder, yeni bir şey varsa mail atar:

- **Duyurular:** https://ie.sakarya.edu.tr/tr/duyuru/goruntule/liste/62810/1 sayfasına yeni duyuru eklenince
- **ÜMDE firma listesi:** firma duyurusuna yeni firma (satır) ya da yeni ek dosya eklenince
- Bölüm başlığında "firma başvuru" geçen yeni bir duyuru yayınlarsa, firma takibi otomatik olarak o yeni duyuruya geçer.

Ücretsizdir ve GitHub Actions üzerinde çalışır. Bilgisayarın açık olması gerekmez.

## Kurulum (yaklaşık 10 dakika)

### 1. Mail gönderecek hesap için uygulama şifresi
Gmail önerilir. Outlook.com hesapları artık basit SMTP şifresiyle mail göndermeye izin vermiyor.

1. Gönderici Gmail hesabında 2 adımlı doğrulamayı aç.
2. https://myaccount.google.com/apppasswords adresine gir, bir uygulama şifresi oluştur (16 harf).

Bildirimler istediğin adrese (Outlook dahil) gidebilir. Sadece *gönderen* hesap Gmail olmalı.

### 2. GitHub deposu
1. GitHub'da yeni bir depo oluştur (ör. `duyuru-takip`). **Public** seçersen Actions dakikaları sınırsızdır.
2. Bu klasördeki dosyaları (`takip.py`, `.github/workflows/takip.yml`) depoya yükle.

### 3. Secret'lar
Depo → **Settings → Secrets and variables → Actions → New repository secret**:

| Ad | Değer |
|---|---|
| `SMTP_USER` | gönderen Gmail adresi |
| `SMTP_PASS` | 1. adımdaki 16 harflik uygulama şifresi |
| `MAIL_TO` | bildirimin gideceği adres (birden fazlaysa virgülle ayır) |

(Gmail dışında bir sağlayıcı için `SMTP_HOST` ve `SMTP_PORT` de eklenebilir.)

### 4. İlk çalıştırma
Depo → **Actions → Duyuru takip → Run workflow**. Birkaç dakika içinde "Duyuru takibi başladı"
maili gelmeli. Sonrasında sadece yeni bir şey olduğunda mail gelir.

## Notlar
- GitHub zamanlanmış işleri bazen 5–15 dk gecikmeli çalıştırır.
- `state.json` her gün güncellenir. Bu, GitHub'ın 60 gün işlem görmeyen depolarda zamanlamayı kapatmasını engeller.
- Kontrol sıklığını değiştirmek için `takip.yml` içindeki `cron` satırını düzenle.
- Actions'ta çalıştırma kırmızı (hatalı) görünürse ve hata sayfaya ulaşamamakla ilgiliyse, üniversite sitesi
  yurt dışı (GitHub) sunucularını engelliyor olabilir. Bu durumda aynı betik kendi bilgisayarında da
  çalışır: `pip install requests beautifulsoup4`, ortam değişkenlerini ayarla, `python takip.py` komutunu
  Windows Görev Zamanlayıcı ile 30 dakikada bir çalıştır.
- Hatalı çalıştırmaları GitHub kendisi de mail ile bildirir. Yani sistem bozulursa da haberin olur.
