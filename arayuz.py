import streamlit as st
import t2204_cekirdek as cekirdek

st.set_page_config(page_title="Yerli Ödeme Sistemi", layout="centered")
st.title("Yerli Ödeme Sistemi")

if "giris_yapildi" not in st.session_state:
    st.session_state.giris_yapildi = False

if not st.session_state.giris_yapildi:
    st.subheader("Giriş")
    tc = st.text_input("TC Kimlik No")
    sifre = st.text_input("Şifre", type="password")
    if st.button("Giriş Yap"):
        if len(tc) == 11:
            st.session_state.giris_yapildi = True
            st.session_state.tc = tc
            st.rerun()
        else:
            st.error("Geçerli TC girin")
else:
    st.success(f"Giriş yapıldı: {st.session_state.tc[:3]}******{st.session_state.tc[-2:]}")
    cekirdek.tablolari_hazirla()
    
    with st.expander("Vergi Borcu Öde", expanded=True):
        miktar = st.number_input("Ödenecek Tutar", min_value=0.0, step=100.0)
        if st.button("Vergi Öde"):
            if cekirdek.ana_havuzdan_ode("vergi", miktar, st.session_state.tc):
                st.success("Ödeme başarılı")
            else:
                st.error("Yetersiz bakiye")
    
    if st.button("Çıkış Yap"):
        st.session_state.giris_yapildi = False
        st.rerun()
