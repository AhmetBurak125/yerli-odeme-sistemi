import hashlib
import secrets
import time
import hmac
import math
import os
import sqlite3
from datetime import datetime
from supabase import create_client
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization

# ---------- Ayarlar (gizli bilgiler kodda tutulmaz) ----------

def ayar_oku(ad):
    # Önce ortam değişkenine, yoksa Streamlit secrets dosyasına bakılır
    deger = os.environ.get(ad)
    if deger:
        return deger
    try:
        import streamlit as st
        return st.secrets.get(ad)
    except Exception:
        return None

SUPABASE_URL = ayar_oku("SUPABASE_URL")
SUPABASE_KEY = ayar_oku("SUPABASE_KEY")
supabase = None
if SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as e:
        print("Supabase bağlantısı kurulamadı:", e)
else:
    print("Uyarı: SUPABASE_URL / SUPABASE_KEY ayarlı değil, bulut kaydı kapalı.")

DB_DOSYASI = "bakiye.db"
SEMA_SURUMU = 3  # Tablo yapısı değişince artırılır
EN_ESKI_KORUNAN_SURUM = 2  # Bu sürüm ve sonrası silinmeden güncellenir
IZINLI_KATEGORILER = ("ulasim", "burs", "vergi")
PBKDF2_TEKRAR = 600_000

# ---------- Hash zinciri ----------

def yeni_hash_uret(onceki_hash, islem_verisi):
    if not onceki_hash or not islem_verisi:
        raise ValueError("Önceki hash veya işlem verisi boş olamaz")
    birlesik = onceki_hash + islem_verisi
    return hashlib.sha256(birlesik.encode("utf-8")).hexdigest()

# ---------- Dijital imza (tek ve kalıcı sistem anahtarı) ----------

# Özel anahtar repoya girmez; IMZA_ANAHTAR_DOSYASI ile başka yer gösterilebilir
ANAHTAR_DOSYASI = os.environ.get("IMZA_ANAHTAR_DOSYASI", "imza_anahtari.pem")
ACIK_ANAHTAR_DOSYASI = os.environ.get("IMZA_ACIK_ANAHTAR_DOSYASI", "imza_acik_anahtar.pem")

def anahtar_uret():
    ozel_anahtar = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return ozel_anahtar, ozel_anahtar.public_key()

def sistem_anahtarlarini_yukle():
    # Dosya varsa yükle, yoksa bir kez üret ve kaydet
    if os.path.exists(ANAHTAR_DOSYASI):
        with open(ANAHTAR_DOSYASI, "rb") as f:
            ozel = serialization.load_pem_private_key(f.read(), password=None)
    else:
        ozel, _ = anahtar_uret()
        veri = ozel.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        with open(ANAHTAR_DOSYASI, "wb") as f:
            f.write(veri)
        try:
            os.chmod(ANAHTAR_DOSYASI, 0o600)  # Sadece sahibi okuyabilsin
        except OSError:
            pass
    acik = ozel.public_key()
    # Açık anahtar doğrulama için ayrıca saklanır
    acik_veri = acik.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    if not os.path.exists(ACIK_ANAHTAR_DOSYASI) or open(ACIK_ANAHTAR_DOSYASI, "rb").read() != acik_veri:
        with open(ACIK_ANAHTAR_DOSYASI, "wb") as f:
            f.write(acik_veri)
    return ozel, acik

SISTEM_OZEL_ANAHTAR, SISTEM_ACIK_ANAHTAR = sistem_anahtarlarini_yukle()

def imzala(ozel_anahtar, veri):
    imza = ozel_anahtar.sign(
        veri.encode("utf-8"),
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
        hashes.SHA256()
    )
    return imza.hex()

def imza_dogrula(acik_anahtar, veri, imza_hex):
    try:
        imza = bytes.fromhex(imza_hex)
        acik_anahtar.verify(
            imza,
            veri.encode("utf-8"),
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256()
        )
        return True
    except Exception:
        return False

# ---------- Veritabanı ----------

def _baglan():
    return sqlite3.connect(DB_DOSYASI, timeout=15)

def _eski_semayi_yedekle():
    # Eski yapıdaki bakiye.db varsa kenara alınır, yenisi temiz kurulur
    if not os.path.exists(DB_DOSYASI):
        return
    try:
        baglanti = sqlite3.connect(DB_DOSYASI)
        surum = baglanti.execute("PRAGMA user_version").fetchone()[0]
        baglanti.close()
    except sqlite3.DatabaseError:
        surum = -1
    if surum < EN_ESKI_KORUNAN_SURUM:
        yedek = DB_DOSYASI + ".eski-" + datetime.now().strftime("%Y%m%d%H%M%S")
        os.replace(DB_DOSYASI, yedek)
        print("Eski veritabanı yedeklendi:", yedek)

