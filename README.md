# SAÜ Endüstri Müh. duyuru + ÜMDE firma takibi

Her 10 dakikada bir şunları kontrol eder, yeni bir şey varsa mail atar:

- **Duyurular:** https://ie.sakarya.edu.tr/tr/duyuru/goruntule/liste/62810/1 sayfasına yeni duyuru eklenince
- **ÜMDE firma listesi:** firma duyurusuna ya da ekteki PDF firma listesine yeni firma eklenince (mailde yeni firmalar yazar)
- Bölüm başlığında "firma başvuru" geçen yeni bir duyuru yayınlarsa, firma takibi otomatik olarak o yeni duyuruya geçer.

Ücretsizdir ve GitHub Actions üzerinde çalışır. Bilgisayarın açık olması gerekmez.

## Kurulum

Şifre ya da ayar gerekmez. Bildirimler GitHub üzerinden gelir: yeni bir şey olunca depoda bir
**issue** açılır ve depo sahibi etiketlenir. GitHub da bunu, GitHub hesabındaki e-posta adresine mail olarak gönderir.

1. Maillerin gelmesi için https://github.com/settings/notifications sayfasında
   **Participating, @mentions and custom** bölümünde **Email** seçili olmalı (varsayılan olarak açıktır).
2. Maillerin gideceği adres https://github.com/settings/emails sayfasındaki birincil adrestir.
3. Depo → **Actions → Duyuru takip → Run workflow** ile ilk çalıştırmayı yap.
   "Duyuru takibi başladı" başlıklı bir issue açılır ve mail gelir.

### İsteğe bağlı: doğrudan SMTP ile mail
Depo → Settings → Secrets and variables → Actions sayfasında `SMTP_USER`, `SMTP_PASS` ve `MAIL_TO`
secret'ları tanımlanırsa issue yerine doğrudan mail gönderilir. Gmail için uygulama şifresi gerekir.

## Notlar
- GitHub zamanlanmış işleri bazen 5–15 dk gecikmeli çalıştırır.
- `state.json` her gün güncellenir. Bu, GitHub'ın 60 gün işlem görmeyen depolarda zamanlamayı kapatmasını engeller.
- Kontrol sıklığını değiştirmek için `takip.yml` içindeki `cron` satırını düzenle.
- Actions'ta çalıştırma kırmızı (hatalı) görünürse ve hata sayfaya ulaşamamakla ilgiliyse, üniversite sitesi
  yurt dışı (GitHub) sunucularını engelliyor olabilir. Bu durumda aynı betik kendi bilgisayarında da
  çalışır: `pip install requests beautifulsoup4 pdfplumber`, ortam değişkenlerini ayarla, `python takip.py` komutunu
  Windows Görev Zamanlayıcı ile 10 dakikada bir çalıştır.
- Hatalı çalıştırmaları GitHub kendisi de mail ile bildirir. Yani sistem bozulursa da haberin olur.
