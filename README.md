# portobagusdanskillmantap — Platform Kesiapan Magang & Portofolio Mahasiswa PENS

Platform web mandiri untuk mahasiswa semester 5 Politeknik Elektronika Negeri Surabaya (PENS) dalam menyiapkan magang industri. Menggabungkan 4 modul utama dari proposal Group 2 (*Improving Internship Readiness*):

1. **Katalog Pelatihan & Kursus Skill** — 96+ kursus hasil scraping Class Central (plus scraper bawaan yang mematuhi `robots.txt` dan AI Skill Gap Advisor).
2. **Koleksi Proyek Semester 1–5** — Dokumentasi terstandarisasi seluruh proyek praktikum dari semester 1 hingga 5, dengan sinkronisasi 1-klik ke portofolio.
3. **Pengingat Deadline & Tracker Kesiapan** — Jadwal deadline magang dengan hitung mundur (`H-X`), notifikasi mendesak, serta checklist kesiapan CV/berkas/skill.
4. **Generator Portofolio AI & PDF** — Wawancara AI interaktif (Groq LLM) tanpa mengarang fakta, editor JSON Resume, preview tema *Government Standard*, Print/PDF, export `index.html` untuk GitHub Pages, dan publish ke `jsonresume.org`.
5. **Tampilan Glassmorphism + 5 Color Grading Nyaman** — Efek blur, transparan lembut, animasi melayang (*floating*), dan 5 tema warna dengan kontras nyaman di mata (*Sakura Milk*, *Lilac Fog*, *Oat Matcha*, *Cloud Blue*, dan *Velvet Dusk* mode gelap) yang bisa diganti langsung dari navbar.

Seluruh aplikasi berjalan mandiri di dalam folder `portobagusdanskilmantap/` tanpa ketergantungan ke folder lain.

---

## Cara Menjalankan

1. Pastikan berada di direktori `portobagusdanskilmantap`:
   ```powershell
   cd ".\portobagusdanskilmantap"
   ```
2. Install dependensi (jika belum terpasang):
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Jalankan server:
   ```powershell
   python app.py --open
   ```
   Atau tanpa membuka browser otomatis:
   ```powershell
   python app.py
   ```

---

## Cara Membuka Link Web & Akses dari Device Lain (Online)

Server secara default mendengarkan pada `0.0.0.0:8000`, sehingga bisa diakses dari berbagai skenario:

### 1. Di Laptop Sendiri (Localhost)
- Jalankan `python app.py --open` lalu buka:
  `http://127.0.0.1:8000` (atau `http://localhost:8000`).

### 2. Dari HP / Laptop Lain di Wi-Fi yang Sama (LAN)
Saat `python app.py` dijalankan, terminal otomatis menampilkan alamat LAN laptop kamu, misalnya:
```text
Lokal (laptop ini) : http://127.0.0.1:8000
Satu Wi-Fi / LAN   : http://192.168.1.15:8000
```
- Buka alamat `http://<IP-LAPTOP>:8000` tersebut di browser HP atau laptop lain yang terhubung ke Wi-Fi/hotspot yang sama.
- Jika Windows Firewall memunculkan popup konfirmasi untuk Python, klik **Allow access**.

### 3. Akses Online Publik dari Mana Saja — Cara Cepat (Tunnel Gratis, 10 Detik)
Jika ingin membagikan link publik HTTPS ke HP di jaringan berbeda, teman kelompok, atau dosen penguji **tanpa deploy ke server**:
1. Terminal 1 — jalankan web server:
   ```powershell
   python app.py
   ```
2. Terminal 2 — buat tunnel gratis dengan Cloudflare Tunnel (`cloudflared`) atau ngrok:
   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```
   *(atau `ngrok http 8000`)*
3. Salin link `https://...trycloudflare.com` (atau `https://...ngrok-free.app`) yang muncul. Link tersebut bisa dibuka langsung dari HP/browser mana pun selama kedua terminal masih menyala.

### 4. Upload ke GitHub & Deploy Gratis 24/7 (Render.com / Railway)
Repository tujuan: `https://github.com/Alteza7/portobagusdanskillmantap.git`

File `.gitignore` sudah dikonfigurasi untuk melindungi file sensitif (`.env`, `credentials/*.json`, `data/db.json`, `data/cache/*`, `output/*`) agar tidak ikut ter-upload ke GitHub. Untuk upload seluruh kode dari folder `portobagusdanskilmantap/`:

