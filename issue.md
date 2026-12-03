# ISSUE.md — Panduan Tahapan Pengerjaan (Low-Code)

Panduan kerja bertahap untuk programmer junior dan agen AI.
Baca `AGENTS.md` dan `PLAN.md` terlebih dahulu.

> **Cara kerja wajib:**
> 1. Kerjakan **SATU tahap per permintaan** pengguna. Jangan lompat ke tahap berikutnya.
> 2. Sebelum menulis kode pada tahap tersebut, tulis rencana singkat dan tunggu persetujuan pengguna.
> 3. Semua logika pembuat PDF dan perhitungan wajib ada di dalam folder `core/`.
> 4. Folder `gui/` hanya memanggil fungsi dari `core/` dan menyimpan hasil ke folder `Downloads` pengguna.
> 5. Setelah selesai satu tahap, jalankan `pytest` dan laporkan hasilnya apa adanya.

---

## Status Tahapan Sebelumnya (SELESAI)

- [x] **Tahap 1 — Perbaiki Posisi Kotak Form di `core/form_profile.py`**
- [x] **Tahap 2 — Perbaiki Pembacaan Scanner di `core/scanner.py`**
- [x] **Tahap 3 — Lengkapi Pembacaan Excel Kunci & Keamanan Teks PDF di `core/`**
- [x] **Tahap 4 — Revisi Seluruh Folder `tools/` (Hanya 3 File & Murni Memakai `core/`)**
- [x] **Tahap 5 — Tambah Fungsi Template Excel & Export Analisis `.xlsx` di `core/`**
- [x] **Tahap 6 — Bangun Kerangka GUI & Fitur 1 (Tab Generate Soal)**
- [x] **Tahap 7 — Bangun Fitur 2 di GUI (Scan Otomatis vs Manual & Export Analisis `.xlsx`)**
- [x] **Tahap 8 — Preview Aplikasi GUI & Uji Menyeluruh (`main.py`)**
- [x] **Tahap 9 — Buat Generator PDF Detail Jawaban Murid di `core/report_pdf.py`**
- [x] **Tahap 10 — Hubungkan PDF Detail Murid ke GUI Fitur 2 & Simpan ke `Downloads`**
- [x] **Tahap 11 — Buat Skrip Google Spreadsheet & Dashboard Otomatis (`docs/`)**
- [x] **Tahap 12 — Buat Modul Pengirim Data di Backend (`core/gsheets_uploader.py`)**
- [x] **Tahap 13 — Hubungkan Upload Otomatis ke Fitur 2 (`gui/app.py`)**
- [x] **Tahap 14 — Format Tanggal Ujian & Pembaruan Payload Upload (`core/`)**
- [x] **Tahap 15 — Perbarui Skrip Google Spreadsheet, `setup()`, & Tracking Parent-Child (`docs/google_apps_script.gs`)**
- [x] **Tahap 16 — Perbarui Tampilan `docs/index.html` (Gabung KPI Card, Detail Card, Review & Silsilah Kode Soal)**

---

## Fitur Tambahan — Laporan PDF Detail Jawaban per Murid

**Kebutuhan Baru pada Fitur 2 (Analisis Lembar Jawaban):**
Selain menghasilkan file **Analisis Soal (`.xlsx`)**, sistem wajib menghasilkan **1 file PDF tambahan** yang berisi **detail hasil jawaban dan kunci jawaban dari setiap murid/lembar jawaban** yang dipindai.

### Format Isi PDF Detail Jawaban Murid
Seluruh lembar jawaban murid digabung ke dalam **1 file PDF**. Untuk setiap murid, tampilkan **3 Section** berurutan:

1. **Section 1 — Informasi Murid**
   - `ID Number` (ID Peserta hasil scan)
   - `Tanggal` (Tanggal ujian hasil scan)
   - `Exam Code` (`A` atau `B`)
   - `Course Code` (Kode kursus)
2. **Section 2 — Informasi Detail Soal (Nomor 1 s/d N)**
   - Tabel rincian jawaban dari Nomor 1 sampai Nomor N dengan 5 kolom:
     - `Nomor Soal` (`1` s/d `N`)
     - `Question Code` (Kode unik soal)
     - `Jawaban Murid` (Huruf yang dipilih murid: `A`/`B`/`C`/`D`, atau `-` jika kosong)
     - `Kunci Jawaban` (Huruf kunci yang benar)
     - `Status` (`Benar` atau `Salah`)
