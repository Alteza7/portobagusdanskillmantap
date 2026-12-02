Opsional (untuk sinkronisasi 2-arah via gspread):
1. Buat Service Account di Google Cloud Console & aktifkan Google Sheets API.
2. Download JSON key, letakkan di folder ini sebagai: service_account.json
3. Share Google Spreadsheet kamu (Editor) ke alamat client_email dari JSON tersebut.

Alternatif lebih cepat (tanpa Google Cloud Console):
Gunakan scripts/google_apps_script.gs sebagai Web App dan tempel URL-nya ke GOOGLE_APPS_SCRIPT_URL di file .env.
