import streamlit as st
import sqlite3
import random
import os
import t2204_cekirdek as cekirdek
import sms

st.set_page_config(page_title="Yerli Ödeme Sistemi", layout="centered")

# Tablolar uygulama açılırken hazırlanır (eski bakiye.db varsa yedeklenip yenilenir)
if "tablolar_hazir" not in st.session_state:
    cekirdek.tablolari_hazirla()
    st.session_state.tablolar_hazir = True

# Açılışta zincir kontrol edilir; bozuksa sistem kilitlenir
cekirdek.zinciri_kontrol_et_ve_kilitle()
if cekirdek.sistem_kilitli_mi():
    st.error("Sistem kilitlendi: işlem zinciri bozuk. Para işlemleri durduruldu.")

if "giris_yapildi" not in st.session_state:
    st.session_state.giris_yapildi = False
    st.session_state.tc = ""

def profil_uret(tc):
    random.seed(int(tc))
    erkek = ["Yahya Ezineli", "Mehmet Yılmaz", "Ali Demir", "Ahmet Kaya"]
    kadin = ["Ayşe Kaya", "Fatma Şahin", "Zeynep Arslan", "Elif Yıldız"]
    cinsiyet = random.choice(["Erkek", "Kadın"])
    yas = random.randint(16, 55)
    if yas <= 19:
        egitim = random.choice(["Lise", "Öğrenci Değil"])
    elif yas <= 32:
        egitim = random.choice(["Üniversite", "Yüksek Lisans", "Öğrenci Değil"])
    else:
        egitim = "Öğrenci Değil"
    burs_miktar = 0
    if egitim == "Lise":
        burs_miktar = random.randint(3500, 9000)
    elif egitim == "Üniversite":
        burs_miktar = random.randint(8000, 25000)
    elif egitim == "Yüksek Lisans":
        burs_miktar = random.randint(15000, 40000)
    return {
        "ad_soyad": random.choice(erkek if cinsiyet == "Erkek" else kadin),
        "yas": yas,
        "cinsiyet": cinsiyet,
        "egitim": egitim,
        "ogrenci": egitim != "Öğrenci Değil",
        "burs": burs_miktar,
        "medeni": random.choice(["Evli", "Bekar"]),
        "cocuk": random.randint(0, 3),
        "maas": random.randint(38000, 105000),
        "kira": random.randint(12000, 42000),
        "vergi_borcu": random.randint(0, 20000),
    }

st.sidebar.title("Görünüm")
tema = st.sidebar.radio("Tema", ["Aydınlık", "Karanlık"], index=1)
if tema == "Karanlık":
    st.markdown("""
        <style>
        .stApp { background-color: #0e1117; color: #fafafa; }
        </style>
    """, unsafe_allow_html=True)

TELEFON_MESAJI = "Geçerli bir cep telefonu girin: 05XXXXXXXXX veya +905XXXXXXXXX."

TELEFON_SAYFASI = "pages/1_📱_Telefon.py"

def sms_ekranini_temizle():
    for anahtar in ("sms_bekleyen", "sifre_bekleyen", "sms_bildirim"):
        st.session_state.pop(anahtar, None)

def kod_gonder_arayuz(kimlik, amac, telefon=None):
    cekirdek.sms_kodu_iste(kimlik, amac, telefon)
    # Kullanıcının girdiği telefon veya kayıtlı telefon maskelenerek gösterilir
    numara = cekirdek.telefon_normalize(telefon if telefon is not None else kimlik)
    if numara is None:
        numara = cekirdek.telefon_getir(kimlik)
    if numara is None:
        mesaj = cekirdek.GENEL_KOD_MESAJI
    elif sms.aktif_saglayici() == "simulasyon":
        mesaj = f"Kod {sms.telefon_gizle(numara)} numarasına gönderildi. 📱 Telefon sayfasından kontrol edin."
    else:
        mesaj = f"Kod {sms.telefon_gizle(numara)} numarasına gönderildi. 📱 Telefonunuzu kontrol edin."
    st.session_state.sms_bildirim = mesaj

