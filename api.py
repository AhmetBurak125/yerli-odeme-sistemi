from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel, Field
import sqlite3
import time
import io
import sys
import t2204_cekirdek as cekirdek

app = FastAPI(title="Yerli Ödeme API")

# Açılışta tablolar hazırlanır ve zincir kontrol edilir
cekirdek.tablolari_hazirla()
cekirdek.zinciri_kontrol_et_ve_kilitle()

def kilit_kontrolu():
    # Sistem kilitliyse veya zincir bozuksa para işlemleri 423 ile reddedilir
    if not cekirdek.zinciri_kontrol_et_ve_kilitle():
        raise HTTPException(status_code=423, detail="Sistem kilitlendi: işlem zinciri bozuk")

@app.middleware("http")
async def istek_logla(request: Request, call_next):
    basla = time.time()
    cevap = await call_next(request)
    sure = time.time() - basla
    print(f"[LOG] {request.method} {request.url.path} → {sure:.3f} sn")
    return cevap

@app.get("/")
def ana_sayfa():
    return {"mesaj": "Yerli Ödeme Sistemi API çalışıyor"}

@app.get("/bakiye")
def bakiyeleri_getir():
    kilit_kontrolu()
    baglanti = sqlite3.connect("bakiye.db")
    imlec = baglanti.cursor()
    imlec.execute("SELECT tur, SUM(miktar) FROM bakiyeler GROUP BY tur")  # kişiye özel bakiyelerin toplamı
    sonuc = {tur: miktar for tur, miktar in imlec.fetchall()}
    baglanti.close()
    return sonuc

class Odeme(BaseModel):
    kurum: str
    miktar: float
    tc: str = ""

@app.post("/odeme")
def odeme_yap(odeme: Odeme):
    kilit_kontrolu()
    basarili = cekirdek.ana_havuzdan_ode(odeme.kurum, odeme.miktar, odeme.tc)
    if basarili:
        return {"durum": "başarılı", "kurum": odeme.kurum, "miktar": odeme.miktar}
    return {"durum": "başarısız", "mesaj": "Yetersiz bakiye veya hata"}

class ZincirSonuc(BaseModel):
    durum: str = Field(..., description="Zincirin durumu")
    detay: str = Field(..., description="Doğrulama detayı")

@app.get("/zincir-kontrol", response_model=ZincirSonuc)
def zincir_kontrol():
    eski = sys.stdout
    sys.stdout = buf = io.StringIO()
    try:
        sonuc = cekirdek.zinciri_dogrula()
    finally:
        sys.stdout = eski  # Hata olsa bile çıktı geri alınır
    if not sonuc:
        cekirdek.zinciri_kontrol_et_ve_kilitle()
    return ZincirSonuc(
        durum="sağlam" if sonuc else "bozulmuş",
        detay=buf.getvalue()
    )
