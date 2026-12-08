#!/usr/bin/env python3
"""Client PDF: Phase 1 enhancements after first UAT + Phase 2 Accounting timeline."""

from fpdf import FPDF

OUT = "/Volumes/SSD-R-V-GEN/odoo19/BPSP_Timeline_Phase1_dan_Phase2.pdf"
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_B = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

NAVY = (27, 58, 75)
GOLD = (176, 122, 42)
INK = (34, 34, 34)
MUTED = (90, 90, 90)
CREAM = (247, 243, 236)
GREEN = (32, 92, 64)
AMBER = (140, 90, 20)


class Doc(FPDF):
    def __init__(self):
        super().__init__(format="A4")
        self.add_font("Body", "", FONT)
        self.add_font("Body", "B", FONT_B)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(16, 16, 16)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Body", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, "PT Bangun Prima Sejati Propertindo  ·  Timeline Phase 1 & Phase 2", align="L")
        self.ln(2)
        self.set_draw_color(*GOLD)
        self.set_line_width(0.4)
        self.line(16, 12, 194, 12)
        self.ln(6)

    def footer(self):
        self.set_y(-12)
        self.set_font("Body", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, f"Dokumen internal untuk klien  ·  {self.page_no()}", align="C")

    def h1(self, text):
        self.ln(2)
        self.set_font("Body", "B", 14)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 7, text)
        self.set_draw_color(*GOLD)
        self.set_line_width(0.6)
        y = self.get_y()
        self.line(16, y, 68, y)
        self.ln(3)

    def h2(self, text):
        self.ln(1)
        self.set_font("Body", "B", 11.5)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 6, text)
        self.ln(1)

    def p(self, text):
        self.set_font("Body", "", 10.5)
        self.set_text_color(*INK)
        self.multi_cell(0, 5.3, text)
        self.ln(1.2)

    def bullet(self, text):
        self.set_font("Body", "", 10.5)
        self.set_text_color(*INK)
        x = self.get_x()
        self.cell(5, 5.3, "•")
        self.multi_cell(0, 5.3, text)
        self.set_x(x)

    def note(self, text, fill=CREAM):
        self.ln(0.5)
        self.set_fill_color(*fill)
        self.set_font("Body", "", 10)
        self.set_text_color(*INK)
        self.multi_cell(0, 5.1, text, fill=True)
        self.ln(2)

    def _table_header(self, headers, widths):
        self.set_font("Body", "B", 9)
        self.set_fill_color(*NAVY)
        self.set_text_color(255, 255, 255)
        for header, width in zip(headers, widths):
            self.cell(width, 7, header, border=0, fill=True)
        self.ln()
        self.set_font("Body", "", 9)
        self.set_text_color(*INK)

    def table(self, headers, rows, widths):
        self._table_header(headers, widths)
        fill = False
        for row in rows:
            heights = []
            for cell, width in zip(row, widths):
                lines = self.multi_cell(width, 5, cell, dry_run=True, output="LINES")
                heights.append(max(1, len(lines)) * 5)
            height = max(heights)
            if self.get_y() + height > 275:
                self.add_page()
                self._table_header(headers, widths)
            self.set_fill_color(245, 245, 245) if fill else self.set_fill_color(255, 255, 255)
            x0, y0 = self.get_x(), self.get_y()
            x = x0
            for cell, width in zip(row, widths):
                self.set_xy(x, y0)
                self.multi_cell(width, 5, cell, border=0, fill=True)
                x += width
            self.set_xy(x0, y0 + height)
            fill = not fill
        self.ln(3)