def tablolari_hazirla():
    _eski_semayi_yedekle()
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        # Bakiyeler artık kişiye özel (tc + tur)
        imlec.execute("""CREATE TABLE IF NOT EXISTS bakiyeler (
            tc TEXT, tur TEXT, miktar REAL, PRIMARY KEY (tc, tur))""")
        imlec.execute("""CREATE TABLE IF NOT EXISTS islem_zinciri (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            islem TEXT, onceki_hash TEXT, yeni_hash TEXT, tc TEXT, imza TEXT)""")
        imlec.execute("""CREATE TABLE IF NOT EXISTS kullanicilar (
            tc TEXT PRIMARY KEY, sifre TEXT, ad_soyad TEXT, yas INTEGER,
            ogrenci INTEGER, egitim TEXT, maas REAL, kira REAL,
            vergi_borcu REAL DEFAULT 0, baslatildi INTEGER DEFAULT 0)""")
        # Sistem kilidi burada saklanır, uygulama kapansa da kalır
        imlec.execute("""CREATE TABLE IF NOT EXISTS sistem_durumu (
            id INTEGER PRIMARY KEY CHECK (id = 1), kilitli INTEGER DEFAULT 0)""")
        imlec.execute("INSERT OR IGNORE INTO sistem_durumu (id, kilitli) VALUES (1, 0)")
        # Sürüm 2 veritabanına telefon sütunu eklenir, kullanıcılar korunur
        sutunlar = [s[1] for s in imlec.execute("PRAGMA table_info(kullanicilar)").fetchall()]
        if "telefon" not in sutunlar:
            imlec.execute("ALTER TABLE kullanicilar ADD COLUMN telefon TEXT")
        # Tek kullanımlık SMS kodları: kodun kendisi değil, hash'i saklanır
        imlec.execute("""CREATE TABLE IF NOT EXISTS sms_kodlari (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tc TEXT, telefon TEXT, amac TEXT, kod_hash TEXT,
            olusturma REAL, son_kullanma REAL,
            deneme INTEGER DEFAULT 0, kullanildi INTEGER DEFAULT 0)""")
        imlec.execute("""CREATE TABLE IF NOT EXISTS sms_kutusu (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telefon TEXT, gonderen TEXT, mesaj TEXT, zaman REAL, kod_id INTEGER)""")
        # Güvenlik olayları (kod veya şifre yazılmaz)
        imlec.execute("""CREATE TABLE IF NOT EXISTS guvenlik_kayitlari (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zaman TEXT, olay TEXT, tc TEXT, detay TEXT)""")
        imlec.execute(f"PRAGMA user_version = {SEMA_SURUMU}")
        baglanti.commit()
    finally:
        baglanti.close()

def _bakiyeleri_hazirla(imlec, tc):
    baslangic = [(tc, "ana_havuz", 0.0), (tc, "ulasim", 0.0), (tc, "burs", 0.0), (tc, "vergi", 0.0)]
    imlec.executemany("INSERT OR IGNORE INTO bakiyeler (tc, tur, miktar) VALUES (?, ?, ?)", baslangic)

# ---------- Bulut (Supabase) ----------

def bakiye_kaydet_bulut(tur, miktar, tc=""):
    if supabase is None:
        return
    try:
        supabase.table("bakiyeler").upsert({"tur": tur, "miktar": miktar}).execute()
        print(f"Buluta kaydedildi: {tur} = {miktar}")
    except Exception as e:
        print("Bulut hatası:", e)

def islem_kaydet_bulut(islem, onceki_hash, yeni_hash, tc, imza=None):
    if supabase is None:
        return
    try:
        supabase.table("islem_zinciri").insert({
            "islem": islem, "onceki_hash": onceki_hash,
            "yeni_hash": yeni_hash, "tc": tc, "imza": imza
        }).execute()
        print("İşlem buluta kaydedildi")
    except Exception as e:
        print("İşlem bulut hatası:", e)

# ---------- Yardımcılar ----------

def miktar_gecerli_mi(miktar):
    # Sayı olmalı, sonlu olmalı (NaN ve sonsuz değil) ve sıfırdan büyük olmalı
    try:
        miktar = float(miktar)
    except (TypeError, ValueError):
        return False
    return math.isfinite(miktar) and miktar > 0

