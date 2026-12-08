# BPSP Real Estate Developer - Odoo 19 Accounting & Costing Architecture Blueprint
**Dokumen Panduan Arsitektur Akuntansi Odoo 19, Standar Akuntansi Keuangan (SAK) Indonesia, & Alur Manufaktur/Konstruksi Perumahan**

- **Project:** BPSP Custom (`addons_custom/bpsp_custom`)
- **Industry:** Pengembang Perumahan (Real Estate / Property Developer & Construction)
- **Odoo Version:** Odoo 19.0 (Enterprise/Community)
- **Author/Lead:** Raffi (Odoo Implementation Lead)
- **Target Accounting Lead:** Bu Lili (Accounting & Finance BPSP)
- **Status:** Strategic Blueprint for Phase 2 Accounting Implementation

---

## Daftar Isi
1. [Ringkasan Eksekutif & Konteks Bisnis BPSP](#1-ringkasan-eksekutif--konteks-bisnis-bpsp)
2. [Standar Akuntansi Keuangan (SAK) Indonesia untuk Developer Properti](#2-standar-akuntansi-keuangan-sak-indonesia-untuk-developer-properti)
3. [Anglo-Saxon vs Continental Accounting di Odoo 19](#3-anglo-saxon-vs-continental-accounting-di-odoo-19)
4. [Solusi Problem Utama: Pembelian Material dengan Pembayaran Sebelum Terima Barang](#4-solusi-problem-utama-pembayaran-sebelum-terima-barang)
5. [Alur Akuntansi Manufaktur & Konstruksi (BOM & SPK)](#5-alur-akuntansi-manufaktur--konstruksi-bom--spk)
6. [Mapping Konfigurasi Odoo 19 & Chart of Accounts (COA)](#6-mapping-konfigurasi-odoo-19--chart-of-accounts-coa)
7. [Panduan Komunikasi & Kuesioner Wawancara Bu Lili](#7-panduan-komunikasi--kuesioner-wawancara-bu-lili)
8. [Rencana Uji Coba (Staging Test Cases)](#8-rencana-uji-coba-staging-test-cases)

---

## 1. Ringkasan Eksekutif & Konteks Bisnis BPSP

PT BPSP bergerak di bidang **pengembangan perumahan (house developer / real estate)**. Proses bisnis intinya mencakup:
1. **Pengadaan Material Konstruksi:** Pembelian semen, pasir, agregat, bata, besi lonjoran (*iron sticks*), kawat bendrat (*iron wire*), dll.
2. **Manufaktur Komponen Pendukung:** Fabrikasi komponen konstruksi internal, seperti tiang pancang / *peg pole* / cakar ayam dari besi lonjoran dan kawat bendrat menggunakan Bill of Materials (BOM) & Manufacturing Order (MO).
3. **Pekerjaan Konstruksi Unit Rumah:** Pembangunan unit rumah per blok/kavling berdasarkan SPK Subkontraktor / Mandor dan alokasi material dari gudang proyek.
4. **Isu Akuntansi Kritis yang Dihadapi:**
   - Klien membayar tagihan supplier (*Vendor Bill*) di muka, bahkan sebelum barang diterima secara fisik di gudang proyek (*Receipt / Surat Jalan / GRN*).
   - Di Odoo standar yang belum dikonfigurasi dengan tepat, pencatatan tagihan dan pembayaran yang mendahului penerimaan fisik dapat menyebabkan **nilai persediaan (asset) muncul di Neraca (Balance Sheet) sebelum barang divalidasi fisik oleh bagian gudang**. Klien secara tegas menolak hal ini.
   - Diperlukan kepastian apakah menggunakan metode **Anglo-Saxon** atau **Continental**, bagaimana perlakuan standar akuntansi Indonesia (SAK), serta bagaimana Odoo 19 mengelola pencatatan akrual penerimaan barang.

---

## 2. Standar Akuntansi Keuangan (SAK) Indonesia untuk Developer Properti

Di Indonesia, entitas usaha mengacu pada pilar Standar Akuntansi Keuangan yang diterbitkan oleh Ikatan Akuntan Indonesia (IAI):
1. **SAK Indonesia (Berbasis IFRS):** Untuk entitas dengan akuntabilitas publik signifikan (emiten / Tbk).
2. **SAK Entitas Privat (SAK EP - Efektif 1 Januari 2025):** Menggantikan SAK ETAP, ditujukan bagi perseroan non-publik (sebagian besar developer properti swasta menengah).
3. **SAK EMKM:** Untuk entitas mikro, kecil, dan menengah dengan format sangat sederhana.

### 2.1. Siklus Kapitalisasi Biaya Properti menurut SAK:
Pengembang perumahan **tidak boleh langsung membebankan pembelian material sebagai Beban (Expense) operasional**, melainkan harus dikapitalisasi ke dalam akun-akun aset bertahap:
- **Tanah Mentah (Raw Land):** Dicatat sebagai Persediaan Properti (bukan aset tetap jika diniatkan untuk dijual).
- **Pengembangan Lahan (Site Development & Infrastruktur):** Biaya pematangan tanah, drainase, jalan kawasan dialokasikan proporsional ke tiap blok.
- **Pekerjaan Dalam Pelaksanaan (WIP / Bangunan Dalam Konstruksi):**
  - Akun: `1-xxxx Pekerjaan Dalam Proses - Proyek Perumahan` (Work in Progress / WIP).
  - Menampung seluruh pemakaian material (semen, besi, bata) dan biaya jasa SPK Subkontraktor / upah mandor selama unit rumah masih dibangun.
- **Persediaan Rumah Siap Huni (Finished Units Inventory):**
  - Setelah unit selesai 100% dan terbit BAST Fisik Unit, saldo WIP direklasifikasi menjadi Persediaan Rumah Siap Jual.
- **Pengakuan Pendapatan & Beban Pokok Penjualan (HPP / COGS):**
  - Menurut PSAK 72 / SAK EP Bab 23: Pendapatan dan HPP diakui saat kendali diserahkan kepada konsumen (Serah Terima Kunci / BAST Konsumen / Akta Jual Beli - AJB).
  - Jurnal HPP:
    - **Debit:** `5-xxxx Beban Pokok Penjualan (HPP) - Rumah Unit`
    - **Credit:** `1-xxxx Persediaan Rumah Siap Jual`

---

## 3. Anglo-Saxon vs Continental Accounting di Odoo 19

### 3.1. Perbedaan Konseptual
| Parameter | Anglo-Saxon Accounting | Continental (Rest of the World) |
|---|---|---|
| **Waktu Pengakuan HPP (COGS)** | HPP diakui **hanya saat barang diserahkan / dijual** kepada pelanggan. | Biaya pembelian sering langsung diakui pada akun pembelian/variasi stok saat beli. |
| **Karakteristik Akun** | Menggunakan akun penampung sementara (*Interim Stock Clearing Accounts*): *Stock Input Account* dan *Stock Output Account*. | Menggunakan akun *Stock Variation* langsung terhadap persediaan. |
| **Kesesuaian di Indonesia** | **Sangat Sesuai.** Praktik akuntansi umum di Indonesia untuk perdagangan, manufaktur, dan real estate menerapkan prinsip penandingan pendapatan dan beban (*Matching Principle*) ala Anglo-Saxon. | Kurang lazim untuk pelaporan komersial developer properti di Indonesia. |

### 3.2. Perubahan Penting di Odoo 19
> [!IMPORTANT]
> Di Odoo 19, opsi Anglo-Saxon tidak lagi berupa checkbox sederhana seperti versi lama. Odoo 19 mengatur mekanisme penilaian persediaan melalui:
> - **Perpetual (Automated at invoicing/delivery)**
> - **Periodic (Manual at closing)**
> 
> **Koreksi Mendasar:** Memilih Anglo-Saxon saja **TIDAK serta-merta menyelesaikan masalah pembayaran di muka vs penerimaan fisik**. Anglo-Saxon mengatur pengakuan beban saat penjualan, bukan saat uang muka ke pemasok. Solusinya terletak pada **alur transaksi pembelian dan akun clearing (interim)**.

---

## 4. Solusi Problem Utama: Pembayaran Sebelum Terima Barang

Kasus nyata klien BPSP:
1. PO dibuat untuk supplier material (misal Semen Rp 10.000.000).
2. Supplier menagih, klien membayar langsung via Bank/Kas.
3. Barang fisik belum datang di gudang proyek.
4. **Keinginan Klien:** Di Neraca, nilai Semen Rp 10.000.000 **tidak boleh dihitung sebagai Aset Persediaan Bahan Baku** sebelum fisik divalidasi oleh gudang.

Terdapat 2 opsi arsitektur akuntansi di Odoo 19:

### Opsi A (Standar Anglo-Saxon Automated Inventory Odoo 19 - Interim Clearing)
Pada Odoo 19 dengan *Automated Inventory Valuation*:
1. **Event 1: Validasi Vendor Bill (Sebelum Barang Datang)**
   - **Debit:** `Stock Interim (Received) / Hutang Barang Belum Diterima` (Akun Clearing / Akrual) = Rp 10.000.000
   - **Credit:** `Hutang Usaha (Accounts Payable)` = Rp 10.000.000
   *(Perhatikan: Akun Persediaan Bahan Baku BELUM terdebit. Yang terdebit adalah akun clearing penampung tagihan!)*
2. **Event 2: Pembayaran Tagihan (Register Payment)**
   - **Debit:** `Hutang Usaha (Accounts Payable)` = Rp 10.000.000
   - **Credit:** `Bank / Kas` = Rp 10.000.000
   *(Hutang Usaha lunas, uang keluar dari Bank).*
3. **Event 3: Penerimaan Barang Fisik (Validate Goods Receipt / Surat Jalan di Gudang)**
   - **Debit:** `Persediaan Bahan Baku (Stock Valuation Account)` = Rp 10.000.000
   - **Credit:** `Stock Interim (Received) / Hutang Barang Belum Diterima` = Rp 10.000.000
   *(Akun Clearing menjadi Nol (Rp 0), dan Aset Persediaan Bahan Baku RESMI bertambah di Neraca HANYA SETELAH divalidasi gudang!)*

### Opsi B (Standar SAK Indonesia: Uang Muka Pembelian / Vendor Prepayment)
Jika klien sama sekali tidak ingin mencatat Vendor Bill sebelum ada Surat Jalan / BAST Gudang:
1. **Event 1: Pembayaran Uang Muka Supplier (Vendor Deposit / Advance Payment)**
   - Dibuat dari Purchase Order via tombol *Register Advance / Prepayment*.
   - **Debit:** `Uang Muka Pembelian Supplier (Current Asset)` = Rp 10.000.000
   - **Credit:** `Bank / Kas` = Rp 10.000.000
   *(Status di Neraca adalah Tagihan/Klaim Uang Muka ke Supplier, bukan stok barang).*
2. **Event 2: Barang Fisik Diterima & Divalidasi Gudang**
   - **Debit:** `Persediaan Bahan Baku` = Rp 10.000.000
   - **Credit:** `Stock Interim (Received)` = Rp 10.000.000
3. **Event 3: Terbit Vendor Bill Definitif & Rekonsiliasi Uang Muka**
   - Vendor Bill dibuat dari PO, dialokasikan pelunasannya dari Uang Muka:
   - **Debit:** `Stock Interim (Received)` = Rp 10.000.000
   - **Credit:** `Uang Muka Pembelian Supplier` = Rp 10.000.000
   *(Semua akun clearing dan uang muka tertutup sempurna).*

---

## 5. Alur Akuntansi Manufaktur & Konstruksi (BOM & SPK)

### 5.1. Contoh Kasus Manufaktur: Tiang Pancang / Cakar Ayam (*Peg Pole*)
Komponen yang dibeli:
- Besi lonjoran (*Iron stick*): Rp 2.000.000
- Kawat bendrat (*Iron wire*): Rp 500.000

Alur di Odoo:
1. **Penerimaan Material:**
   - Masuk ke akun: `Persediaan Bahan Baku (Raw Material Inventory)` = Rp 2.500.000.
2. **Manufacturing Order (MO) / Fabrikasi Internal:**
   - Status Dalam Pengerjaan:
     - **Credit:** `Persediaan Bahan Baku` Rp 2.500.000
     - **Debit:** `Pekerjaan Dalam Proses (WIP - Manufaktur)` Rp 2.500.000
3. **Validasi Hasil Produksi (Finished Peg Pole):**
   - Selesai menjadi Tiang Pancang:
     - **Credit:** `Pekerjaan Dalam Proses (WIP - Manufaktur)` Rp 2.500.000
     - **Debit:** `Persediaan Barang Jadi / Komponen Konstruksi` Rp 2.500.000

### 5.2. Konsumsi ke Proyek Rumah (SPK Konstruksi BPSP)
Ketika Tiang Pancang dan material lain dikeluarkan ke lokasi kavling (Blok A Unit 1):
- **Debit:** `Pekerjaan Dalam Proses - Unit Blok A1 (WIP Real Estate)`
- **Credit:** `Persediaan Barang Jadi / Bahan Baku`
Biaya SPK Mandor / Subkontraktor dari modul `bpsp_custom`:
- **Debit:** `Pekerjaan Dalam Proses - Unit Blok A1 (WIP Subkon / Upah Mandor)`
- **Credit:** `Hutang Subkontraktor`

---

## 6. Mapping Konfigurasi Odoo 19 & Chart of Accounts (COA)

### 6.1. Konfigurasi Kategori Produk (Product Categories)
Untuk seluruh material konstruksi (`Semen`, `Besi`, `Bata`, dll.):
- **Costing Method:** Average Cost (AVCO) atau FIFO.
- **Inventory Valuation:** **Automated** (Perpetual).
- **Stock Valuation Account:** `1-13100 Persediaan Bahan Bangunan` (Aset Lancar).
- **Stock Input Account:** `1-13910 Penerimaan Barang Belum Ditagih / Stock Interim Received` (Aset Lancar / Akrual).
- **Stock Output Account:** `1-13920 Pengeluaran Barang Belum Ditagih / Stock Interim Delivered`.
- **Expense Account:** `5-11000 HPP Material Konstruksi` (atau diarahkan ke akun WIP saat dipakai produksi).

### 6.2. Struktur Jurnal & Buku Kas/Bank
Klien mewajibkan pemisahan rekening bank dan kas:
- **Jurnal Kas (Cash Journal):** Menggunakan COA `1-11100 Kas Operasional Proyek`.
- **Jurnal Bank (Bank Journal):** Menggunakan COA masing-masing per rekening, misal `1-11210 Bank BCA`, `1-11220 Bank Mandiri`.
- **Setiap Jurnal memiliki Akun Likuiditas unik**, tidak boleh digabung menjadi satu COA agar rekonsiliasi bank akurat.

---

## 7. Panduan Komunikasi & Kuesioner Wawancara Bu Lili

Berikut adalah draf pesan resmi dan daftar pertanyaan terstruktur untuk didiskusikan oleh Raffi bersama Bu Lili:

```text
Selamat sore Bu Lili, saya Raffi, Bu, yang bertanggung jawab atas pengembangan sistem Odoo BPSP. 🙏🏻

Mungkin besok pagi kita bisa meluangkan sedikit waktu untuk berdiskusi mengenai kebutuhan dan alur akuntansi di perusahaan Ibu.

Saya ingin memahami terlebih dahulu bagaimana tim accounting Ibu menjalankan proses pencatatan secara manual saat ini, terutama untuk beberapa kondisi operasional khusus di lapangan. Tujuannya agar saya dan tim dapat menerjemahkan alur tersebut ke dalam sistem Odoo, dan menentukan apakah alur tersebut dapat diakomodasi oleh fitur standar Odoo atau memerlukan penyesuaian khusus.

Ada beberapa poin konfirmasi yang ingin kami bahas bersama Ibu:

1. Alur Pembayaran Supplier & Material:
   Untuk pembelian material proyek (semen, pasir, besi, dll.), apakah ada kondisi di mana perusahaan membayar tagihan/faktur di muka sebelum fisik material tiba di gudang proyek? Bagaimana perlakuan uang muka (DP) dan termin pembayaran saat ini?

2. Waktu Pengakuan Aset Persediaan:
   Jika tagihan sudah dibayarkan tetapi barang belum tiba di gudang proyek, bagaimana tim akuntansi mencatatnya? Apakah nilai barang baru boleh diakui sebagai aset persediaan setelah ada Surat Jalan / Bukti Terima Gudang yang divalidasi?

3. Pengelolaan Kas & Bank (COA):
   Untuk penerimaan dan pembayaran, apakah masing-masing rekening bank dan kas proyek dipisahkan ke dalam kode akun (Chart of Accounts) tersendiri?

4. Pengolahan Komponen Manufaktur & SPK:
   Untuk material yang dirakit sendiri (misalnya tiang pancang/cakar ayam dari besi dan kawat) serta pengerjaan fisik rumah per unit/blok, bagaimana pencatatan biaya material, upah tukang (SPK mandor), dan status Pekerjaan Dalam Pelaksanaan (WIP) saat ini?

5. Format Laporan Keuangan:
   Apakah ada format standar internal untuk Neraca (Balance Sheet), Laba Rugi (Profit & Loss), dan Laporan Arus Kas yang biasa disajikan oleh tim Ibu?

Terima kasih banyak atas waktunya, Bu. Semoga besok kita bisa berdiskusi santai agar implementasi modul akuntansi ini berjalan lancar dan tepat sesuai kebutuhan Ibu.
```

---

## 8. Rencana Uji Coba (Staging Test Cases)

Sebelum masuk ke live database BPSP, langkah pengujian berikut harus dijalankan di staging:

| Test Case ID | Skenario Uji | Hasil yang Diharapkan | Validasi Neraca |
|---|---|---|---|
| **TC-ACC-01** | Vendor Bill dibuat & divalidasi sebelum barang diterima (PO -> Bill -> Receipt) | Nilai masuk ke `Stock Interim Received`, bukan `Stock Valuation`. | Aset stok tidak bertambah sebelum receipt. |
| **TC-ACC-02** | Register Payment untuk Vendor Bill TC-01 | Hutang berkurang, Kas/Bank berkurang. | Akun Hutang Rp 0, Kas/Bank berkurang. |
| **TC-ACC-03** | Validasi Goods Receipt (Penerimaan Gudang) | `Stock Valuation` didebit, `Stock Interim` dikredit (menjadi 0). | Nilai stok resmi muncul di Aset. |
| **TC-ACC-04** | Alur Advance Payment (Uang Muka Pembelian) | Pembayaran masuk ke akun Uang Muka Pemasok. | Neraca mencatat piutang uang muka. |
| **TC-ACC-05** | Manufaktur Tiang Pancang (MO Odoo) | Komponen besi & kawat terpotong, nilai berpindah ke stok Tiang Pancang. | Nilai total persediaan tetap balance. |
| **TC-ACC-06** | Pengeluaran Material ke Unit Blok Rumah (WIP) | Stok bahan berkurang, akun WIP Unit bertambah. | Neraca: Persediaan Bahan -> Persediaan WIP. |
