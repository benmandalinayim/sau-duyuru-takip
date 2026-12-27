"""
Sakarya Üniversitesi Endüstri Mühendisliği duyuru + ÜMDE firma listesi takipçisi.

- Duyuru listesinde yeni bir duyuru çıkınca mail atar.
- Firma duyurusunun sayfasına yeni bir satır (firma) ya da yeni bir ek dosya eklenince mail atar.
- Yeni "firma başvuruları" duyurusu yayınlanırsa takip otomatik olarak o duyuruya geçer.

Durum bilgisi state.json dosyasında tutulur. İlk çalıştırmada mevcut her şey "görüldü" sayılır
ve sadece "takip başladı" maili gönderilir.

Bildirim: varsayılan olarak GitHub'da issue açılır ve GitHub depo sahibine e-posta gönderir
(hiçbir ayar gerekmez). İstenirse doğrudan SMTP ile mail için şu GitHub Secrets eklenebilir:
  SMTP_USER  -> mail gönderecek hesap (ör. ornek@gmail.com)
  SMTP_PASS  -> o hesabın "uygulama şifresi"
  MAIL_TO    -> bildirimin gideceği adres(ler), virgülle ayrılabilir
İsteğe bağlı: SMTP_HOST (varsayılan smtp.gmail.com), SMTP_PORT (varsayılan 587)
"""

import json
import os
import re
import smtplib
import sys
import time
from datetime import datetime, timezone
from email.mime.text import MIMEText
from pathlib import Path
from urllib.parse import urljoin

import io

import pdfplumber
import requests
from bs4 import BeautifulSoup

BASE = "https://ie.sakarya.edu.tr"
DUYURU_LISTE_URL = BASE + "/tr/duyuru/goruntule/liste/62810/1"
FIRMA_URL_VARSAYILAN = (
    BASE + "/tr/duyuru/goster/164197/2026-2027-bahar-yariyili-umde-firma-basvurulari-guncel-12-12-2026"
)
# Bu ifadeye uyan yeni bir duyuru çıkarsa, firma takibi o duyuruya geçer.
# Sadece ana (güncellenmiş) firma listesi duyuruları; "yeni firma: X" gibi tekil duyurular hariç.
FIRMA_DUYURU_DESENI = re.compile(r"firma[\s-]+ba[şs]vuru.*g[üu]ncel", re.IGNORECASE)

STATE_FILE = Path(__file__).with_name("state.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (duyuru-takip)"}
EK_UZANTILARI = (".pdf", ".xls", ".xlsx", ".doc", ".docx", ".zip", ".rar", ".ppt", ".pptx")


# ---------------------------------------------------------------- yardımcılar
def sayfa_getir(url: str) -> BeautifulSoup:
    # Site ara sıra yanıt vermiyor: 3 kez dene
    for deneme in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            break
        except requests.RequestException:
            if deneme == 2:
                raise
            time.sleep(20)
    r.encoding = r.apparent_encoding or "utf-8"
    return BeautifulSoup(r.text, "html.parser")


def temizle(metin: str) -> str:
    return re.sub(r"\s+", " ", metin).strip()


def duyurulari_cek(soup: BeautifulSoup) -> dict:
    """Sayfadaki tüm /duyuru/goster/<id>/ linklerini {id: {baslik, url}} olarak döner."""
    duyurular = {}
    for a in soup.find_all("a", href=True):
        m = re.search(r"/duyuru/goster/(\d+)", a["href"])
        if not m:
            continue
        did = m.group(1)
        baslik = temizle(a.get_text(" ")) or temizle(a.get("title") or "")
        if not baslik:
            # Link metni boşsa başlığı adresteki açıklamadan üret
            slug = a["href"].rstrip("/").split("/")[-1]
            if not slug.isdigit():
                baslik = slug.replace("-", " ").capitalize()
        url = urljoin(BASE, a["href"])
        # Aynı duyuruya birden çok link olabilir (resim, "devamı" vb.); en uzun başlığı tut.
        if did not in duyurular or len(baslik) > len(duyurular[did]["baslik"]):
            duyurular[did] = {"baslik": baslik or url, "url": url}
    return duyurular


