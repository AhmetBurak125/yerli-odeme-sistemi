# Yerli Ödeme Sistemi

TÜBİTAK 2204 projesi kapsamında geliştirilen yerli ödeme sistemi simülasyonu.

## Özellikler

- SHA-256 tabanlı hash zinciri ile işlem bütünlüğü
- Dijital imza (RSA) ile kaynak doğrulama
- SQLite + Supabase bulut kaydı
- Streamlit arayüzü (e-Devlet benzeri giriş)
- FastAPI backend
- Kişiye özel bakiye ve işlem geçmişi
- Vergi borcu yönetimi
- PIN hash'leme

## Kurulum

```bash
pip install -r requirements.txt
streamlit run arayuz.py
uvicorn api:app --reload
```

## Dosyalar

- `t2204_cekirdek.py` : Ana mantık, veritabanı, hash, imza
- `arayuz.py` : Streamlit kullanıcı arayüzü
- `api.py` : FastAPI endpoint'leri