3. **Section 3 — Informasi Final (Hasil Akhir)**
   - `Jumlah Benar` (berapa soal yang benar)
   - `Jumlah Salah` (berapa soal yang salah)
   - `Nilai` (skor akhir 0–100, buatkan 2 koma di belakang cnth:76.65)

> **Aturan Kerapian Halaman (Wajib):**
> - Setiap murid **wajib dimulai pada halaman baru** (`PageBreak` di akhir tiap murid).
> - Jika rincian satu murid memakan lebih dari 1 halaman (misalnya lanjut setengah halaman di lembar berikutnya), maka **murid berikutnya tetap harus dimulai di halaman baru selanjutnya**. Jangan pernah memulai Section 1 murid berikutnya di tengah-tengah halaman.

---

## Tahapan Pengerjaan Fitur Tambahan

### Tahap 9 — Buat Generator PDF Detail Jawaban Murid di `core/report_pdf.py`

**Tujuan:** Menambahkan fungsi pembuat 1 file PDF gabungan yang memuat 3 section (Informasi Murid, Tabel Detail Soal 1–N, dan Informasi Final) untuk setiap lembar jawaban peserta.

**File yang diubah:**
- `core/report_pdf.py`
- `core/__init__.py`
- `tests/test_fase5.py`

**Langkah pengerjaan:**
1. Buat fungsi baru `generate_student_details_pdf(exam_a, exam_b, sheets_a, sheets_b, output_pdf_path, progress_callback=None)` di `core/report_pdf.py`.
2. Untuk setiap lembar peserta (dari `sheets_a` lalu `sheets_b`), cocokkan dengan urutan soal dan kunci jawaban pada set masing-masing (`exam_a` untuk Set A, `exam_b` untuk Set B), lalu hitung skornya menggunakan `calculate_sheet_score()` dari `core/analyzer.py`.
3. Susun elemen PDF (ReportLab) per murid dengan urutan:
   - **Section 1**: Tabel/kotak ringkas berisi `ID Number`, `Tanggal`, `Exam Code (A/B)`, dan `Course Code`.
   - **Section 2**: Tabel detail nomor `1` s/d `N` berisi `Nomor Soal`, `Question Code`, `Jawaban Murid`, `Kunci Jawaban`, dan `Status (Benar/Salah)`.
   - **Section 3**: Kotak ringkasan akhir berisi `Jumlah Benar`, `Jumlah Salah`, dan `Nilai`.
   - Tambahkan **`PageBreak()`** setiap selesai satu murid agar murid berikutnya selalu mulai di awal halaman baru.
4. Gunakan `_esc()` pada semua teks yang masuk ke `Paragraph` agar aman dari karakter `<`, `>`, `&`.
5. Daftarkan `generate_student_details_pdf` di `core/__init__.py`.

**Cara mengetes:**
- Tambahkan tes unit di `tests/test_fase5.py` menggunakan 3 lembar jawaban dummy, lalu periksa bahwa file PDF terbentuk, teks ke-3 section muncul untuk tiap murid, dan jumlah halamannya sesuai (tiap murid mulai di halaman baru).
- Jalankan `pytest tests/test_fase5.py -v`.

---

### Tahap 10 — Hubungkan PDF Detail Murid ke GUI Fitur 2 & Simpan ke `Downloads`

**Tujuan:** Membuat tombol proses analisis di GUI Fitur 2 otomatis menghasilkan file analisis soal (`.xlsx`) sekaligus file PDF detail jawaban per murid (`.pdf`) ke folder `Downloads` pengguna.

**File yang diubah:**
- `gui/app.py` *(hanya bagian fungsi `action_export_analysis_feature2` dan pesan log/notifikasi; jangan ubah tema tampilan GUI)*
- `tests/test_gui_logic.py`

