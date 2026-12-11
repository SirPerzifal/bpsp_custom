# Panduan UAT & Pelatihan Modul Accounting (Addendum)
**PT Bangun Prima Sejati Propertindo (BPSP) — Odoo 19 (`bpsp_custom`)**

Dokumen ini adalah **pelengkap (addendum)** dari dokumen training utama [`BPSP_Panduan_UAT_dan_Pelatihan.pdf`](file:///Volumes/SSD-R-V-GEN/odoo19/BPSP_Panduan_UAT_dan_Pelatihan.pdf) khusus untuk membahas **9 poin feedback Accounting** saat sesi UAT hari ini.

---

## Ringkasan Status 9 Poin Accounting

| No | Poin Feedback | Status | Output / Lokasi di Odoo |
|---|---|---|---|
| **1** | Format hardfile Voucher Pembayaran, Voucher Penerimaan, & Invoice DOCX | **Selesai** | Print Voucher (QWeb) & `Cetak Invoice (DOCX)` |
| **2** | Notifikasi saat Due Date dekat | **Selesai** | Daily Cron + To-Do Activity pada Invoice / Bill |
| **3** | Kode bank di Payment & penomoran Bulan/Tahun + reset per bulan | **Selesai** | `{seq:03d}/{code}/{year}/{month_roman}` |
| **4** | Invoice Description perlu configurable | **Selesai** | `Settings → Invoicing → BPSP Accounting` + `Perihal` |
| **5** | Invoice ada notifikasi warning jatuh tempo | **Selesai** | Daily Cron + To-Do Activity pada Invoice / Bill |
| **6** | Output cetak Invoice diubah ke format `.docx` (bukan PDF) | **Selesai** | Tombol `Cetak Invoice (DOCX)` di Customer Invoice |
| **7** | Rounding di subtotal, tanpa angka di belakang koma | **Perlu Konfirmasi Klien** | Lihat Bagian 5 (Pertanyaan UAT) |
| **8** | Report template (Voucher & Invoice) | **Selesai** | Tercakup di poin #1 & #6 |
| **9** | Input besar pembulatan & note (note tidak dimunculkan di report) | **Perlu Konfirmasi Klien** | Lihat Bagian 5 (Pertanyaan UAT) |

---

## Persiapan Sebelum Demo UAT (Konfigurasi Awal)

Buka **Settings → Invoicing → BPSP Accounting**:
1. **Payment number pattern**: default `{seq:03d}/{code}/{year}/{month_roman}` (contoh hasil: `001/BKT1/2026/XI`).
2. **Due date reminder (days before)**: default `7` (To-Do Activity otomatis muncul 7 hari sebelum tanggal jatuh tempo; isi `0` jika ingin menonaktifkan).
3. **Invoice letter (DOCX)**:
   - **City**: misalnya `Batam` (dicetak sebelum tanggal surat).
   - **Opening text**: paragraf pembuka surat tagihan (sudah ada teks default resmi, bisa diubah per company).
   - **Closing text**: paragraf penutup surat tagihan.
   - **Diperiksa Oleh**, **Disetujui Oleh**, **Diterima Oleh**: nama penandatangan yang tampil di 4 kotak tanda tangan paling bawah (kotak *Dibuat Oleh* otomatis memakai nama user yang mencetak / login).
4. **Journal Bank (`Invoicing → Configuration → Journals`)**:
   - Pastikan **Short Code** setiap jurnal bank sudah sesuai kode voucher yang diinginkan klien (misalnya `BKT1`, `BOF`, `BCA`).

---

## Bagian 1 — Penomoran Payment & Reset Bulanan (Poin #3)

### Cara Penggunaan:
1. Buka **Invoicing / Accounting → Customers → Payments** (penerimaan) atau **Vendors → Payments** (pembayaran).
2. Buat Payment baru, pilih **Journal** bank (misalnya kode `BKT1`), isi **Date** (misalnya `02/11/2026`), **Partner**, dan **Amount**.
3. Klik **Confirm** / **Post**.

### Hasil yang Ditunjukkan ke Klien:
- Nomor Payment otomatis terbentuk dengan format **`001/BKT1/2026/XI`**.
- Payment kedua di bulan dan jurnal yang sama menjadi **`002/BKT1/2026/XI`**.
- Jika tanggal masuk bulan baru (misalnya Desember 2026), nomor otomatis reset kembali ke **`001/BKT1/2026/XII`**.
- Jurnal bank lain (misalnya `BOF`) memiliki counter sendiri yang juga mulai dari **`001/BOF/2026/XI`**.

---

## Bagian 2 — Cetak Voucher Pembayaran & Voucher Penerimaan (Poin #1 & #8)

### Cara Penggunaan:
1. Pada form **Payment**, isi field tambahan di bawah **Memo**:
   - **Project** (`bpsp_project_id`) → muncul di baris `Proyek : ...`
   - **Check / BG No.** (`bpsp_check_number`) → muncul di `Cek / BG No` & kolom tabel
   - **Check Date** (`bpsp_check_date`, khusus *Outbound / Pembayaran*) → muncul di kolom `Tgl Cek`
   - **Receipt No.** (`bpsp_receipt_number`, khusus *Inbound / Penerimaan*) → muncul di kolom `No. Kwit.`
2. Klik menu **Print → Voucher Pembayaran / Penerimaan**.
3. **Cetak Gabungan (Multi-Select)**: dari tampilan List View Payment, centang beberapa baris payment untuk partner & tipe yang sama, lalu klik **Print → Voucher Pembayaran / Penerimaan** agar tercetak dalam satu voucher dengan beberapa baris rincian.

### Poin yang Ditunjukkan ke Klien:
- **Outbound (Pembayaran)**: tema warna **merah/pink** dengan judul **VOUCHER PEMBAYARAN**, kolom `No. | Keterangan | No. Cek | Tgl Cek | Jumlah`.
- **Inbound (Penerimaan)**: tema warna **biru** dengan judul **VOUCHER PENERIMAAN**, kolom `No. | Keterangan | No. Kwit. | Jumlah`.
- Baris minimal **7 baris** (jika kurang, otomatis diisi baris kosong sesuai hardfile; jika lebih dari 7, tabel memanjang ke bawah).
- **Terbilang** otomatis dalam bahasa Indonesia (tanpa desimal).
- **4 kotak tanda tangan** di bagian bawah: `Dibuat Oleh :`, `Disetujui Oleh :`, `Dibukukan Oleh :`, `Diterima Oleh :`.

---

## Bagian 3 — Notifikasi Jatuh Tempo Invoice & Bill (Poin #2 & #5)

### Cara Kerja:
- Sistem menjalankan **Scheduled Action** harian (`BPSP: Due Date Reminder` / `_cron_bpsp_due_date_reminder`).
- Untuk setiap **Customer Invoice** atau **Vendor Bill** yang berstatus **Posted** dan masih belum lunas (`not_paid` / `partial`), jika `invoice_date_due <= hari ini + Due date reminder (days before)`, sistem otomatis membuat **To-Do Activity** pada dokumen tersebut dan menandainya agar tidak dibuat ganda.

### Cara Demo saat UAT:
1. Buat & Post 1 Customer Invoice (atau Vendor Bill) dengan **Due Date** 2–3 hari ke depan.
2. Buka **Settings → Technical → Automation → Scheduled Actions**, cari **BPSP: Due Date Reminder**, lalu klik **Run Manually** (atau tunjukkan bahwa cron berjalan otomatis setiap hari).
3. Refresh Invoice/Bill tersebut → di bagian chatter / activity muncul **To-Do Activity** pengingat jatuh tempo.

---

## Bagian 4 — Invoice Description & Cetak Invoice `.docx` (Poin #4, #6, #8)

### Cara Penggunaan:
1. Buka **Invoicing → Customers → Invoices**, buat/buka Customer Invoice.
2. Isi field tambahan:
   - **Perihal** (`bpsp_subject`): judul perihal surat tagihan.
   - **SPK** (`bpsp_spk_id`): pilih SPK terkait (satu SPK bisa ditagih beberapa kali, misalnya per blok/termin).
3. Isi **Invoice Lines** (pekerjaan, satuan, qty/luasan, harga satuan).
4. Klik tombol **`Cetak Invoice (DOCX)`** di header form.

### Hasil yang Ditunjukkan ke Klien:
- Sistem mengunduh file **`.docx`** (bukan PDF) sesuai format `Contoh INV.docx` sehingga tim finance masih bisa melakukan penyesuaian akhir di Word bila perlu.
- Header memakai **kop surat perusahaan** (logo, nama PT, alamat, telepon, email) + garis pemisah.
- Isi surat menampilkan **Invoice No.**, **Perihal**, **Kepada Yth.**, **Opening Text** (dari Settings), **Proyek / Pekerjaan / Nomor SPK**, tabel 6 kolom (`No.`, `Item Pekerjaan`, `Satuan`, `Luasan`, `Harga Satuan`, `Jumlah`), **Total**, **Pajak (2%)** (tetap 2%), **Net**, **Closing Text**, **Kota + Tanggal**, dan **4 kotak tanda tangan berbingkai** (`Dibuat Oleh`, `Diperiksa Oleh`, `Disetujui Oleh`, `Diterima Oleh`).

---

## Bagian 5 — Poin Konfirmasi Klien di UAT (Poin #7 & #9)

Gunakan daftar pertanyaan singkat ini saat sesi UAT untuk mengunci spesifikasi poin **#7** dan **#9**:

1. **Poin #7 — Rounding Subtotal & Tanpa Angka di Belakang Koma:**
   - Apakah seluruh transaksi **IDR** di Odoo memang ingin diset **0 desimal** (tidak ada sen/koma sama sekali di seluruh sistem), atau hanya pembulatan pada **subtotal baris Invoice/Bill**?
   - Jika ada angka desimal dari perkalian Qty × Harga Satuan, apakah pembulatan yang diinginkan **standar (half-up)**, **bulat ke bawah (floor)**, atau **bulat ke atas (ceil)**?
2. **Poin #9 — Besar Pembulatan & Note Pembulatan (Tidak Dicetak di Report):**
   - Apakah input **Nominal Pembulatan** (misalnya `+500` atau `-500`) dan **Catatan Pembulatan** diinginkan ada langsung di form **Customer Invoice & Vendor Bill**?
   - Saat Invoice/Bill di-**Post**, nominal pembulatan tersebut harus masuk ke **akun COA** mana (misalnya *Beban/Pendapatan Pembulatan* yang bisa di-setting per company)?
   - Catatan pembulatan hanya disimpan di form Odoo (internal/audit) dan **tidak dimunculkan** di file `.docx` maupun PDF, betul?