```powershell
cd ".\portobagusdanskilmantap"
git init
git branch -M main
git add .
git commit -m "Initial commit portobagusdanskillmantap web platform"
git remote add origin https://github.com/Alteza7/portobagusdanskillmantap.git
git push -u origin main
```

Lalu untuk menjadikan web aktif **online 24/7**:
1. Buka [Render.com](https://render.com) (atau [Railway](https://railway.app)) → **New Web Service** → pilih repo `Alteza7/portobagusdanskillmantap`.
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python app.py` (otomatis terbaca juga dari `Procfile`)
2. Masukkan **Environment Variables** di dashboard cloud sesuai isi `.env` kamu:
   - `GROQ_API_KEY`
   - `GROQ_MODEL` (`openai/gpt-oss-120b`)
   - `JSONRESUME_API_KEY`
   - `GOOGLE_SHEET_ID` (`1VJY2eZPfEQJQI2cIZTFN4dQMgBniGU0AEElmilG0v_o`)
   - `GOOGLE_APPS_SCRIPT_URL`
3. **Data tetap aman & persisten:** saat server cloud baru menyala tanpa file lokal `data/db.json`, aplikasi otomatis menarik data terbaru dari Google Sheets via Apps Script, dan setiap perubahan dari web otomatis di-push kembali ke Spreadsheet.

---

## Struktur Direktori

```
portobagusdanskilmantap/
├── app.py                        # HTTP web server + REST API (/api/*)
├── Procfile                      # Start command untuk deploy cloud (Render/Railway)
├── .env                          # API keys, ID Google Spreadsheet, & URL Apps Script
├── .env.example                  # Template konfigurasi
├── requirements.txt              # Dependensi Python
├── backend/
│   ├── config.py                 # Loader .env, path, dan klasifikasi target industri
│   ├── ai_service.py             # Groq AI (summary, highlights, skills, advisor) & JSON Resume publish
│   ├── interview_engine.py       # Mesin wawancara AI terstruktur per sesi
│   ├── render_portfolio.py       # Renderer HTML tema Government Standard & PDF (Edge/Chrome headless)
│   ├── scraper.py                # Scraper Class Central (robots.txt + cache + jeda sopan)
│   └── sheets_db.py              # Adaptor database Google Sheets + cache lokal data/db.json
├── data/
│   ├── courses_seed.json         # Seed 96 kursus awal
│   └── db.json                   # Cache database lokal (terbentuk otomatis)
├── credentials/                  # Tempat opsional service_account.json untuk gspread
├── scripts/
│   └── google_apps_script.gs     # Script sinkronisasi 2-arah via Google Apps Script
├── static/
│   ├── index.html
│   ├── styles.css
│   └── app.js
└── output/                       # Hasil export sementara (PDF/HTML)
```

---

## Sinkronisasi Database Google Sheets

Aplikasi terhubung ke Spreadsheet:
`https://docs.google.com/spreadsheets/d/1VJY2eZPfEQJQI2cIZTFN4dQMgBniGU0AEElmilG0v_o/edit`

Ada **3 mode** yang didukung otomatis oleh `backend/sheets_db.py`:

### 1. Mode Apps Script (`apps_script` — Direkomendasikan, 1 menit)
Untuk sinkronisasi **baca & tulis 2-arah otomatis**:
1. Buka Google Spreadsheet kamu → **Extensions → Apps Script**.
2. Salin seluruh isi `scripts/google_apps_script.gs`, tempel menggantikan kode default, lalu Save.
3. Klik **Deploy → New deployment → Web app**:
   - *Execute as*: **Me**
   - *Who has access*: **Anyone**
4. Salin URL Web App yang muncul ke variabel `GOOGLE_APPS_SCRIPT_URL=...` di `.env`, lalu restart `python app.py`.

### 2. Mode Service Account (`gspread`)
1. Buat Service Account di Google Cloud Console (aktifkan Google Sheets API).
2. Download JSON key sebagai `credentials/service_account.json`.
3. Bagikan (*Share* sebagai **Editor**) Google Spreadsheet ke `client_email` yang tertera di file JSON tersebut.

### 3. Mode Fallback (`public_read_local_cache`)
- Bekerja tanpa kredensial tambahan: semua perubahan tersimpan di `data/db.json` dan **Pull dari Google Sheets** membaca tab publik Spreadsheet.

---

## Publikasi Halaman Portofolio Statis ke GitHub Pages

1. Buka menu **AI Portofolio → Preview & Cetak**.
2. Klik **Download HTML (GitHub Pages)** untuk mengunduh file `index.html`.
3. Upload `index.html` ke repository `<username>.github.io` di GitHub dan aktifkan GitHub Pages.