def _zincire_ekle(imlec, islem_metni, tc):
    # Son hash'i al, yeni hash üret ve sistem anahtarıyla imzala
    imlec.execute("SELECT yeni_hash FROM islem_zinciri ORDER BY id DESC LIMIT 1")
    son = imlec.fetchone()
    onceki = son[0] if son and son[0] else "0"
    yeni = yeni_hash_uret(onceki, islem_metni)
    imza = imzala(SISTEM_OZEL_ANAHTAR, yeni)
    imlec.execute("""INSERT INTO islem_zinciri (islem, onceki_hash, yeni_hash, tc, imza)
        VALUES (?, ?, ?, ?, ?)""", (islem_metni, onceki, yeni, str(tc), imza))
    return onceki, yeni, imza

def _bakiye_oku(imlec, tc, tur):
    imlec.execute("SELECT miktar FROM bakiyeler WHERE tc = ? AND tur = ?", (str(tc), tur))
    satir = imlec.fetchone()
    return satir[0] if satir else None

# ---------- Sistem kilidi ----------

def sistem_kilitli_mi():
    baglanti = _baglan()
    try:
        satir = baglanti.execute("SELECT kilitli FROM sistem_durumu WHERE id = 1").fetchone()
        return bool(satir and satir[0])
    finally:
        baglanti.close()

def _kilit_yaz(deger):
    baglanti = _baglan()
    try:
        baglanti.execute("UPDATE sistem_durumu SET kilitli = ? WHERE id = 1", (1 if deger else 0,))
        baglanti.commit()
    finally:
        baglanti.close()

def zinciri_kontrol_et_ve_kilitle():
    # Zincir bozuksa sistem kalıcı olarak kilitlenir. Kilitliyse de işlem yapılamaz.
    if not zinciri_dogrula(sessiz=True):
        _kilit_yaz(True)
        return False
    return not sistem_kilitli_mi()

def sistem_kilidini_ac():
    # Yönetici kilidi açar, ama yalnızca zincir yeniden sağlamsa
    if zinciri_dogrula(sessiz=True):
        _kilit_yaz(False)
        return True
    return False

# ---------- Para işlemleri ----------

def ana_havuzdan_ode(kurum, miktar, tc=""):
    if not zinciri_kontrol_et_ve_kilitle():
        return False  # Sistem kilitli veya zincir bozuk
    if not miktar_gecerli_mi(miktar):
        return False
    miktar = float(miktar)
    tc = str(tc)
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        baglanti.execute("BEGIN IMMEDIATE")  # Aynı anda yazmaları sıraya koyar
        _bakiyeleri_hazirla(imlec, tc)
        ana = _bakiye_oku(imlec, tc, "ana_havuz")
        if ana is None or ana < miktar:
            baglanti.rollback()
            return False
        imlec.execute("UPDATE bakiyeler SET miktar = miktar - ? WHERE tc = ? AND tur = 'ana_havuz'", (miktar, tc))
        tarih = datetime.now().strftime("%d.%m.%Y")
        islem_metni = f"{kurum}|{miktar}|odeme|{tarih}"
        onceki, yeni, imza = _zincire_ekle(imlec, islem_metni, tc)
        yeni_ana = _bakiye_oku(imlec, tc, "ana_havuz")
        baglanti.commit()
    except Exception as e:
        baglanti.rollback()
        print("Ödeme hatası:", e)
        return False
    finally:
        baglanti.close()
    bakiye_kaydet_bulut("ana_havuz", yeni_ana, tc)
    islem_kaydet_bulut(islem_metni, onceki, yeni, tc, imza)
    return True