def sms_kod_ekrani(amac):
    # SMS ile giriş ve şifremi unuttum için ortak ekran
    if amac == "giris":
        bekleyen_ad = "sms_bekleyen"
        st.subheader("SMS ile giriş")
    else:
        bekleyen_ad = "sifre_bekleyen"
        st.subheader("Şifremi unuttum")

    bekleyen = st.session_state.get(bekleyen_ad)
    if not bekleyen:
        if amac == "giris":
            kimlik = st.text_input("T.C. Kimlik No veya telefon", max_chars=16, key="sms_kimlik").strip()
            telefon = None
        else:
            kimlik = st.text_input("T.C. Kimlik No", max_chars=11, key="sifre_tc").strip()
            telefon = st.text_input("Kayıtlı cep telefonu", max_chars=16, key="sifre_telefon").strip()
        if st.button("Kod gönder", key=amac + "_kod_gonder"):
            if amac == "giris" and not ((len(kimlik) == 11 and kimlik.isascii() and kimlik.isdigit()) or cekirdek.telefon_normalize(kimlik)):
                st.error("11 haneli TC kimlik numarası veya cep telefonu girin.")
            elif amac == "sifre" and not (len(kimlik) == 11 and kimlik.isascii() and kimlik.isdigit()):
                st.error("TC 11 haneli bir sayı olmalı.")
            elif amac == "sifre" and cekirdek.telefon_normalize(telefon) is None:
                st.error(TELEFON_MESAJI)
            else:
                kod_gonder_arayuz(kimlik, amac, telefon)
                st.session_state[bekleyen_ad] = {"kimlik": kimlik, "telefon": telefon}
                st.rerun()
        return

    # Kod bu ekranda gösterilmez, ayrı Telefon sayfasından okunur
    st.info(st.session_state.get("sms_bildirim", cekirdek.GENEL_KOD_MESAJI))
    klasor = os.path.dirname(os.path.abspath(__file__))
    if sms.aktif_saglayici() == "simulasyon":
        if hasattr(st, "page_link") and os.path.exists(os.path.join(klasor, TELEFON_SAYFASI)):
            st.page_link(TELEFON_SAYFASI, label="Telefon: mesajları görüntüle", icon="📱")
        else:
            st.caption("Sol menüden Telefon sayfasını açın.")

    kod = st.text_input("6 haneli kod", max_chars=6, key=amac + "_kod")
    if amac == "giris":
        if st.button("Kod ile giriş yap", key="sms_giris_btn"):
            dogrulanan, mesaj = cekirdek.sms_kodu_dogrula(bekleyen["kimlik"], kod, "giris")
            if dogrulanan:
                sms_ekranini_temizle()
                st.session_state.tc = dogrulanan
                st.session_state.giris_yapildi = True
                st.rerun()
            else:
                st.error("Kod hatalı veya süresi dolmuş. Çok fazla yanlış denemede kod iptal edilir.")
    else:
        yeni = st.text_input("Yeni şifre", type="password", key="yeni_sifre")
        yeni2 = st.text_input("Yeni şifre tekrar", type="password", key="yeni_sifre2")
        st.caption(cekirdek.SIFRE_KURALI_MESAJI)
        if st.button("Şifreyi değiştir", key="sifre_degistir_btn"):
            basarili, mesaj = cekirdek.sms_ile_sifre_sifirla(
                bekleyen["kimlik"], bekleyen["telefon"], kod, yeni, yeni2)
            if basarili:
                sms_ekranini_temizle()
                st.session_state.sifre_degisti = mesaj
                st.rerun()
            else:
                st.error(mesaj)

    if st.button("Kodu tekrar gönder", key=amac + "_tekrar"):
        cekirdek.sms_kodu_iste(bekleyen["kimlik"], amac, bekleyen["telefon"])
        st.info("Yeni kod gönderilemediyse 60 saniye sonra tekrar deneyin. Bir numaraya saatte en fazla 5 kod gönderilir.")
    if st.button("Geri dön", key=amac + "_geri"):
        sms_ekranini_temizle()
        st.rerun()