**Langkah pengerjaan:**
1. Di `gui/app.py` pada fungsi `action_export_analysis_feature2()`:
   - Hasilkan file 1: `Laporan_Analisis_<CourseCode>.xlsx` (hasil analisis persentase soal & highlight `> 90%` / `< 50%`) menggunakan `generate_analysis_report_excel()`.
   - Hasilkan file 2: `Hasil_Jawaban_Siswa_<CourseCode>.pdf` (detail 3 section per murid dengan `PageBreak` antar murid) menggunakan `generate_student_details_pdf()`.
   - Simpan kedua file tersebut langsung ke folder **`Downloads`** pengguna.
2. Perbarui teks log dan pop-up informasi selesai di `_on_run_feature2_click()` agar menampilkan nama kedua file yang tersimpan di `Downloads`.
3. Jangan mengubah desain, warna, atau tata letak widget tampilan Corporate di `gui/app.py`.

**Cara mengetes:**
- Perbarui dan jalankan `pytest tests/test_gui_logic.py -v` untuk memastikan kedua file (`.xlsx` analisis soal dan `.pdf` detail jawaban tiap murid) terbentuk di folder tujuan.
- Jalankan `pytest -v` keseluruhan.


---

## Fitur Tambahan 2 — Integrasi Otomatis ke Dashboard Google Spreadsheet

**Kebutuhan Baru:**
Setiap kali proses analisis di **Feature 2** selesai, seluruh data hasil analisis butir soal otomatis dikirim ke **Google Spreadsheet** (tanpa perlu menambah checkbox di tampilan GUI). Spreadsheet memiliki `Dashboard` yang menghitung berapa kali tiap `Question Code` pernah keluar lintas ujian, menghitung rata-rata akumulasi keberhasilannya (`Cumulative Rate %`), memberi highlight warna (`>90%` hijau, `<50%` merah muda), dan otomatis menaruh semua soal berstatus `Review Question` di baris paling atas.

> **3 Aturan Pengaman Wajib:**
> 1. **Prioritas File Lokal (Anti-Crash saat Offline):** 3 file laporan di `Downloads` wajib selesai disimpan lebih dulu sebelum kirim ke Google Sheets. Jika internet mati atau gagal kirim, aplikasi tidak boleh berhenti/error—cukup catat statusnya di *Activity Log*.
> 2. **`Question Code` Format Teks Murni (*Plain Text*):** Kolom `Question Code` berisi kombinasi huruf dan angka, sehingga wajib diformat sebagai teks biasa (`@`) agar tidak berubah otomatis menjadi angka/tanggal.
> 3. **Hitung Ulang & Urutkan Otomatis:** Setiap ada data baru masuk, `Dashboard` dihitung ulang dari log data mentah dan otomatis mengurutkan baris `Review Question` ke paling atas.

### Tahap 11 — Buat Skrip Google Spreadsheet & Dashboard Otomatis
- **File yang dibuat:**
  - `docs/google_apps_script.gs`
  - `docs/SETUP_GOOGLE_SHEETS.md`
- **Langkah pengerjaan:**
  1. Buat fungsi `doPost(e)` untuk menerima kiriman JSON hasil analisis seluruh butir soal dari aplikasi.
  2. Simpan seluruh baris soal ke **Sheet 1: `Raw_Analysis_Log`** dengan format teks biasa (`@`) pada `Question Code`.
  3. Kelompokkan seluruh isi `Raw_Analysis_Log` berdasarkan `Question Code` ke **Sheet 2: `Dashboard`**, hitung `Times Appeared` dan rata-rata `Cumulative Rate (%)`.
  4. Beri status `Review Question` serta warna hijau (`>90%`) atau merah muda (`<50%`), lalu urutkan otomatis agar semua baris `Review Question` selalu berada di bagian paling atas.

### Tahap 12 — Buat Modul Pengirim Data di Backend (`core/`)
- **File yang dibuat / diubah:**
  - `core/gsheets_uploader.py`
  - `core/__init__.py`
  - `tests/test_gsheets_uploader.py`
- **Langkah pengerjaan:**
  1. Sediakan konfigurasi URL Web App Google Apps Script.
  2. Buat fungsi `upload_analysis_to_gsheets(report)` memakai modul bawaan Python (`json` & `urllib.request`) tanpa menambah library eksternal.
  3. Kirim seluruh daftar `question_analyses` sebagai JSON (`question_code` bertipe `string`) dengan *timeout* aman, dan tangani kondisi offline tanpa melempar exception yang menghentikan aplikasi.
