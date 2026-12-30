import hashlib
import sqlite3
from datetime import datetime
from supabase import create_client
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes

SUPABASE_URL = "https://mtpznhodfjoxtwfceqnz.supabase.co"
SUPABASE_KEY = "sb_publishable_qQSjf01kwBYICbJb6zmhLg_Z-lUJAdR"
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

def yeni_hash_uret(onceki_hash, islem_verisi):
    if not onceki_hash or not islem_verisi:
        raise ValueError("Önceki hash veya işlem verisi boş olamaz")
    birlesik = onceki_hash + islem_verisi
    return hashlib.sha256(birlesik.encode("utf-8")).hexdigest()

def anahtar_uret():
    ozel_anahtar = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return ozel_anahtar, ozel_anahtar.public_key()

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

def tablolari_hazirla():
    baglanti = sqlite3.connect("bakiye.db", timeout=15)
    imlec = baglanti.cursor()
    try:
        imlec.execute("CREATE TABLE IF NOT EXISTS bakiyeler (tur TEXT PRIMARY KEY, miktar REAL)")
        imlec.execute("""CREATE TABLE IF NOT EXISTS islem_zinciri (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            islem TEXT, onceki_hash TEXT, yeni_hash TEXT, tc TEXT, imza TEXT)""")
        imlec.execute("""CREATE TABLE IF NOT EXISTS kullanicilar (
            tc TEXT PRIMARY KEY, sifre TEXT, ad_soyad TEXT, yas INTEGER,
            ogrenci INTEGER, egitim TEXT, maas REAL, kira REAL)""")
        baslangic = [("ana_havuz", 50000.0), ("ulasim", 0.0), ("burs", 0.0), ("vergi", 0.0)]
        imlec.executemany("INSERT OR IGNORE INTO bakiyeler (tur, miktar) VALUES (?, ?)", baslangic)
        baglanti.commit()
    finally:
        baglanti.close()

def bakiye_kaydet_bulut(tur, miktar):
    try:
        supabase.table("bakiyeler").upsert({"tur": tur, "miktar": miktar}).execute()
        print(f"Buluta kaydedildi: {tur} = {miktar}")
    except Exception as e:
        print("Bulut hatası:", e)

def islem_kaydet_bulut(islem, onceki_hash, yeni_hash, tc):
    try:
        supabase.table("islem_zinciri").insert({
            "islem": islem, "onceki_hash": onceki_hash,
            "yeni_hash": yeni_hash, "tc": tc
        }).execute()
        print("İşlem buluta kaydedildi")
    except Exception as e:
        print("İşlem bulut hatası:", e)

def ana_havuzdan_ode(kurum, miktar, tc=""):
    if miktar <= 0:
        return False
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    imlec.execute("SELECT miktar FROM bakiyeler WHERE tur = 'ana_havuz'")
    ana = imlec.fetchone()
    if not ana or ana[0] < miktar:
        baglanti.close()
        return False
    imlec.execute("UPDATE bakiyeler SET miktar = miktar - ? WHERE tur = 'ana_havuz'", (miktar,))
    imlec.execute("SELECT yeni_hash FROM islem_zinciri ORDER BY id DESC LIMIT 1")
    son = imlec.fetchone()
    onceki = son[0] if son else "0"
    tarih = datetime.now().strftime("%d.%m.%Y")
    islem_metni = f"{kurum}|{miktar}|odeme|{tarih}"
    yeni = yeni_hash_uret(onceki, islem_metni)
    ozel, acik = anahtar_uret()
    imza = imzala(ozel, islem_metni)
    print("İmza üretildi:", imza[:20], "...")
    imlec.execute("""INSERT INTO islem_zinciri (islem, onceki_hash, yeni_hash, tc, imza)
        VALUES (?, ?, ?, ?, ?)""", (islem_metni, onceki, yeni, tc, imza))
    baglanti.commit()
    baglanti.close()
    bakiye_kaydet_bulut("ana_havuz", ana[0] - miktar)
    islem_kaydet_bulut(islem_metni, onceki, yeni, tc)
    return True