def havuzdan_kategoriye_aktar(kategori, miktar, tc=""):
    if not zinciri_kontrol_et_ve_kilitle():
        return False  # Sistem kilitli veya zincir bozuk
    if not miktar_gecerli_mi(miktar):
        return False
    if kategori not in IZINLI_KATEGORILER:
        return False
    miktar = float(miktar)
    tc = str(tc)
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        baglanti.execute("BEGIN IMMEDIATE")
        _bakiyeleri_hazirla(imlec, tc)
        ana = _bakiye_oku(imlec, tc, "ana_havuz")
        if ana is None or ana < miktar:
            baglanti.rollback()
            return False
        imlec.execute("UPDATE bakiyeler SET miktar = miktar - ? WHERE tc = ? AND tur = 'ana_havuz'", (miktar, tc))
        imlec.execute("UPDATE bakiyeler SET miktar = miktar + ? WHERE tc = ? AND tur = ?", (miktar, tc, kategori))
        tarih = datetime.now().strftime("%d.%m.%Y")
        islem_metni = f"{kategori}|{miktar}|aktarim|{tarih}"
        onceki, yeni, imza = _zincire_ekle(imlec, islem_metni, tc)
        # Buluta işlem tutarı değil, güncel toplam bakiyeler gönderilir
        yeni_ana = _bakiye_oku(imlec, tc, "ana_havuz")
        yeni_kategori = _bakiye_oku(imlec, tc, kategori)
        baglanti.commit()
    except Exception as e:
        baglanti.rollback()
        print("Aktarma hatası:", e)
        return False
    finally:
        baglanti.close()
    bakiye_kaydet_bulut("ana_havuz", yeni_ana, tc)
    bakiye_kaydet_bulut(kategori, yeni_kategori, tc)
    islem_kaydet_bulut(islem_metni, onceki, yeni, tc, imza)
    return True

def gelir_kaydet(tur, miktar, tc):
    if not zinciri_kontrol_et_ve_kilitle():
        return False  # Sistem kilitli veya zincir bozuk
    if not miktar_gecerli_mi(miktar):
        return False
    miktar = float(miktar)
    tc = str(tc)
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        # Yazma kilidi en başta alınır, böylece zincir çatallanmaz
        baglanti.execute("BEGIN IMMEDIATE")
        _bakiyeleri_hazirla(imlec, tc)
        tarih = datetime.now().strftime("%d.%m.%Y")
        islem = f"{tur}|{miktar}|gelir|{tarih}"
        onceki, yeni_hash, imza = _zincire_ekle(imlec, islem, tc)
        imlec.execute("UPDATE bakiyeler SET miktar = miktar + ? WHERE tc = ? AND tur = 'ana_havuz'", (miktar, tc))
        # Buluta gelir tutarı değil, güncel toplam bakiye gönderilir
        yeni_ana = _bakiye_oku(imlec, tc, "ana_havuz")
        baglanti.commit()
    except Exception as e:
        baglanti.rollback()
        print("Gelir hatası:", e)
        return False
    finally:
        baglanti.close()
    bakiye_kaydet_bulut("ana_havuz", yeni_ana, tc)
    islem_kaydet_bulut(islem, onceki, yeni_hash, tc, imza)
    return True

def zinciri_dogrula(sessiz=False):
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        imlec.execute("SELECT islem, onceki_hash, yeni_hash, imza FROM islem_zinciri ORDER BY id")
        kayitlar = imlec.fetchall()
    finally:
        baglanti.close()
    onceki = "0"
    for islem, kayitli_onceki, kayitli_yeni, imza in kayitlar:
        try:
            hesaplanan = yeni_hash_uret(onceki, islem)
        except (ValueError, TypeError):
            # Bozuk veya boş kayıt: çökmek yerine "bozulmuş" denir
            if not sessiz:
                print(f"HATA: bozuk kayıt ({islem})")
            return False
        if hesaplanan != kayitli_yeni or onceki != kayitli_onceki:
            if not sessiz:
                print(f"HATA: {islem}")
            return False
        # İmza sistemin açık anahtarıyla kontrol edilir
        if not imza or not imza_dogrula(SISTEM_ACIK_ANAHTAR, kayitli_yeni, imza):
            if not sessiz:
                print(f"HATA: imza geçersiz ({islem})")
            return False
        if not sessiz:
            print(f"TAMAM: {islem}")
        onceki = hesaplanan
    if not sessiz:
        print("\nZincir tamamen sağlam.")
    return True

def bakiyeleri_getir(tc=None):
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        if tc is None:
            imlec.execute("SELECT tur, SUM(miktar) FROM bakiyeler GROUP BY tur")
        else:
            imlec.execute("SELECT tur, miktar FROM bakiyeler WHERE tc = ?", (str(tc),))
        return dict(imlec.fetchall())
    finally:
        baglanti.close()

# ---------- Kullanıcı başlangıcı ve vergi borcu ----------

