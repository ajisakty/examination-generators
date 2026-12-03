# Setup Guide — Google Spreadsheet Dashboard

Panduan singkat untuk menghubungkan aplikasi **Exam Generator** ke Google Spreadsheet tujuan Anda beserta Web Dashboard-nya.

---

## Langkah 1 — Buat Google Spreadsheet Baru
1. Buka [Google Sheets](https://sheets.google.com) dan buat sebuah Spreadsheet baru (misalnya beri nama: **`Exam Question Bank Dashboard`**).

## Langkah 2 — Pasang Skrip & Jalankan `setup()` (Cukup 1x)
1. Di menu atas Google Spreadsheet, klik **Extensions** $\rightarrow$ **Apps Script**.
2. Hapus kode kosong di file `Code.gs`, lalu salin (**Copy**) seluruh isi [`docs/google_apps_script.gs`](./google_apps_script.gs) dan tempel (**Paste**) ke dalamnya.
3. *(Opsional — Web Dashboard di Google)*:
   - Klik tombol **`+`** (*Add a file*) $\rightarrow$ pilih **HTML** $\rightarrow$ beri nama persis **`index`**.
   - Salin seluruh isi [`docs/index.html`](./index.html) ke dalamnya.
4. Klik ikon **Save** (`Ctrl + S`).
5. Di bar atas editor Apps Script, pilih fungsi **`setup`** pada dropdown di sebelah tombol **Run**, lalu klik **Run**:
   - Berikan izin akses (*Review permissions $\rightarrow$ Advanced $\rightarrow$ Allow*).
   - Fungsi `setup()` otomatis membuat **3 tab baku** dengan format *Plain Text* (`@`) pada seluruh kolom kode dan tanggal:
     1. **`Dashboard`** (`Question Code`, `ATA`, `Answer Key`, `Times Appeared`, `Cumulative Rate (%)`, `Status`, `Date of Exam`, `Parent Code`, `Replaced By`)
     2. **`Raw_Analysis_Log`** (riwayat kemunculan tiap soal per `Date of Exam`)
     3. **`Review_History`** (catatan hasil review Manager Exam & pelacakan `Parent Question Code` $\rightarrow$ `New Question Code`)

## Langkah 3 — Deploy Menjadi Web App URL
1. Klik **Deploy** $\rightarrow$ **New deployment** *(atau **Manage deployments $\rightarrow$ Edit $\rightarrow$ New version** jika memperbarui skrip lama)*.
2. Pilih tipe **Web app** dengan pengaturan:
   - **Execute as**: **`Me`**
   - **Who has access**: **`Anyone`** / **`Siapa saja`** *(bukan "Anyone with Google account")*
3. Klik **Deploy**, lalu salin link `/exec` ke dalam [`assets/gsheets_config.json`](../assets/gsheets_config.json).
