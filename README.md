# Yerli Ödeme Sistemi

TÜBİTAK 2204 projesi kapsamında geliştirilen yerli ödeme sistemi simülasyonu.

## Özellikler

- SHA-256 tabanlı hash zinciri ile işlem bütünlüğü
- Dijital imza (RSA) ile kaynak doğrulama (tek sistem anahtarı, imzalar zincir kontrolünde doğrulanır)
- Zincir bozulursa sistem kilidi: para işlemleri durdurulur
- SQLite + Supabase bulut kaydı
- Streamlit arayüzü (e-Devlet benzeri giriş), şifreler tuzlu PBKDF2 ile saklanır
- SMS ile giriş ve şifremi unuttum (varsayılan olarak simüle SMS)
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

### SMS ile giriş ve şifremi unuttum

Kayıt sırasında cep telefonu istenir (05XXXXXXXXX veya +905XXXXXXXXX). Önceden kayıtlı kullanıcılar şifreyle giriş yapıp telefonlarını ekleyebilir; verileri silinmez.

- Giriş ekranında **SMS ile giriş** seçilir. TC veya telefon girilir, kayıtlı numaraya 6 haneli kod gönderilir. Şifreyle giriş de çalışmaya devam eder.
- **Şifremi unuttum** ekranında TC ve kayıtlı telefon girilir, gelen kodla yeni şifre belirlenir.
- Kodlar veritabanında yalnızca tuzlu PBKDF2 hash olarak saklanır. 5 dakika geçerlidir, tek kullanımlıktır ve 3 yanlış denemede iptal olur. Yeni kod için 60 saniye beklenir; bir numaraya saatte en fazla 5 kod gönderilir.
- Sistem kilidi para işlemlerini durdurmaya devam eder, giriş yapılabilir.

Varsayılan mod **simülasyon**dur: gerçek SMS gönderilmez, mesaj kenar çubuğundaki **📱 Telefon** sayfasında ve terminalde görünür; giriş ve şifre sıfırlama ekranlarında kod gösterilmez. Telefon sayfasına mesajın gönderildiği numarayı yazın. Simüle mesajlar yalnızca sms_kutusu tablosunda tutulur ve 24 saat sonra silinir; gerçek sağlayıcı modunda bu tabloya yazılmaz. Telefon sayfasında herkes bir numara yazarak o numaranın mesajlarını görebilir. Bu mod yalnızca demo içindir. Gerçek kullanımda bir SMS sağlayıcısı bağlanmalıdır.

Gerçek SMS için ortam değişkenlerine veya Streamlit secrets dosyasına aşağıdakilerden biri eklenir:

    # Netgsm
    SMS_PROVIDER = "netgsm"
    NETGSM_KULLANICI = "..."
    NETGSM_SIFRE = "..."
    NETGSM_BASLIK = "..."

    # veya Twilio
    SMS_PROVIDER = "twilio"
    TWILIO_ACCOUNT_SID = "..."
    TWILIO_AUTH_TOKEN = "..."
    TWILIO_NUMARA = "..."

Sağlayıcı seçilmezse veya gerekli bilgiler eksikse simülasyon kullanılır. Gerçek SMS ücretlidir; güncel ücret için sağlayıcının sitesine bakın.

### Çalıştırma

```bash
streamlit run arayuz.py
uvicorn api:app --reload
```

### İmza anahtarı

İlk çalıştırmada `imza_anahtari.pem` (özel anahtar) ve `imza_acik_anahtar.pem` (açık anahtar) oluşturulur. Bu dosyalar `.gitignore` içindedir. Özel anahtar silinirse yeni anahtar üretilir ve eski imzalar doğrulanamaz, sistem kilitlenir.

### Eski veritabanı

Telefon sütunu, önceki sürümün veritabanına mevcut veriler korunarak eklenir.

Çok eski tablo yapısındaki `bakiye.db` ilk açılışta `bakiye.db.eski-...` adıyla yedeklenir ve yeni veritabanı temiz kurulur. Eski SHA-256 şifreli kullanıcılar aynı TC ile yeniden kayıt olmalıdır.

## Dosyalar

- `t2204_cekirdek.py` : Ana mantık, veritabanı, hash, imza, şifre, sistem kilidi
- `arayuz.py` : Streamlit kullanıcı arayüzü
- `api.py` : FastAPI endpoint'leri
- `sms.py` : Simüle SMS ve gerçek SMS sağlayıcı bağlantıları
- `pages/1_📱_Telefon.py` : Simüle telefon mesaj kutusu