def build():
    pdf = Doc()
    pdf.add_page()

    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, 210, 72, "F")
    pdf.set_fill_color(*GOLD)
    pdf.rect(0, 72, 210, 3, "F")
    pdf.set_xy(16, 18)
    pdf.set_font("Body", "", 11)
    pdf.set_text_color(230, 220, 200)
    pdf.cell(0, 6, "PT BANGUN PRIMA SEJATI PROPERTINDO")
    pdf.set_xy(16, 30)
    pdf.set_font("Body", "B", 20)
    pdf.set_text_color(255, 255, 255)
    pdf.multi_cell(175, 8, "Timeline & Scope\nPhase 1 Enhancement + Phase 2 Accounting")
    pdf.set_xy(16, 56)
    pdf.set_font("Body", "", 10.5)
    pdf.set_text_color(230, 220, 200)
    pdf.cell(0, 6, "Dokumen untuk klien  ·  11 November 2026")

    pdf.set_xy(16, 86)
    pdf.set_text_color(*INK)
    pdf.note(
        "PENTING: Pekerjaan minggu ini (Phase 1) adalah ENHANCEMENT / perbaikan dari hasil UAT pertama. "
        "Bukan modul baru dari nol. Fitur inti Proyek–SPK–Pembelian–Gudang–Timesheet sudah ada; "
        "yang dikerjakan adalah penyesuaian proses dari feedback UAT dan voice note lapangan. "
        "Modul Accounting (invoice ke PT BCP dan vendor bill) adalah PHASE 2 — di luar scope minggu ini."
    )

    pdf.h1("1. Ringkasan timeline")
    pdf.table(
        ["Fase", "Target", "Hasil yang diharapkan"],
        [
            [
                "Phase 1 — Enhancement setelah UAT #1",
                "Selesai Jumat 13 Nov 2026 sore\nUAT ulang: Sabtu 14 Nov 2026 pagi",
                "Semua poin Phase 1 di bawah siap diuji ulang bersama klien.",
            ],
            [
                "Phase 2 — Accounting",
                "UAT paling lambat Jumat 21 Nov 2026",
                "Invoice BPSP → PT BCP (tagihan bangun unit) + Vendor Bill setelah PO. Modul Accounting standar Odoo.",
            ],
        ],
        [48, 58, 72],
    )
    pdf.table(
        ["Hari", "Tanggal", "Kegiatan"],
        [
            ["Rabu–Jumat", "11–13 Nov", "Build & uji internal Phase 1 (satu per satu). Target selesai Jumat sore."],
            ["Sabtu", "14 Nov pagi", "UAT Phase 1 bersama klien (putaran kedua setelah enhancement)."],
            ["Senin–Kamis", "17–20 Nov", "Setup & konfigurasi Accounting (Phase 2), data PT BCP, walkthrough finance."],
            ["Jumat", "21 Nov", "UAT Phase 2 Accounting bersama klien."],
        ],
        [32, 32, 114],
    )

    pdf.h1("2. Phase 1 — yang sudah selesai (baseline UAT #1)")
    pdf.p(
        "Sudah diuji pada UAT pertama: SPK (status, BoM, material, transfer ke site, PDF perjanjian & lampiran RAB), "
        "PO PDF, Anggaran vs Aktual, tenaga subkon (tab), proyek/unit/blok, gudang dasar, timesheet proyek."
    )
    pdf.bullet("Skeleton hak akses Phase 1 sudah dibuat: grup RFQ Manager dan Admin Project (bisa diubah di Settings → Users).")
    pdf.bullet("Pengaturan awal BPSP di Purchase Settings: pola nomor PO, sembunyikan .00 pada qty, PO dari RFQ saja, toleransi material.")

    pdf.h1("3. Phase 1 — poin yang masih dikerjakan minggu ini")
    pdf.p("Semua item di bawah adalah enhancement dari UAT #1 + permintaan tambahan + voice note lapangan.")

    pdf.h2("A. Dari feedback / voice note lapangan")
    items_a = [
        "SPK General (pool) lalu pecah / issue per unit–blok (contoh Blok A unit 1–10).",
        "Issue gudang terikat surat permintaan / SPK unit; aturan sisa di site vs kembali ke gudang.",
        "Kontrol stok: keluar hanya dengan konfirmasi; tidak bebas pindah site tanpa approve.",
        "Konversi satuan (pack / ikat / batang / kg) saat beli ↔ stok ↔ keluar.",
        "Toleransi sisa material (persen) — nilai diatur di Settings.",
        "Upload foto / lampiran saat konfirmasi transfer internal.",
        "Lampiran dokumen pada penerimaan barang; status jelas sudah datang / belum; opsi blokir validasi tanpa dokumen.",
    ]
    for i, t in enumerate(items_a, 1):
        pdf.bullet(f"A{i}. {t}")

    pdf.h2("B. Enhancement proses pembelian, RAB, SPK, stok")
    items_b = [
        "Tampilan quantity tanpa ,00 / .00 di belakang; harga tetap boleh desimal.",
        "Format nomor / nama PO bisa dikonfigurasi dari Settings.",
        "Alur pembelian: Buat RFQ → grup RFQ Manager setujui → sistem buat PO otomatis → grup Admin Project setujui PO → baru Confirm. Tidak boleh buat PO langsung. Seed awal: David = RFQ Manager, Elvin = Admin Project (bisa diganti/ditambah lewat grup).",
        "Tab tenaga subkon: pencatatan saja, tanpa perhitungan uang wajib.",
        "Approved RAB pada proyek = daftar baris (produk + qty). RFQ/PO yang terkait proyek: qty beli per produk tidak boleh melebihi sisa RAB yang disetujui.",
        "Addendum SPK: tombol → wizard (perihal + teks + lampiran/gambar); Cetak memilih addendum; riwayat tersimpan di database.",
        "Daftar PO: default group by product.",
        "Buat produk: hanya Admin Project; procurement tidak boleh create produk.",
        "Template export laporan stok: sudah mencakup seluruh list stok agar user tidak memilih kolom/lokasi sendiri.",
    ]
    for i, t in enumerate(items_b, 1):
        pdf.bullet(f"B{i}. {t}")

    pdf.h2("C. Serah terima Phase 1")
    pdf.bullet("Update panduan / naskah UAT untuk alur baru.")
    pdf.bullet("UAT internal selesai Jumat sore → UAT klien Sabtu pagi 14 Nov.")

    pdf.note(
        "Prinsip teknis: preferensi konfigurasi (grup & Settings), bukan hardcode nama user di kode. "
        "David dan Elvin hanya di-seed ke grup; keanggotaan bisa diubah kapan saja tanpa deploy ulang."
    )

    pdf.h1("4. Phase 2 — Accounting (setelah Phase 1)")
    pdf.p(
        "Phase 2 memakai modul Accounting Odoo yang sudah terpasang. Bukan custom SPK. "
        "UAT Phase 2 ditargetkan paling lambat 21 November 2026."
    )
    pdf.bullet("Master customer PT BCP (developer) + produk/akun analitik untuk penagihan.")
    pdf.bullet("Customer Invoice: PT Bangun Prima Sejati Propertindo → PT BCP (tagihan biaya bangun unit).")
    pdf.bullet("Vendor Bill setelah PO (penerimaan → tagihan vendor).")
    pdf.bullet("Walkthrough finance (mis. Jani) + UAT bersama klien.")
    pdf.note(
        "Sesuai klarifikasi: BPSP adalah kontraktor bangun unit untuk developer PT BCP. "
        "Invoicing ke customer = penagihan ke BCP. Invoicing ke vendor = tagihan supplier setelah PO. "
        "Sale Quotation opsional; invoice langsung dari Accounting sudah cukup untuk kasus ini."
    )

    pdf.h1("5. Di luar scope minggu ini")
    pdf.bullet("Phase 2 Accounting (lihat bagian 4) — mulai setelah UAT Phase 1.")
    pdf.bullet("Provisioning VPS / domain / SSL / backup produksi (infrastructure) — terpisah dari Phase 1 & 2 fitur.")
    pdf.bullet("Penggantian seluruh data [DUMMY] dengan master data final klien (berjalan paralel bila data sudah siap).")

    pdf.h1("6. Persetujuan singkat")
    pdf.p("Mohon konfirmasi bahwa timeline berikut diterima:")
    pdf.bullet("Phase 1 enhancement selesai Jumat 13 Nov sore; UAT ulang Sabtu 14 Nov pagi.")
    pdf.bullet("Phase 2 Accounting UAT paling lambat 21 Nov 2026.")
    pdf.ln(4)
    pdf.set_font("Body", "", 10)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(
        0, 5,
        "Disiapkan untuk komunikasi ke klien BPSP. 11 November 2026. "
        "Detail teknis internal: BPSP_SPRINT_STATUS.md",
    )
    pdf.output(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
