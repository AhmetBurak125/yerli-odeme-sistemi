"""SMS gönderimi.

Varsayılan mod "simulasyon": SMS gerçekten gönderilmez, simüle edilmiş SMS
kutusuna yazılır ve arayüzde gösterilir. Gerçek sağlayıcı (Netgsm veya Twilio)
yalnızca SMS_PROVIDER ve gerekli bilgiler ayarlıysa kullanılır.
"""
import base64
import threading
import urllib.parse
import urllib.request
from datetime import datetime

# Simüle edilmiş SMS kutusu (uygulama yeniden başlayınca boşalır)
SIMULE_KUTU = []
# Her kullanıcı oturumu yalnızca kendi istediği simüle mesajı görür
_oturum = threading.local()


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


def _simulasyon_gonder(telefon, mesaj):
    kayit = {
        "telefon": telefon,
        "mesaj": mesaj,
        "zaman": datetime.now().strftime("%H:%M:%S"),
    }
    SIMULE_KUTU.append(kayit)
    _oturum.mesaj = kayit
    del SIMULE_KUTU[:-20]  # Son 20 mesaj tutulur
    print(f"[SMS simülasyon] {telefon_gizle(telefon)} numarasına mesaj hazırlandı")
    return True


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


def sms_gonder(telefon, mesaj):
    saglayici = aktif_saglayici()
    try:
        if saglayici == "netgsm":
            return _netgsm_gonder(telefon, mesaj)
        if saglayici == "twilio":
            return _twilio_gonder(telefon, mesaj)
        return _simulasyon_gonder(telefon, mesaj)
    except Exception as e:
        # Hata mesajında şifre olabileceği için yalnızca hata türü yazılır
        print("SMS gönderilemedi:", type(e).__name__)
        return False

def simule_mesaji_al():
    # Bu oturumun son istediği simüle mesajı verir ve temizler
    kayit = getattr(_oturum, "mesaj", None)
    _oturum.mesaj = None
    return kayit