if st.session_state.get("giris_yapildi"):
    if st.sidebar.button("Çıkış Yap"):
        st.session_state.giris_yapildi = False
        st.session_state.tc = ""
        sms_ekranini_temizle()
        st.rerun()

if not st.session_state.giris_yapildi:
    st.title("e-Devlet ile Giriş")
    st.write("Yerli Ödeme Sistemi")
    secim = st.radio("İşlem", ["Giriş Yap", "Kayıt Ol", "SMS ile giriş", "Şifremi unuttum"])
    if st.session_state.get("sifre_degisti"):
        st.success(st.session_state.pop("sifre_degisti"))
    if secim == "SMS ile giriş":
        sms_kod_ekrani("giris")
        st.stop()
    if secim == "Şifremi unuttum":
        sms_kod_ekrani("sifre")
        st.stop()
    tc = st.text_input("T.C. Kimlik No", max_chars=11)
    sifre = st.text_input("Şifre", type="password")
    tc_gecerli = len(tc) == 11 and tc.isdigit()
    if secim == "Kayıt Ol":
        sifre2 = st.text_input("Şifre Tekrar", type="password")
        telefon = st.text_input("Cep telefonu", max_chars=16, placeholder="05XXXXXXXXX")
        st.caption(cekirdek.SIFRE_KURALI_MESAJI)
        if st.button("Kayıt Ol ve Giriş Yap"):
            if not tc_gecerli:
                st.error("TC 11 haneli bir sayı olmalı.")
            elif sifre != sifre2:
                st.error("Şifreler eşleşmiyor.")
            elif not cekirdek.sifre_kurali_kontrol(sifre):
                st.error(cekirdek.SIFRE_KURALI_MESAJI)
            elif cekirdek.telefon_normalize(telefon) is None:
                st.error(TELEFON_MESAJI)
            else:
                # Kayıt veritabanına yazılır, şifre tuzlu PBKDF2 ile saklanır
                sonuc = cekirdek.kullanici_kaydet(tc, sifre, profil_uret(tc), telefon)
                if sonuc == "ok":
                    sms_ekranini_temizle()
                    st.session_state.tc = tc
                    st.session_state.giris_yapildi = True
                    st.rerun()
                elif sonuc == "kayitli":
                    st.error("Bu TC ile zaten kayıt var. Giriş Yap sekmesini kullanın.")
                elif sonuc == "telefon_kayitli":
                    st.error("Bu telefon numarası başka bir hesapta kayıtlı.")
                elif sonuc == "telefon_gecersiz":
                    st.error(TELEFON_MESAJI)
                else:
                    st.error(cekirdek.SIFRE_KURALI_MESAJI)
    else:
        if st.button("Giriş Yap"):
            if cekirdek.eski_sifre_kaydi_mi(tc):
                st.error("Bu hesap eski şifre yöntemiyle kaydedilmiş. Lütfen Kayıt Ol sekmesinden aynı TC ile yeniden kayıt olun.")
            elif cekirdek.kullanici_giris(tc, sifre):
                sms_ekranini_temizle()
                st.session_state.tc = tc
                st.session_state.giris_yapildi = True
                st.rerun()
            else:
                st.error("TC veya şifre hatalı.")
    st.stop()

tc = st.session_state.tc
st.title("Yerli Ödeme Sistemi")
st.success(f"Hoş geldiniz! TC: {tc[:3]}******{tc[-2:]}")

profil = profil_uret(tc)

# Başlangıç bakiyesi ve maaş/burs yalnızca ilk girişte, kullanıcı başına bir kez eklenir
if cekirdek.kullaniciyi_baslat(tc, profil):
    st.info("e-Devlet verileri bakiyelere yansıtıldı.")

