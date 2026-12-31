import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st

# Ana klasördeki modülleri kullanabilmek için
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import t2204_cekirdek as cekirdek
import sms

st.set_page_config(page_title="Telefon", page_icon="📱", layout="centered")
cekirdek.tablolari_hazirla()

st.title("📱 Telefon")
st.caption("Demo modu: burada yalnızca simüle edilen SMS mesajları görünür.")

if sms.aktif_saglayici() != "simulasyon":
    st.info("Gerçek SMS modu açık. Mesajları kendi telefonunuzdan kontrol edin.")
    st.stop()

_, orta, _ = st.columns([1, 4, 1])
with orta:
    with st.container(border=True):
        st.subheader("Mesajlar")
        telefon = st.text_input("Cep telefonu", max_chars=16, placeholder="05XXXXXXXXX", key="kutu_telefon")
        st.button("Yenile", key="kutu_yenile")  # Düğmeye basınca sayfa yeniden çalışır

        if not telefon.strip():
            st.info("Mesajları görmek için cep telefonu numarasını girin.")
        else:
            normal = cekirdek.telefon_normalize(telefon)
            if normal is None:
                st.error("Geçerli bir cep telefonu girin: 05XXXXXXXXX veya +905XXXXXXXXX.")
            else:
                mesajlar = sms.simule_mesajlari_getir(normal)
                st.markdown(f"**{normal}** · {len(mesajlar)} mesaj")
                if not mesajlar:
                    st.info("Bu numaraya gönderilmiş mesaj yok.")
                for m in mesajlar:
                    saat = datetime.fromtimestamp(m["zaman"], ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M:%S")
                    with st.container(border=True):
                        sol, sag = st.columns([1, 1])
                        sol.markdown(f"**{m['gonderen']}**")
                        sag.caption(saat)
                        st.write(m["mesaj"])
                        if m["durum"]:
                            if "geçerli" in m["durum"]:
                                st.success(m["durum"])
                            else:
                                st.caption(m["durum"])

st.page_link("arayuz.py", label="Ana sayfaya dön", icon="🏠")
