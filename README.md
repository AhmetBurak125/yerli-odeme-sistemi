# Yerli Ödeme Sistemi

TÜBİTAK 2204 projesi kapsamında geliştirilen yerli ödeme sistemi simülasyonu.

## Özellikler

- SHA-256 tabanlı hash zinciri ile işlem bütünlüğü
- Dijital imza (RSA) ile kaynak doğrulama (tek sistem anahtarı, imzalar zincir kontrolünde doğrulanır)
- Zincir bozulursa sistem kilidi: para işlemleri durdurulur
- SQLite + Supabase bulut kaydı
- Streamlit arayüzü (e-Devlet benzeri giriş), şifreler tuzlu PBKDF2 ile saklanır
- FastAPI backend
- Kişiye özel bakiye ve işlem geçmişi
- Vergi borcu yönetimi

## Kurulum

```bash
pip install -r requirements.txt
```

### Supabase ayarları (çalıştırmadan önce gerekli)

Supabase adresi ve anahtarı artık kodda tutulmaz. İki yoldan biri seçilir:

**1. Streamlit secrets dosyası (önerilen):**

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Sonra `.streamlit/secrets.toml` dosyasını açıp `SUPABASE_URL` ve `SUPABASE_KEY` değerlerini yazın.

**2. Ortam değişkenleri:**

Linux / macOS:
```bash
export SUPABASE_URL="https://PROJE-ADINIZ.supabase.co"
export SUPABASE_KEY="..."
```

Windows PowerShell:
```powershell
$env:SUPABASE_URL="https://PROJE-ADINIZ.supabase.co"
$env:SUPABASE_KEY="..."
```

Ayar yapılmazsa uygulama yine çalışır, sadece bulut kaydı kapalı olur.

### Çalıştırma

```bash
streamlit run arayuz.py
uvicorn api:app --reload
```

### İmza anahtarı

İlk çalıştırmada `imza_anahtari.pem` (özel anahtar) ve `imza_acik_anahtar.pem` (açık anahtar) oluşturulur. Bu dosyalar `.gitignore` içindedir. Özel anahtar silinirse yeni anahtar üretilir ve eski imzalar doğrulanamaz, sistem kilitlenir.

### Eski veritabanı

Tablo yapısı değiştiği için eski `bakiye.db` ilk açılışta `bakiye.db.eski-...` adıyla yedeklenir ve yeni veritabanı temiz kurulur. Eski SHA-256 şifreli kullanıcılar aynı TC ile yeniden kayıt olmalıdır.

## Dosyalar

- `t2204_cekirdek.py` : Ana mantık, veritabanı, hash, imza, şifre, sistem kilidi
- `arayuz.py` : Streamlit kullanıcı arayüzü
- `api.py` : FastAPI endpoint'leri