def icerik_satirlari(soup: BeautifulSoup) -> list:
    """Sayfanın metnini satır satır çıkarır (menü, script vb. hariç).
    Tablo varsa her satırı tek satır olarak alır."""
    for etiket in soup(["script", "style", "noscript", "header", "footer", "nav", "form"]):
        etiket.decompose()
    govde = soup.body or soup
    satirlar = []
    for tr in govde.find_all("tr"):
        hucreler = [temizle(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
        hucreler = [h for h in hucreler if h]
        if hucreler:
            satirlar.append(" | ".join(hucreler))
        tr.decompose()
    for satir in govde.get_text("\n").split("\n"):
        satir = temizle(satir)
        if len(satir) >= 2:
            satirlar.append(satir)
    # sırayı koruyarak tekrarları at
    return list(dict.fromkeys(satirlar))


def anahtar(satir: str) -> str:
    """Karşılaştırma anahtarı: rakamlar yok sayılır, böylece 'Okunma: 532' -> 'Okunma: 533'
    gibi sayaç değişimleri yanlış alarm üretmez."""
    return re.sub(r"\d+", "#", satir.lower())


def ekleri_cek(soup: BeautifulSoup) -> dict:
    ekler = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        yol = href.split("?")[0].lower()
        if yol.endswith(EK_UZANTILARI) or "/dosya/" in yol or "download" in yol:
            ekler[urljoin(BASE, href)] = temizle(a.get_text(" ")) or href
    return ekler


def github_issue_ac(konu: str, govde: str) -> bool:
    """Depoda issue açar ve sahibini etiketler; GitHub bunu sahibine e-posta ile bildirir."""
    token = os.environ.get("GITHUB_TOKEN")
    depo = os.environ.get("GITHUB_REPOSITORY")
    sahip = os.environ.get("GITHUB_REPOSITORY_OWNER")
    if not (token and depo):
        return False
    etiket = f"@{sahip}\n\n" if sahip else ""
    r = requests.post(
        f"https://api.github.com/repos/{depo}/issues",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        json={"title": konu, "body": etiket + govde},
        timeout=30,
    )
    r.raise_for_status()
    print("Issue açıldı:", r.json().get("html_url"))
    return True


def pdf_satirlari(url: str) -> list:
    """PDF ekini indirip satırlarını çıkarır. Tablo varsa her tablo satırı tek satır olur."""
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    satirlar = []
    with pdfplumber.open(io.BytesIO(r.content)) as pdf:
        for sayfa in pdf.pages:
            tablolar = sayfa.extract_tables()
            if tablolar:
                for tablo in tablolar:
                    for satir in tablo:
                        hucreler = [temizle(h or "") for h in satir]
                        hucreler = [h for h in hucreler if h]
                        if hucreler:
                            satirlar.append(" | ".join(hucreler))
            else:
                for satir in (sayfa.extract_text() or "").split("\n"):
                    satir = temizle(satir)
                    if len(satir) >= 2:
                        satirlar.append(satir)
    return list(dict.fromkeys(satirlar))


def mail_gonder(konu: str, govde: str) -> None:
    kullanici = os.environ.get("SMTP_USER")
    sifre = os.environ.get("SMTP_PASS")
    alici = os.environ.get("MAIL_TO")
    if not (kullanici and sifre and alici):
        # SMTP ayarı yoksa: GitHub'da issue aç, GitHub sahibine mail atar.
        if github_issue_ac(konu, govde):
            return
        print("!! Bildirim gönderilemedi (SMTP de GitHub token da yok). İçerik:\n")
        print(konu + "\n" + govde)
        return
    msg = MIMEText(govde, "plain", "utf-8")
    msg["Subject"] = konu
    msg["From"] = kullanici
    msg["To"] = alici
    host = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 587)
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.starttls()
        s.login(kullanici, sifre)
        s.sendmail(kullanici, [x.strip() for x in alici.split(",")], msg.as_string())
    print("Mail gönderildi:", konu)


# ---------------------------------------------------------------- ana akış
def main() -> int:
    ilk_calisma = not STATE_FILE.exists()
    state = json.loads(STATE_FILE.read_text("utf-8")) if not ilk_calisma else {}
    state.setdefault("duyuru_idleri", [])
    state.setdefault("firma_url", FIRMA_URL_VARSAYILAN)
    state.setdefault("firma_satir_anahtarlari", [])
    state.setdefault("firma_ekleri", [])

    bolumler = []  # mail içeriği parçaları

    # 1) Duyuru listesi
    duyurular = duyurulari_cek(sayfa_getir(DUYURU_LISTE_URL))
    if not duyurular:
        raise RuntimeError("Duyuru listesinde hiç duyuru linki bulunamadı; site yapısı değişmiş olabilir.")
    print(f"Duyuru sayfasında {len(duyurular)} duyuru görüldü:")
    for i in sorted(duyurular, key=int, reverse=True):
        print(f"  {i}  {duyurular[i]['baslik'][:90]}")
    gorulen = set(state["duyuru_idleri"])
    yeni_duyurular = [(i, d) for i, d in duyurular.items() if i not in gorulen]
    yeni_duyurular.sort(key=lambda x: int(x[0]), reverse=True)

    if yeni_duyurular and not ilk_calisma:
        satirlar = [f"• {d['baslik']}\n  {d['url']}" for _, d in yeni_duyurular]
        bolumler.append("YENİ DUYURU(LAR):\n\n" + "\n\n".join(satirlar))

    # Yeni bir "firma başvuruları" duyurusu çıktıysa takibi ona taşı
    firma_url_degisti = False
    for _, d in ([] if ilk_calisma else yeni_duyurular):
        if FIRMA_DUYURU_DESENI.search(d["baslik"] + " " + d["url"]) and d["url"] != state["firma_url"]:
            state["firma_url"] = d["url"]
            firma_url_degisti = True
            break

    state["duyuru_idleri"] = sorted(gorulen | set(duyurular), key=int)

    # 2) Firma listesi duyurusu
    firma_soup = sayfa_getir(state["firma_url"])
    ekler = ekleri_cek(firma_soup)
    satirlar = icerik_satirlari(firma_soup)
    eski_anahtarlar = set(state["firma_satir_anahtarlari"])
    eski_ekler = set(state["firma_ekleri"])

    # PDF eklerinin içindeki satırlar (firma listesi genelde PDF olarak paylaşılıyor)
    pdf_hatasi = False
    for url in ekler:
        if url.split("?")[0].lower().endswith(".pdf"):
            try:
                satirlar += [s for s in pdf_satirlari(url) if s not in satirlar]
            except Exception as e:  # indirme/okuma hatasında eski kayıtları silme
                print("!! PDF okunamadı:", url, e)
                pdf_hatasi = True

    # PDF okuma özelliği sonradan eklendi: ilk seferde PDF içeriğini sessizce kaydet
    pdf_ilk_kez = not state.get("pdf_okuma")
    state["pdf_okuma"] = True

    if not ilk_calisma and not pdf_ilk_kez:
        yeni_satirlar = [s for s in satirlar if anahtar(s) not in eski_anahtarlar]
        yeni_ekler = {u: t for u, t in ekler.items() if u not in eski_ekler}
        if firma_url_degisti or yeni_satirlar or yeni_ekler:
            if firma_url_degisti:
                parca = "FİRMA TAKİBİ YENİ DUYURUYA GEÇTİ:\n" + state["firma_url"] + "\n"
            else:
                parca = "FİRMA LİSTESİNDE DEĞİŞİKLİK:\n" + state["firma_url"] + "\n"
            if yeni_satirlar:
                parca += "\nYeni eklenen firmalar / satırlar:\n" + "\n".join(f"• {s}" for s in yeni_satirlar)
            if yeni_ekler:
                parca += "\n\nYeni ek dosyalar:\n" + "\n".join(f"• {t}: {u}" for u, t in yeni_ekler.items())
            bolumler.append(parca)

    yeni_anahtarlar = {anahtar(s) for s in satirlar}
    if pdf_hatasi:
        yeni_anahtarlar |= eski_anahtarlar
    state["firma_satir_anahtarlari"] = sorted(yeni_anahtarlar)
    state["firma_ekleri"] = sorted(ekler)
    state["son_kontrol"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # 3) Bildirim
    if ilk_calisma:
        mail_gonder(
            "[SAÜ EM] Duyuru takibi başladı",
            f"Takip başladı. Şu an {len(duyurular)} duyuru ve firma sayfasında "
            f"{len(satirlar)} satır / {len(ekler)} ek görüldü.\n"
            f"Bundan sonra yeni bir şey çıkınca mail gelecek.\n\n"
            f"Duyurular: {DUYURU_LISTE_URL}\nFirma listesi: {state['firma_url']}",
        )
    elif bolumler:
        konu = "[SAÜ EM] "
        if yeni_duyurular:
            konu += f"{len(yeni_duyurular)} yeni duyuru"
            if len(bolumler) > 1 or firma_url_degisti:
                konu += " + firma listesi"
        else:
            konu += "Firma listesi güncellendi"
        mail_gonder(konu, "\n\n" + ("\n\n" + "-" * 40 + "\n\n").join(bolumler))
    else:
        print("Yeni bir şey yok.")

    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), "utf-8")
    return 0


HATA_ESIGI = 6  # bu kadar ardışık kontrol siteye ulaşamazsa çalıştırma "hatalı" görünür (GitHub mail atar)


def hata_sayaci(yeni_deger: int) -> None:
    if not STATE_FILE.exists():
        return
    state = json.loads(STATE_FILE.read_text("utf-8"))
    state["ust_uste_baglanti_hatasi"] = yeni_deger
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    try:
        kod = main()
    except requests.RequestException as e:
        onceki = 0
        if STATE_FILE.exists():
            onceki = json.loads(STATE_FILE.read_text("utf-8")).get("ust_uste_baglanti_hatasi", 0)
        sayi = onceki + 1
        hata_sayaci(sayi)
        print(f"!! Siteye ulaşılamadı ({sayi}. kez üst üste): {e}")
        # Kısa kesintilerde sessiz kal; uzun sürerse hata ver ki GitHub haber versin
        sys.exit(1 if sayi >= HATA_ESIGI else 0)
    hata_sayaci(0)
    sys.exit(kod)