- **Cara mengetes:** Uji dengan `pytest` memakai *mock* (tanpa koneksi internet).

### Tahap 13 — Hubungkan Upload Otomatis ke Fitur 2 (`gui/`)
- **File yang diubah:**
  - `gui/app.py` *(hanya pada fungsi `action_export_analysis_feature2` dan catatan *Activity Log*; jangan ubah tema atau tata letak GUI)*
  - `tests/test_gui_logic.py`
- **Langkah pengerjaan:**
  1. Panggil `upload_analysis_to_gsheets(report)` otomatis setelah ke-3 file lokal selesai disimpan di `Downloads`.
  2. Catat hasil upload (berhasil atau gagal/offline) ke dalam **Activity Log** Feature 2.
- **Cara mengetes:** Jalankan `pytest tests/test_gui_logic.py -v` dan `pytest -v` keseluruhan.


---

## Fitur Tambahan 3 — Revisi Format Tanggal Ujian, Detail Riwayat Kemunculan, Action Review & Silsilah Parent-Child `Question Code`

### Tahap 14 — Format Tanggal Ujian & Pembaruan Payload Upload (`core/`)
- **File yang diubah:** `core/gsheets_uploader.py`, `core/report_pdf.py`, `core/report_excel.py`, `core/__init__.py`, `gui/app.py`, `tests/test_fase5.py`, `tests/test_gsheets_uploader.py`, `tests/test_gui_logic.py`.
- **Langkah pengerjaan:**
  1. Konversi 6 digit `DATE` hasil scan lembar jawaban (`DDMMYY`, contoh `241126`) menjadi **`DD MMMM YYYY`** (`24 November 2026`) pada PDF *Student Answer Results* dan Excel *Participant Summary* (jika kosong/`?`, tampil `-`).
  2. Kirim **`date_of_exam`** dalam format bulan singkat **`DD MMM YYYY`** (`24 Nov 2026`) ke Google Spreadsheet (diambil dari tanggal ujian terbanyak yang valid pada lembar jawaban peserta; *fallback* ke tanggal hari pemindaian bila kosong).
  3. Hapus pengiriman field `course_code` dari payload JSON Google Spreadsheet.

### Tahap 15 — Perbarui Skrip Google Spreadsheet, `setup()`, & Tracking Parent-Child (`docs/google_apps_script.gs`)
- **File yang diubah:** `docs/google_apps_script.gs`, `docs/SETUP_GOOGLE_SHEETS.md`, `tests/test_gsheets_uploader.py`.
- **Langkah pengerjaan:**
  1. Perbarui `setup()` agar menyiapkan 3 sheet (`Dashboard`, `Raw_Analysis_Log`, dan `Review_History`) tanpa kolom `Course Code` / `Last Course Code`, serta mengubah kolom waktu menjadi **`Date of Exam` (`DD MMM YYYY`)**.
  2. Terapkan syarat muncul **`>= 3 kali`** dan rate `<50%` / `>90%` (serta belum masuk `Review_History`) untuk status **`Review Question`** di paling atas; jika sudah di-review statusnya menjadi **`Reviewed`**.
  3. Tambahkan fungsi simpan review (`Parent Question Code` $\rightarrow$ `New Question Code` + `Review Note`) dan sertakan daftar riwayat tanggal kemunculan + silsilah kode soal pada `getDashboardData()`.

### Tahap 16 — Perbarui Tampilan `docs/index.html` (Gabung KPI Card, Detail Card, Review & Silsilah Kode Soal)
- **File yang diubah:** `docs/index.html`, `tests/test_gsheets_uploader.py`.
- **Langkah pengerjaan:**
  1. Gabungkan kartu KPI *Review Questions* dan *Highlight Breakdown* menjadi 1 kartu 2 baris (atas & bawah).
  2. Hapus kolom `Last Course Code` dan ubah kolom terakhir menjadi **`Date of Exam` (`DD MMM YYYY`)**.
  3. Tambahkan **Detail Card** saat baris soal diklik: menampilkan riwayat pernah muncul berapa kali & di tanggal berapa saja, silsilah *Parent / Child Question Code*, serta tombol **`Review` $\rightarrow$ `New Question Code` + `Note` $\rightarrow$ `Submit`** yang mengubah status menjadi **`Reviewed`**.
