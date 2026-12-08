# Lembar Kuesioner & Panduan Wawancara Akuntansi - Bu Lili (PT BPSP)
**Panduan Wawancara Alignment Kebutuhan Modul Akuntansi Odoo 19 & SOP Finansial BPSP**

- **Pewawancara:** Raffi (Implementer Odoo)
- **Narasumber:** Bu Lili (Head of Finance & Accounting PT BPSP)
- **Tujuan:** Mengunci alur akuntansi riil di BPSP agar konfigurasi Odoo 19 presisi, sesuai SAK Indonesia, dan minim custom.

---

## Draf Pesan Pengantar (WhatsApp / Email)

```text
Selamat sore Bu Lili, saya Raffi, Bu, yang bertanggung jawab atas pengembangan sistem Odoo BPSP. 🙏🏻

Mungkin besok pagi kita bisa meluangkan sedikit waktu untuk berdiskusi santai mengenai kebutuhan dan alur akuntansi di perusahaan Ibu.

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

## Lembar Catatan Detail Wawancara (Untuk Raffi Selama Diskusi)

### Topik 1: Pengadaan Material & Pembayaran Supplier
| Pertanyaan Kunci | Opsi Jawaban Lapangan | Implikasi di Odoo 19 | Catatan Hasil Wawancara Bu Lili |
|---|---|---|---|
| **Kapan supplier biasanya dibayar?** | (A) Bayar di depan (Full Payment di muka)<br>(B) Bayar DP dulu, sisa saat barang tiba<br>(C) Tempo / Kredit (Setelah invoice & barang tiba) | Jika (A) atau (B), gunakan alur **Vendor Advance Payment / Prepayment** atau akun clearing **Stock Interim Received** agar aset stok tidak naik sebelum surat jalan divalidasi. | `[ ]` |
| **Kapan persediaan material resmi diakui sebagai aset di Neraca?** | (A) Saat uang keluar / invoice dibayar<br>(B) Hanya saat barang fisik tiba di gudang proyek (ada tanda tangan Surat Jalan) | Jawaban klien adalah **(B)**. Konfigurasi Odoo wajib menggunakan **Automated Perpetual Valuation** dengan akun perantara. | `[ ]` |

---

### Topik 2: Akun Kas & Bank (Chart of Accounts)
| Pertanyaan Kunci | Opsi Jawaban Lapangan | Implikasi di Odoo 19 | Catatan Hasil Wawancara Bu Lili |
|---|---|---|---|
| **Berapa banyak rekening bank yang digunakan untuk proyek?** | Misal: BCA Operasional, Mandiri Proyek, Kas Kecil (Petty Cash) Lapangan | Di Odoo wajib dibuatkan masing-masing **1 Jurnal Bank/Kas** dengan **1 Akun COA unik** (misal `1-11210 Bank BCA`, `1-11220 Bank Mandiri`). Tidak boleh digabung dalam satu COA. | `[ ]` |
| **Apakah ada pemisahan kas kecil per site project?** | Ya / Tidak | Jika ya, buat Jurnal Kas per proyek agar saldo fisik kas proyek dapat direkonsiliasi mandiri. | `[ ]` |

---

### Topik 3: Fabrikasi Material & Pekerjaan Rumah (WIP / BDP)
| Pertanyaan Kunci | Opsi Jawaban Lapangan | Implikasi di Odoo 19 | Catatan Hasil Wawancara Bu Lili |
|---|---|---|---|
| **Apakah perakitan tiang pancang (besi + kawat) dicatat sebagai proses manufaktur atau langsung dibebankan?** | (A) Dicatat stok tiang pancang jadi<br>(B) Langsung dianggap pemakaian proyek | Jika (A), gunakan Odoo Manufacturing (BOM Tiang Pancang). Jika (B), material langsung dialokasikan ke nomor unit rumah. | `[ ]` |
| **Bagaimana pencatatan upah borongan / SPK Mandor?** | (A) Masuk akun Beban Langsung Proyek<br>(B) Masuk akun WIP Bangunan Unit per Blok | Menggunakan modul `bpsp_custom`: SPK line dialokasikan ke analytic account / WIP unit rumah. | `[ ]` |

---

### Topik 4: Pengakuan Pendapatan Penjualan Rumah & HPP
| Pertanyaan Kunci | Opsi Jawaban Lapangan | Implikasi di Odoo 19 | Catatan Hasil Wawancara Bu Lili |
|---|---|---|---|
| **Kapan penjualan rumah diakui sebagai Pendapatan di Laba Rugi?** | (A) Saat booking fee / DP diterima<br>(B) Saat akad kredit / PPJB lunas<br>(C) Saat serah terima fisik kunci (BAST) | Sesuai PSAK 72 / SAK EP: Pengakuan pendapatan dan HPP diakui saat Serah Terima Kunci (BAST). Pembayaran sebelumnya dicatat sebagai Uang Muka Konsumen (Kewajiban/Liabilitas). | `[ ]` |