# Eski kullanıcı telefonu yoksa girişten sonra ekleyebilir
kayitli_telefon = cekirdek.telefon_getir(tc)
if not kayitli_telefon:
    with st.container(border=True):
        st.warning("Hesabınızda kayıtlı cep telefonu yok. SMS ile giriş ve şifremi unuttum için telefon ekleyin.")
        ek_telefon = st.text_input("Cep telefonu", max_chars=16, placeholder="05XXXXXXXXX", key="ek_telefon")
        if st.button("Telefonu kaydet", key="telefon_kaydet_btn"):
            sonuc = cekirdek.telefon_kaydet(tc, ek_telefon)
            if sonuc == "ok":
                st.rerun()
            elif sonuc == "telefon_kayitli":
                st.error("Bu telefon numarası başka bir hesapta kayıtlı.")
            else:
                st.error(TELEFON_MESAJI)
else:
    st.sidebar.write(f"Kayıtlı telefon: {sms.telefon_gizle(kayitli_telefon)}")

with st.expander("e-Devlet’ten Gelen Vatandaş Profili", expanded=True):
    col1, col2 = st.columns(2)
    with col1:
        st.write(f"**Ad Soyad:** {profil['ad_soyad']}")
        st.write(f"**Yaş:** {profil['yas']}")
        st.write(f"**Cinsiyet:** {profil['cinsiyet']}")
        st.write(f"**Öğrenci:** {'Evet' if profil['ogrenci'] else 'Hayır'}")
    with col2:
        st.write(f"**Medeni Durum:** {profil['medeni']}")
        st.write(f"**Çocuk:** {profil['cocuk']}")
        st.write(f"**Maaş:** {profil['maas']:,} ₺")
        st.write(f"**Kira:** {profil['kira']:,} ₺")
    borc = cekirdek.vergi_borcu_getir(tc)
    st.write(f"**Vergi Borcu:** {borc:,.0f} ₺")
    st.write(f"**Eğitim:** {profil.get('egitim', '-')}")
    st.write(f"**Burs:** {profil.get('burs', 0):,} ₺")

st.divider()

if st.button("Bakiyeleri Göster"):
    bakiyeler = cekirdek.bakiyeleri_getir(tc)
    cols = st.columns(2)
    cols[0].metric("Ana Havuz", f"{bakiyeler.get('ana_havuz', 0):,.0f} ₺")
    cols[1].metric("Ulaşım", f"{bakiyeler.get('ulasim', 0):,.0f} ₺")

with st.expander("Havuzdan Kategoriye Aktar", expanded=True):
    kategori = st.selectbox("Kategori", ["ulasim"])
    miktar = st.number_input("Miktar", min_value=0.0, step=50.0, key="aktar_miktar")
    if st.button("Aktar", key="aktar_btn"):
        if miktar > 0:
            if cekirdek.havuzdan_kategoriye_aktar(kategori, miktar, tc):
                st.success("Aktarma başarılı!")
            else:
                st.error("Yetersiz bakiye veya hata.")
        else:
            st.warning("Miktar girin.")

with st.expander("Vergi Borcu Öde", expanded=True):
    guncel_borc = cekirdek.vergi_borcu_getir(tc)
    st.write(f"Güncel Vergi Borcu: **{guncel_borc:,.0f} ₺**")
    miktar_ode = st.number_input("Ödenecek Tutar", min_value=0.0, step=100.0, key="ode_miktar")
    if st.button("Vergi Öde", key="ode_btn"):
        basarili, mesaj = cekirdek.vergi_ode(tc, miktar_ode)
        if basarili:
            st.success(mesaj)
            st.rerun()
        else:
            st.error(mesaj)