def havuzdan_kategoriye_aktar(kategori, miktar, tc=""):
    if miktar <= 0:
        return False
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    try:
        imlec.execute("SELECT miktar FROM bakiyeler WHERE tur = 'ana_havuz'")
        ana = imlec.fetchone()
        if not ana or ana[0] < miktar:
            return False
        imlec.execute("UPDATE bakiyeler SET miktar = miktar - ? WHERE tur = 'ana_havuz'", (miktar,))
        imlec.execute("UPDATE bakiyeler SET miktar = miktar + ? WHERE tur = ?", (miktar, kategori))
        imlec.execute("SELECT yeni_hash FROM islem_zinciri ORDER BY id DESC LIMIT 1")
        son = imlec.fetchone()
        onceki = son[0] if son else "0"
        tarih = datetime.now().strftime("%d.%m.%Y")
        islem_metni = f"{kategori}|{miktar}|aktarim|{tarih}"
        yeni = yeni_hash_uret(onceki, islem_metni)
        ozel, acik = anahtar_uret()
        imza = imzala(ozel, islem_metni)
        imlec.execute("""INSERT INTO islem_zinciri (islem, onceki_hash, yeni_hash, tc, imza)
            VALUES (?, ?, ?, ?, ?)""", (islem_metni, onceki, yeni, tc, imza))
        baglanti.commit()
        bakiye_kaydet_bulut("ana_havuz", ana[0] - miktar)
        bakiye_kaydet_bulut(kategori, miktar)
        islem_kaydet_bulut(islem_metni, onceki, yeni, tc)
        return True
    finally:
        baglanti.close()

def zinciri_dogrula():
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    imlec.execute("SELECT islem, onceki_hash, yeni_hash FROM islem_zinciri ORDER BY id")
    kayitlar = imlec.fetchall()
    baglanti.close()
    onceki = "0"
    for islem, kayitli_onceki, kayitli_yeni in kayitlar:
        hesaplanan = yeni_hash_uret(onceki, islem)
        if hesaplanan != kayitli_yeni or onceki != kayitli_onceki:
            print(f"HATA: {islem}")
            return False
        print(f"TAMAM: {islem}")
        onceki = hesaplanan
    print("\nZincir tamamen sağlam.")
    return True

def bakiyeleri_getir():
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    imlec.execute("SELECT tur, miktar FROM bakiyeler")
    sonuc = dict(imlec.fetchall())
    baglanti.close()
    return sonuc

def gelir_kaydet(tur, miktar, tc):
    try:
        miktar = float(miktar)
    except (TypeError, ValueError):
        return
    if miktar <= 0:
        return
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    try:
        imlec.execute("SELECT yeni_hash FROM islem_zinciri ORDER BY id DESC LIMIT 1")
        row = imlec.fetchone()
        onceki = row[0] if row else "0"
        tarih = datetime.now().strftime("%d.%m.%Y")
        islem = f"{tur}|{miktar}|gelir|{tarih}"
        yeni_hash = yeni_hash_uret(onceki, islem)
        imlec.execute("INSERT INTO islem_zinciri (islem, onceki_hash, yeni_hash, tc) VALUES (?, ?, ?, ?)",
                      (islem, onceki, yeni_hash, str(tc)))
        imlec.execute("UPDATE bakiyeler SET miktar = miktar + ? WHERE tur = ?", (miktar, "ana_havuz"))
        baglanti.commit()
        bakiye_kaydet_bulut("ana_havuz", miktar)
        islem_kaydet_bulut(islem, onceki, yeni_hash, tc)
    finally:
        baglanti.close()

def sifre_hashle(sifre):
    return hashlib.sha256(sifre.encode("utf-8")).hexdigest()

def kullanici_kaydet(tc, sifre, profil):
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    try:
        imlec.execute("""INSERT OR REPLACE INTO kullanicilar 
            (tc, sifre, ad_soyad, yas, ogrenci, egitim, maas, kira)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (tc, sifre_hashle(sifre), profil.get("ad_soyad", ""), profil.get("yas", 0),
             1 if profil.get("ogrenci") else 0, profil.get("egitim", ""),
             profil.get("maas", 0), profil.get("kira", 0)))
        baglanti.commit()
        return True
    finally:
        baglanti.close()

def kullanici_giris(tc, sifre):
    baglanti = sqlite3.connect("bakiye.db", timeout=10)
    imlec = baglanti.cursor()
    try:
        imlec.execute("SELECT * FROM kullanicilar WHERE tc = ? AND sifre = ?", (tc, sifre_hashle(sifre)))
        return imlec.fetchone() is not None
    finally:
        baglanti.close()