def kullaniciyi_baslat(tc, profil):
    # Her kullanıcı için yalnızca bir kez çalışır (baslatildi bayrağı veritabanında)
    tc = str(tc)
    baglanti = _baglan()
    try:
        satir = baglanti.execute("SELECT baslatildi FROM kullanicilar WHERE tc = ?", (tc,)).fetchone()
        if satir is None or satir[0]:
            return False
    finally:
        baglanti.close()
    maas = float(profil.get("maas", 0) or 0)
    burs = float(profil.get("burs", 0) or 0)
    if maas > 0:
        gelir_kaydet("maas", maas, tc)
    if burs > 0:
        gelir_kaydet("burs", burs, tc)
    baglanti = _baglan()
    try:
        _bakiyeleri_hazirla(baglanti.cursor(), tc)
        if burs > 0:
            baglanti.execute("UPDATE bakiyeler SET miktar = ? WHERE tc = ? AND tur = 'burs'", (burs, tc))
        baglanti.execute("UPDATE kullanicilar SET baslatildi = 1, vergi_borcu = ? WHERE tc = ?",
                         (float(profil.get("vergi_borcu", 0) or 0), tc))
        baglanti.commit()
    finally:
        baglanti.close()
    return True

def vergi_borcu_getir(tc):
    baglanti = _baglan()
    try:
        satir = baglanti.execute("SELECT vergi_borcu FROM kullanicilar WHERE tc = ?", (str(tc),)).fetchone()
        return satir[0] if satir and satir[0] is not None else 0
    finally:
        baglanti.close()

def vergi_ode(tc, miktar):
    # Ödeme ve borç düşme tek yerde yapılır, borç veritabanında saklanır
    if not miktar_gecerli_mi(miktar):
        return False, "Geçerli bir tutar girin."
    miktar = float(miktar)
    borc = vergi_borcu_getir(tc)
    if borc <= 0:
        return False, "Vergi borcunuz yok."
    if miktar > borc:
        return False, "Ödenecek tutar borçtan fazla olamaz."
    if not ana_havuzdan_ode("vergi", miktar, tc):
        return False, "Yetersiz bakiye."
    baglanti = _baglan()
    try:
        baglanti.execute("UPDATE kullanicilar SET vergi_borcu = vergi_borcu - ? WHERE tc = ?", (miktar, str(tc)))
        baglanti.commit()
    finally:
        baglanti.close()
    return True, f"Ödeme başarılı! Kalan borç: {borc - miktar:,.0f} ₺"

# ---------- Şifreler ----------

SIFRE_KURALI_MESAJI = "Şifre en az 8 karakter olmalı; en az bir büyük harf, bir küçük harf ve bir rakam içermeli."

def sifre_kurali_kontrol(sifre):
    # En az 8 karakter, en az bir büyük harf, bir küçük harf ve bir rakam
    if not isinstance(sifre, str) or len(sifre) < 8:
        return False
    buyuk_var = any(k.isupper() for k in sifre)
    kucuk_var = any(k.islower() for k in sifre)
    rakam_var = any(k.isdigit() for k in sifre)
    return buyuk_var and kucuk_var and rakam_var

def sifre_hashle(sifre, tuz=None):
    # Her kullanıcı için rastgele 16 baytlık tuz, yavaş PBKDF2 ile hash
    if tuz is None:
        tuz = os.urandom(16)
    ozet = hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), tuz, PBKDF2_TEKRAR)
    return tuz.hex() + "$" + ozet.hex()

def sifre_dogru_mu(sifre, kayitli):
    # Eski tuzsuz SHA-256 kayıtlarında "$" yoktur; bunlar kabul edilmez
    if not kayitli or "$" not in kayitli:
        return False
    try:
        tuz_hex, ozet_hex = kayitli.split("$", 1)
        yeni = sifre_hashle(sifre, bytes.fromhex(tuz_hex)).split("$", 1)[1]
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(yeni, ozet_hex)

def kullanici_var_mi(tc):
    baglanti = _baglan()
    try:
        return baglanti.execute("SELECT 1 FROM kullanicilar WHERE tc = ?", (str(tc),)).fetchone() is not None
    finally:
        baglanti.close()

