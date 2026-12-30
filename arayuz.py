import streamlit as st
import sqlite3
import random
import t2204_cekirdek as cekirdek

st.set_page_config(page_title="Yerli Ödeme Sistemi", layout="centered")

if "giris_yapildi" not in st.session_state:
    st.session_state.giris_yapildi = False
    st.session_state.tc = ""
    st.session_state.kayitli_tc = None
    st.session_state.kayitli_sifre = None
    st.session_state.bakiye_guncellendi = False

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

if st.session_state.get("giris_yapildi"):
    if st.sidebar.button("Çıkış Yap"):
        st.session_state.giris_yapildi = False
        st.session_state.tc = ""
        st.rerun()

if not st.session_state.giris_yapildi:
    st.title("e-Devlet ile Giriş")
    st.write("Yerli Ödeme Sistemi")
    secim = st.radio("İşlem", ["Giriş Yap", "Kayıt Ol"])
    tc = st.text_input("T.C. Kimlik No", max_chars=11)
    sifre = st.text_input("Şifre", type="password")
    if secim == "Kayıt Ol":
        sifre2 = st.text_input("Şifre Tekrar", type="password")
        if st.button("Kayıt Ol ve Giriş Yap"):
            if len(tc) == 11 and tc.isdigit() and sifre == sifre2 and len(sifre) >= 4:
                st.session_state.kayitli_tc = tc
                st.session_state.kayitli_sifre = sifre
                st.session_state.tc = tc
                st.session_state.giris_yapildi = True
                st.success("Kayıt başarılı! Giriş yapıldı.")
                st.rerun()
            else:
                st.error("TC 11 hane olmalı, şifreler eşleşmeli ve en az 4 karakter olmalı.")
    else:
        if st.button("Giriş Yap"):
            if not st.session_state.get("kayitli_tc"):
                st.error("Henüz kayıt yok. Önce Kayıt Ol sekmesinden kayıt olun.")
            elif tc == st.session_state.kayitli_tc and sifre == st.session_state.kayitli_sifre:
                st.session_state.tc = tc
                st.session_state.giris_yapildi = True
                st.rerun()
            else:
                st.error("TC veya şifre hatalı.")
    st.stop()

st.title("Yerli Ödeme Sistemi")
st.success(f"Hoş geldiniz! TC: {st.session_state.tc[:3]}******{st.session_state.tc[-2:]}")

profil = profil_uret(st.session_state.tc)

if not st.session_state.bakiye_guncellendi:
    if "tablolar_hazir" not in st.session_state:
        cekirdek.tablolari_hazirla()
        st.session_state.tablolar_hazir = True
    baglanti = sqlite3.connect("bakiye.db")
    imlec = baglanti.cursor()
    imlec.execute("UPDATE bakiyeler SET miktar = ? WHERE tur = 'ana_havuz'", (profil["maas"],))
    burs = random.randint(1500, 7000) if profil["ogrenci"] else 0
    imlec.execute("UPDATE bakiyeler SET miktar = ? WHERE tur = 'burs'", (burs,))
    baglanti.commit()
    baglanti.close()
    st.session_state.bakiye_guncellendi = True
    st.info("e-Devlet verileri bakiyelere yansıtıldı.")

if "gelir_kaydedildi" not in st.session_state:
    cekirdek.gelir_kaydet("maas", profil["maas"], st.session_state.tc)
    if profil.get("burs", 0) > 0:
        cekirdek.gelir_kaydet("burs", profil["burs"], st.session_state.tc)
    st.session_state.gelir_kaydedildi = True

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
    borc = st.session_state.get("vergi_borcu", profil.get("vergi_borcu", 0))
    st.write(f"**Vergi Borcu:** {borc:,.0f} ₺")
    st.write(f"**Eğitim:** {profil.get('egitim', '-')}")
    st.write(f"**Burs:** {profil.get('burs', 0):,} ₺")

st.divider()

if st.button("Bakiyeleri Göster"):
    bakiyeler = cekirdek.bakiyeleri_getir()
    cols = st.columns(2)
    cols[0].metric("Ana Havuz", f"{bakiyeler.get('ana_havuz', 0):,.0f} ₺")
    cols[1].metric("Ulaşım", f"{bakiyeler.get('ulasim', 0):,.0f} ₺")

with st.expander("Havuzdan Kategoriye Aktar", expanded=True):
    kategori = st.selectbox("Kategori", ["ulasim"])
    miktar = st.number_input("Miktar", min_value=0.0, step=50.0, key="aktar_miktar")
    if st.button("Aktar", key="aktar_btn"):
        if miktar > 0:
            if cekirdek.havuzdan_kategoriye_aktar(kategori, miktar, st.session_state.tc):
                st.success("Aktarma başarılı!")
            else:
                st.error("Yetersiz bakiye veya hata.")
        else:
            st.warning("Miktar girin.")

with st.expander("Vergi Borcu Öde", expanded=True):
    guncel_borc = st.session_state.get("vergi_borcu", profil.get("vergi_borcu", 0))
    st.write(f"Güncel Vergi Borcu: **{guncel_borc:,.0f} ₺**")
    miktar_ode = st.number_input("Ödenecek Tutar", min_value=0.0, step=100.0, key="ode_miktar")
    if st.button("Vergi Öde", key="ode_btn"):
        if guncel_borc <= 0:
            st.error("Vergi borcunuz yok.")
        elif miktar_ode <= 0:
            st.warning("Geçerli bir tutar girin.")
        elif miktar_ode > guncel_borc:
            st.error("Ödenecek tutar borçtan fazla olamaz.")
        elif cekirdek.ana_havuzdan_ode("vergi", miktar_ode, st.session_state.tc):
            st.session_state.vergi_borcu = guncel_borc - miktar_ode
            st.success(f"Ödeme başarılı! Kalan borç: {st.session_state.vergi_borcu:,.0f} ₺")
            st.rerun()
        else:
            st.error("Yetersiz bakiye.")

if st.button("Hesap Hareketleri", key="gecmis"):
    baglanti = sqlite3.connect("bakiye.db")
    imlec = baglanti.cursor()
    imlec.execute("SELECT islem FROM islem_zinciri WHERE tc = ? ORDER BY id DESC LIMIT 15", (st.session_state.tc,))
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
            except:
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

with st.expander("Sahtecilik Testi (Demo)"):
    if st.button("Bir kaydı boz, kontrol et ve geri al"):
        baglanti = sqlite3.connect("bakiye.db")
        imlec = baglanti.cursor()
        imlec.execute("SELECT id, islem FROM islem_zinciri ORDER BY id DESC LIMIT 1")
        son = imlec.fetchone()
        if son:
            eski_islem = son[1]
            imlec.execute("UPDATE islem_zinciri SET islem = 'bozuk|999|test' WHERE id = ?", (son[0],))
            baglanti.commit()
            st.warning("Kayıt bozuldu. Zincir kontrol ediliyor...")
            cekirdek.zinciri_dogrula()
            imlec.execute("UPDATE islem_zinciri SET islem = ? WHERE id = ?", (eski_islem, son[0]))
            baglanti.commit()
            st.success("Kayıt geri alındı. Zincir tekrar sağlam.")
        baglanti.close()
