"""SMS gönderimi.

Varsayılan mod "simulasyon": SMS gerçekten gönderilmez, simüle edilmiş SMS
kutusuna (sms_kutusu tablosu) yazılır ve Telefon sayfasında gösterilir. Gerçek sağlayıcı (Netgsm veya Twilio)
yalnızca SMS_PROVIDER ve gerekli bilgiler ayarlıysa kullanılır.
"""
import base64
import math
import sqlite3
import time
import urllib.parse
import urllib.request

SAKLAMA_SURESI = 24 * 60 * 60  # Simüle mesajlar 24 saat sonra silinir


def _ayar(ad):
    # Ayarları çekirdekteki gibi ortam değişkeninden veya st.secrets içinden okur
    import t2204_cekirdek
    return t2204_cekirdek.ayar_oku(ad)


def aktif_saglayici():
    # Bilgiler eksikse her zaman simülasyona dönülür
    secim = (_ayar("SMS_PROVIDER") or "simulasyon").strip().lower()
    if secim == "netgsm" and _ayar("NETGSM_KULLANICI") and _ayar("NETGSM_SIFRE") and _ayar("NETGSM_BASLIK"):
        return "netgsm"
    if secim == "twilio" and _ayar("TWILIO_ACCOUNT_SID") and _ayar("TWILIO_AUTH_TOKEN") and _ayar("TWILIO_NUMARA"):
        return "twilio"
    return "simulasyon"


def telefon_gizle(telefon):
    # Loglarda numaranın tamamı görünmesin: 0532*****67
    if not telefon or len(telefon) < 6:
        return "***"
    return telefon[:4] + "*****" + telefon[-2:]


def _kutu_baglantisi():
    import t2204_cekirdek as cekirdek
    baglanti = sqlite3.connect(cekirdek.DB_DOSYASI, timeout=15)
    baglanti.execute("""CREATE TABLE IF NOT EXISTS sms_kutusu (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telefon TEXT, gonderen TEXT, mesaj TEXT, zaman REAL, kod_id INTEGER)""")
    baglanti.execute("DELETE FROM sms_kutusu WHERE zaman < ?", (time.time() - SAKLAMA_SURESI,))
    baglanti.commit()
    return baglanti


def _simulasyon_gonder(telefon, mesaj, kod_id=None):
    # Gerçek telefon yerine simüle gelen kutusuna yazılır
    baglanti = _kutu_baglantisi()
    try:
        baglanti.execute("""INSERT INTO sms_kutusu (telefon, gonderen, mesaj, zaman, kod_id)
            VALUES (?, ?, ?, ?, ?)""", (telefon, "Yerli Ödeme", mesaj, time.time(), kod_id))
        baglanti.commit()
    finally:
        baglanti.close()
    print(f"[SMS simülasyon] {telefon} numarasına: {mesaj}", flush=True)
    return True


def simule_mesajlari_getir(telefon):
    # Bir numaranın simüle mesajlarını yeniden eskiye döndürür
    if aktif_saglayici() != "simulasyon":
        return []
    import t2204_cekirdek as cekirdek
    normal = cekirdek.telefon_normalize(telefon)
    if normal is None:
        return []
    baglanti = _kutu_baglantisi()
    try:
        satirlar = baglanti.execute("""SELECT k.gonderen, k.mesaj, k.zaman,
                s.son_kullanma, s.kullanildi, s.deneme
            FROM sms_kutusu k LEFT JOIN sms_kodlari s ON s.id = k.kod_id
            WHERE k.telefon = ? ORDER BY k.id DESC""", (normal,)).fetchall()
    finally:
        baglanti.close()

    mesajlar = []
    simdi = time.time()
    for gonderen, mesaj, zaman, son_kullanma, kullanildi, deneme in satirlar:
        if son_kullanma is None:
            durum = ""
        elif deneme >= cekirdek.KOD_DENEME_SINIRI:
            durum = "iptal edildi"
        elif kullanildi == 1:
            durum = "kullanıldı"
        elif kullanildi == 2 or simdi > son_kullanma:
            durum = "süresi doldu"
        else:
            durum = f"{max(1, math.ceil((son_kullanma - simdi) / 60))} dk geçerli"
        mesajlar.append({"gonderen": gonderen, "mesaj": mesaj, "zaman": zaman, "durum": durum})
    return mesajlar


def _istek_gonder(url, veri, basliklar):
    istek = urllib.request.Request(url, data=urllib.parse.urlencode(veri).encode("utf-8"), headers=basliklar)
    with urllib.request.urlopen(istek, timeout=10) as cevap:
        return cevap.status, cevap.read().decode("utf-8", "replace")


def _netgsm_gonder(telefon, mesaj):
    # Netgsm HTTP GET/POST API (hazır, kullanılmıyor)
    veri = {
        "usercode": _ayar("NETGSM_KULLANICI"),
        "password": _ayar("NETGSM_SIFRE"),
        "gsmno": telefon.lstrip("0"),
        "message": mesaj,
        "msgheader": _ayar("NETGSM_BASLIK"),
        "dil": "TR",
    }
    durum, cevap = _istek_gonder("https://api.netgsm.com.tr/sms/send/get", veri, {})
    return durum == 200 and cevap.strip().startswith(("00", "01", "02"))


def _twilio_gonder(telefon, mesaj):
    # Twilio REST API (hazır, kullanılmıyor)
    sid = _ayar("TWILIO_ACCOUNT_SID")
    token = _ayar("TWILIO_AUTH_TOKEN")
    veri = {"To": "+9" + telefon, "From": _ayar("TWILIO_NUMARA"), "Body": mesaj}
    kimlik = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
    durum, _ = _istek_gonder(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        veri, {"Authorization": "Basic " + kimlik},
    )
    return durum in (200, 201)


def sms_gonder(telefon, mesaj, kod_id=None):
    saglayici = aktif_saglayici()
    try:
        if saglayici == "netgsm":
            return _netgsm_gonder(telefon, mesaj)
        if saglayici == "twilio":
            return _twilio_gonder(telefon, mesaj)
        return _simulasyon_gonder(telefon, mesaj, kod_id)
    except Exception as e:
        # Hata mesajında şifre olabileceği için yalnızca hata türü yazılır
        print("SMS gönderilemedi:", type(e).__name__)
        return False