def kullanici_kaydet(tc, sifre, profil, telefon=None):
    # Dönüş: "ok", "zayif_sifre", "kayitli", "telefon_gecersiz" veya "telefon_kayitli"
    if not sifre_kurali_kontrol(sifre):
        return "zayif_sifre"
    tc = str(tc)
    normal_telefon = None
    if telefon:
        normal_telefon = telefon_normalize(telefon)
        if normal_telefon is None:
            return "telefon_gecersiz"
    baglanti = _baglan()
    imlec = baglanti.cursor()
    try:
        eski = imlec.execute("SELECT sifre FROM kullanicilar WHERE tc = ?", (tc,)).fetchone()
        if normal_telefon and imlec.execute("SELECT 1 FROM kullanicilar WHERE telefon = ? AND tc != ?",
                                            (normal_telefon, tc)).fetchone():
            return "telefon_kayitli"
        degerler = (sifre_hashle(sifre), profil.get("ad_soyad", ""), profil.get("yas", 0),
                    1 if profil.get("ogrenci") else 0, profil.get("egitim", ""),
                    profil.get("maas", 0), profil.get("kira", 0))
        if eski is not None:
            if eski[0] and "$" in eski[0]:
                return "kayitli"  # Aynı TC ile ikinci kayıt yapılamaz
            # Eski SHA-256 kaydı: yeni güvenli şifreyle güncellenir
            imlec.execute("""UPDATE kullanicilar SET sifre = ?, ad_soyad = ?, yas = ?, ogrenci = ?,
                egitim = ?, maas = ?, kira = ?, telefon = COALESCE(?, telefon) WHERE tc = ?""",
                degerler + (normal_telefon, tc))
        else:
            # Düz INSERT: var olan kaydın üzerine yazmaz
            imlec.execute("""INSERT INTO kullanicilar
                (tc, sifre, ad_soyad, yas, ogrenci, egitim, maas, kira, telefon)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", (tc,) + degerler + (normal_telefon,))
        baglanti.commit()
        return "ok"
    except sqlite3.IntegrityError:
        return "kayitli"
    finally:
        baglanti.close()

def kullanici_giris(tc, sifre):
    baglanti = _baglan()
    try:
        satir = baglanti.execute("SELECT sifre FROM kullanicilar WHERE tc = ?", (str(tc),)).fetchone()
    finally:
        baglanti.close()
    if satir is None:
        guvenlik_kaydet("sifre_giris_basarisiz")
        return False
    dogru = sifre_dogru_mu(sifre, satir[0])
    guvenlik_kaydet("sifre_giris_basarili" if dogru else "sifre_giris_basarisiz", tc)
    return dogru

def eski_sifre_kaydi_mi(tc):
    # Eski tuzsuz SHA-256 kaydı mı? Arayüz kullanıcıya yeniden kayıt önerir
    baglanti = _baglan()
    try:
        satir = baglanti.execute("SELECT sifre FROM kullanicilar WHERE tc = ?", (str(tc),)).fetchone()
    finally:
        baglanti.close()
    return satir is not None and (not satir[0] or "$" not in satir[0])

# ---------- Telefon ----------

def telefon_normalize(telefon):
    # 05XXXXXXXXX veya +905XXXXXXXXX kabul edilir, 05XXXXXXXXX olarak saklanır
    if not isinstance(telefon, str):
        return None
    t = telefon.strip().replace(" ", "").replace("-", "")
    if t.startswith("+90"):
        t = "0" + t[3:]
    if len(t) == 11 and t.startswith("05") and t.isascii() and t.isdigit():
        return t
    return None

def telefon_getir(tc):
    baglanti = _baglan()
    try:
        satir = baglanti.execute("SELECT telefon FROM kullanicilar WHERE tc = ?", (str(tc),)).fetchone()
        return satir[0] if satir and satir[0] else None
    finally:
        baglanti.close()

def telefon_kaydet(tc, telefon):
    # Telefonu olmayan eski kullanıcı giriş yaptıktan sonra numarasını ekler
    normal = telefon_normalize(telefon)
    if normal is None:
        return "telefon_gecersiz"
    baglanti = _baglan()
    try:
        if baglanti.execute("SELECT 1 FROM kullanicilar WHERE telefon = ? AND tc != ?", (normal, str(tc))).fetchone():
            return "telefon_kayitli"
        baglanti.execute("UPDATE kullanicilar SET telefon = ? WHERE tc = ?", (normal, str(tc)))
        baglanti.execute("UPDATE sms_kodlari SET kullanildi = 1 WHERE tc = ?", (str(tc),))
        baglanti.commit()
    finally:
        baglanti.close()
    guvenlik_kaydet("telefon_kaydedildi", tc)
    return "ok"

# ---------- Güvenlik kayıtları ----------

def guvenlik_kaydet(olay, tc="", detay=""):
    baglanti = _baglan()
    try:
        baglanti.execute("INSERT INTO guvenlik_kayitlari (zaman, olay, tc, detay) VALUES (?, ?, ?, ?)",
                         (datetime.now().strftime("%d.%m.%Y %H:%M:%S"), olay, str(tc), detay))
        baglanti.commit()
    finally:
        baglanti.close()

# ---------- Tek kullanımlık SMS kodları ----------

KOD_SURESI = 5 * 60          # Kod 5 dakika geçerli
KOD_DENEME_SINIRI = 3        # Bir kod için en fazla 3 yanlış deneme
TEKRAR_BEKLEME = 60          # Yeni kod için 60 saniye bekleme
SAATLIK_KOD_SINIRI = 5       # Bir telefona saatte en fazla 5 kod
GENEL_KOD_MESAJI = "Bilgiler doğruysa kayıtlı telefonunuza 6 haneli bir kod gönderildi."

def _kod_hashle(kod, tuz):
    return hashlib.pbkdf2_hmac("sha256", kod.encode("utf-8"), tuz, 100_000).hex()

def _kullanici_bul(kimlik):
    # TC veya telefon ile kullanıcıyı bulur, (tc, telefon) döner
    kimlik = str(kimlik).strip()
    telefon = telefon_normalize(kimlik)
    baglanti = _baglan()
    try:
        if telefon:
            satir = baglanti.execute("SELECT tc, telefon FROM kullanicilar WHERE telefon = ?", (telefon,)).fetchone()
        else:
            satir = baglanti.execute("SELECT tc, telefon FROM kullanicilar WHERE tc = ?", (kimlik,)).fetchone()
        return satir
    finally:
        baglanti.close()

def sms_kodu_iste(kimlik, amac, telefon_kontrol=None):
    """Kod üretir ve kayıtlı telefona gönderir.
    amac: "giris" veya "sifre". Şifre sıfırlamada telefon_kontrol kayıtlı telefonla eşleşmeli.
    Dönüş: (durum, mesaj). Durum "gonderildi", "bekle" veya "sinir".
    Kullanıcı bulunamasa da aynı genel mesaj döner."""
    import sms
    simdi = time.time()
    kullanici = _kullanici_bul(kimlik)
    if kullanici is None or not kullanici[1]:
        guvenlik_kaydet("kod_istenmedi", "", amac + ": kullanıcı veya telefon yok")
        return "gonderildi", GENEL_KOD_MESAJI
    tc, telefon = kullanici
    if telefon_kontrol is not None and telefon_normalize(telefon_kontrol) != telefon:
        guvenlik_kaydet("kod_istenmedi", tc, amac + ": telefon eşleşmedi")
        return "gonderildi", GENEL_KOD_MESAJI

    baglanti = _baglan()
    try:
        baglanti.execute("BEGIN IMMEDIATE")
        son = baglanti.execute("SELECT MAX(olusturma) FROM sms_kodlari WHERE telefon = ?", (telefon,)).fetchone()[0]
        if son and simdi - son < TEKRAR_BEKLEME:
            kalan = int(TEKRAR_BEKLEME - (simdi - son)) + 1
            return "bekle", f"Yeni kod için {kalan} saniye bekleyin."
        saatlik = baglanti.execute("SELECT COUNT(*) FROM sms_kodlari WHERE telefon = ? AND olusturma > ?",
                                   (telefon, simdi - 3600)).fetchone()[0]
        if saatlik >= SAATLIK_KOD_SINIRI:
            baglanti.rollback()  # Kayıt yazmadan önce kilit bırakılır
            guvenlik_kaydet("kod_siniri", tc, amac)
            return "sinir", "Bu telefon için saatlik kod sınırına ulaşıldı. Lütfen daha sonra deneyin."
        # Aynı amaçlı eski kodlar geçersiz olur
        baglanti.execute("UPDATE sms_kodlari SET kullanildi = 1 WHERE tc = ? AND amac = ? AND kullanildi = 0", (tc, amac))
        kod = f"{secrets.randbelow(1_000_000):06d}"
        tuz = secrets.token_bytes(16)
        kayit = baglanti.execute("""INSERT INTO sms_kodlari (tc, telefon, amac, kod_hash, olusturma, son_kullanma)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (tc, telefon, amac, tuz.hex() + "$" + _kod_hashle(kod, tuz), simdi, simdi + KOD_SURESI))
        kod_id = kayit.lastrowid
        baglanti.commit()
    finally:
        baglanti.close()

    if amac == "giris":
        metin = f"Yerli Ödeme Sistemi giriş kodunuz: {kod}. Kod 5 dakika geçerlidir."
    else:
        metin = f"Yerli Ödeme Sistemi şifre sıfırlama kodunuz: {kod}. Kod 5 dakika geçerlidir."
    if sms.sms_gonder(telefon, metin, kod_id):
        guvenlik_kaydet("kod_gonderildi", tc, amac)
    else:
        guvenlik_kaydet("kod_gonderilemedi", tc, amac)
    return "gonderildi", GENEL_KOD_MESAJI