if st.button("Hesap Hareketleri", key="gecmis"):
    baglanti = sqlite3.connect(cekirdek.DB_DOSYASI)
    imlec = baglanti.cursor()
    imlec.execute("SELECT islem FROM islem_zinciri WHERE tc = ? ORDER BY id DESC LIMIT 15", (tc,))
    kayitlar = imlec.fetchall()
    baglanti.close()
    if not kayitlar:
        st.info("Henüz hareket yok.")
    else:
        st.subheader("Hesap Hareketleri")
        for (islem,) in kayitlar:
            parcalar = islem.split("|")
            if len(parcalar) >= 4:
                tur, miktar, tip, tarih = parcalar[0], parcalar[1], parcalar[2], parcalar[3]
            elif len(parcalar) >= 3:
                tur, miktar, tip = parcalar[0], parcalar[1], parcalar[2]
                tarih = "Tarih yok"
            else:
                st.write(islem)
                continue
            try:
                miktar_f = float(miktar)
                miktar_str = f"{miktar_f:,.0f} ₺"
            except ValueError:
                miktar_str = miktar
            if tip == "gelir":
                if tur == "maas":
                    st.success(f"{tarih} — Maaş Geldi: {miktar_str}")
                elif tur == "burs":
                    st.success(f"{tarih} — Burs Geldi: {miktar_str}")
                else:
                    st.success(f"{tarih} — {tur.capitalize()} Geldi: {miktar_str}")
            elif tip == "aktarim":
                st.info(f"{tarih} — {tur.capitalize()} kategorisine aktarıldı: {miktar_str}")
            elif tip == "odeme":
                st.warning(f"{tarih} — {tur.capitalize()} ödemesi: {miktar_str}")
            else:
                st.write(f"{tarih} — {islem}")

with st.expander("Zincir Kontrolü"):
    if st.button("Zinciri doğrula"):
        if cekirdek.zinciri_dogrula(sessiz=True):
            st.success("Zincir sağlam: tüm hash'ler ve imzalar doğru.")
        else:
            st.error("Zincir bozulmuş! Bir kayıt değiştirilmiş olabilir.")

with st.expander("Sahtecilik Testi (Demo)"):
    if st.button("Bir kaydı boz, kontrol et ve geri al"):
        baglanti = sqlite3.connect(cekirdek.DB_DOSYASI)
        imlec = baglanti.cursor()
        imlec.execute("SELECT id, islem FROM islem_zinciri ORDER BY id DESC LIMIT 1")
        son = imlec.fetchone()
        if son:
            eski_islem = son[1]
            onceden_kilitli = cekirdek.sistem_kilitli_mi()
            try:
                imlec.execute("UPDATE islem_zinciri SET islem = 'bozuk|999|test' WHERE id = ?", (son[0],))
                baglanti.commit()
                st.warning("Kayıt bozuldu. Zincir kontrol ediliyor...")
                # Kontrol zincir bozuksa sistemi kilitler
                if cekirdek.zinciri_kontrol_et_ve_kilitle():
                    st.error("Beklenmedik durum: bozulma yakalanamadı!")
                else:
                    st.error("Zincir bozulmuş! Sahtecilik tespit edildi. Sistem kilitlendi: işlem zinciri bozuk.")
            finally:
                # Hata olsa bile kayıt geri alınır
                imlec.execute("UPDATE islem_zinciri SET islem = ? WHERE id = ?", (eski_islem, son[0]))
                baglanti.commit()
                # Demo sistemi kilitli bırakmasın: önceden kilitli değilse ve zincir sağlamsa aç
                if not onceden_kilitli:
                    cekirdek.sistem_kilidini_ac()
            if cekirdek.zinciri_dogrula(sessiz=True) and not cekirdek.sistem_kilitli_mi():
                st.success("Kayıt geri alındı. Zincir tekrar sağlam, sistem kilidi açık.")
            else:
                st.error("Kayıt geri alındı ama sistem hâlâ kilitli.")
        else:
            st.info("Kontrol edilecek kayıt yok.")
        baglanti.close()

with st.expander("Yönetici: Sistem Kilidi"):
    if cekirdek.sistem_kilitli_mi():
        st.write("Sistem şu an kilitli.")
    else:
        st.write("Sistem kilidi açık.")
    if st.button("Kilidi aç (yalnızca zincir sağlamsa)"):
        if cekirdek.sistem_kilidini_ac():
            st.success("Kilit açıldı.")
            st.rerun()
        else:
            st.error("Zincir hâlâ bozuk, kilit açılamaz.")