def sms_kodu_dogrula(kimlik, kod, amac):
    # Dönüş: (tc veya None, mesaj)
    kullanici = _kullanici_bul(kimlik)
    hatali = (None, "Kod hatalı veya süresi dolmuş.")
    if kullanici is None:
        return hatali
    tc = kullanici[0]
    baglanti = _baglan()
    try:
        baglanti.execute("BEGIN IMMEDIATE")  # Aynı kod iki kez kullanılamasın
        satir = baglanti.execute("""SELECT id, kod_hash, son_kullanma, deneme FROM sms_kodlari
            WHERE tc = ? AND amac = ? AND kullanildi = 0 ORDER BY id DESC LIMIT 1""", (tc, amac)).fetchone()
        if satir is None:
            return hatali
        kod_id, kayitli, son_kullanma, deneme = satir
        if time.time() > son_kullanma or deneme >= KOD_DENEME_SINIRI:
            # 2: süresi dolmuş veya iptal edilmiş kod
            baglanti.execute("UPDATE sms_kodlari SET kullanildi = 2 WHERE id = ?", (kod_id,))
            baglanti.commit()
            guvenlik_kaydet("kod_gecersiz", tc, amac + ": süresi dolmuş veya deneme sınırı")
            return hatali
        tuz_hex, ozet = kayitli.split("$", 1)
        girilen = _kod_hashle(str(kod).strip(), bytes.fromhex(tuz_hex))
        if not hmac.compare_digest(girilen, ozet):
            deneme += 1
            bitti = 1 if deneme >= KOD_DENEME_SINIRI else 0
            baglanti.execute("UPDATE sms_kodlari SET deneme = ?, kullanildi = ? WHERE id = ?", (deneme, bitti, kod_id))
            baglanti.commit()
            guvenlik_kaydet("kod_yanlis", tc, amac)
            if bitti:
                return None, "Çok fazla yanlış deneme. Lütfen yeni kod isteyin."
            return None, f"Kod hatalı. Kalan deneme hakkı: {KOD_DENEME_SINIRI - deneme}"
        # Doğru kod tek kullanımlıktır
        baglanti.execute("UPDATE sms_kodlari SET kullanildi = 1 WHERE id = ?", (kod_id,))
        baglanti.commit()
        guvenlik_kaydet("kod_dogru", tc, amac)
        return tc, "Kod doğrulandı."
    finally:
        baglanti.close()

def sifre_sifirla(tc, yeni_sifre, yeni_sifre2):
    # Kod doğrulandıktan sonra yeni şifre kaydedilir
    if yeni_sifre != yeni_sifre2:
        return False, "Şifreler eşleşmiyor."
    if not sifre_kurali_kontrol(yeni_sifre):
        return False, SIFRE_KURALI_MESAJI
    baglanti = _baglan()
    try:
        baglanti.execute("UPDATE kullanicilar SET sifre = ? WHERE tc = ?", (sifre_hashle(yeni_sifre), str(tc)))
        # Kullanıcının tüm kodları geçersiz olur
        baglanti.execute("UPDATE sms_kodlari SET kullanildi = 1 WHERE tc = ?", (str(tc),))
        baglanti.commit()
    finally:
        baglanti.close()
    guvenlik_kaydet("sifre_sifirlandi", tc)
    return True, "Şifreniz değiştirildi. Yeni şifrenizle giriş yapabilirsiniz."

def sms_ile_sifre_sifirla(tc, telefon, kod, yeni_sifre, yeni_sifre2):
    # TC, kayıtlı telefon ve kod birlikte kontrol edilir
    if yeni_sifre != yeni_sifre2:
        return False, "Şifreler eşleşmiyor."
    # Yeni şifre kurala uymuyorsa kod harcanmaz
    if not sifre_kurali_kontrol(yeni_sifre):
        return False, SIFRE_KURALI_MESAJI
    normal = telefon_normalize(telefon)
    if normal is None or telefon_getir(tc) != normal:
        return False, "Bilgiler hatalı veya kodun süresi dolmuş."
    dogrulanan, mesaj = sms_kodu_dogrula(tc, kod, "sifre")
    if dogrulanan is None:
        return False, "Bilgiler hatalı veya kodun süresi dolmuş."
    return sifre_sifirla(dogrulanan, yeni_sifre, yeni_sifre2)
