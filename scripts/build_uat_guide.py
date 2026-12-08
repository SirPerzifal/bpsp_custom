#!/usr/bin/env python3
"""Build the Complete Master UAT Presentation & Operational Manual PDF.

PT Bangun Prima Sejati Propertindo (BPSP) - Odoo 19 Enterprise.
Comprehensive Master Edition: Covers ALL modules across the entire system lifecycle:
- Settings & Configuration (Numbering patterns, 2-step approval, tolerance, gates)
- Users & Role-Based Access Control (RBAC group mapping)
- Master Data (Work disciplines, categories, Indonesian UoMs, products, BoM)
- Stakeholders (Developer PT BCP, Vendors, Subcontractors)
- Project Setup, Blocks, Units & Approved RAB Lines
- Project Procurement (2-step approval, quota gate, vendor delivery note receipt)
- Construction SPK (General Pool, unit breakdown, BoM loading, contract/SPM printing)
- Warehouse Site Issue & Approval Gates (Outbound gate, photo proof, SPM 1-page)
- Field Execution, Subcon Labor, Tolerance & Normal Leftover Waste
- Budget vs Actual Executive Analysis
- Phase 2 Enterprise Accounting (Vendor Bills, PT BCP Milestone Invoices, Project P&L)
- Secondary / Non-Project Operational Flows (General POs, Direct Overhead Bills, Stock Adjustments)
- Presentation Cheatsheet & Executive Q&A
"""

import os
from fpdf import FPDF

OUT = "/Volumes/SSD-R-V-GEN/odoo19/BPSP_Panduan_UAT_dan_Pelatihan.pdf"
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_B = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_I = "/System/Library/Fonts/Supplemental/Arial Italic.ttf"

# Corporate Color Palette
NAVY = (27, 58, 75)        # Primary Header #1B3A4B
NAVY_LIGHT = (45, 85, 110)
GOLD = (176, 122, 42)      # Accent #B07A2A
INK = (34, 34, 34)         # Body text
MUTED = (100, 100, 100)    # Subtext
RULE = (215, 220, 225)
CREAM = (248, 245, 238)    # Speech script background
GREEN = (28, 105, 68)      # Screen output header
GREEN_BG = (238, 247, 242) # Screen output background
BLUE_BG = (240, 246, 252)  # Technical note background


class MasterUATGuide(FPDF):
    def __init__(self):
        super().__init__(format="A4")
        self.add_font("Body", "", FONT)
        self.add_font("Body", "B", FONT_B)
        self.add_font("Body", "I", FONT_I)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(16, 16, 16)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Body", "B", 8)
        self.set_text_color(*NAVY)
        self.cell(100, 5, "PT BANGUN PRIMA SEJATI PROPERTINDO (BPSP)", align="L")
        self.set_font("Body", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, "Master UAT Presentation Guide & Complete System Manual", align="R")
        self.ln(5)
        self.set_draw_color(*GOLD)
        self.set_line_width(0.5)
        self.line(16, 12, 194, 12)
        self.ln(4)

    def footer(self):
        self.set_y(-12)
        self.set_font("Body", "", 8)
        self.set_text_color(*MUTED)
        self.cell(90, 6, "Odoo 19 Enterprise  ·  Clean Zero Database: BPSP_CUSTOM", align="L")
        self.cell(0, 6, f"Page {self.page_no()}", align="R")

    def cover_header(self, title, subtitle):
        self.set_fill_color(*NAVY)
        self.rect(0, 0, 210, 76, "F")
        self.set_fill_color(*GOLD)
        self.rect(0, 76, 210, 3.5, "F")
        
        self.set_xy(16, 14)
        self.set_font("Body", "B", 10)
        self.set_text_color(225, 205, 170)
        self.cell(0, 5, "PT BANGUN PRIMA SEJATI PROPERTINDO  (BPSP)")
        
        self.set_xy(16, 24)
        self.set_font("Body", "B", 18)
        self.set_text_color(255, 255, 255)
        self.multi_cell(178, 7.5, title)
        
        self.set_xy(16, 54)
        self.set_font("Body", "", 9.8)
        self.set_text_color(220, 230, 240)
        self.multi_cell(178, 4.8, subtitle)
        self.set_y(86)

    def h1(self, text):
        if self.get_y() > 235:
            self.add_page()
        self.ln(3)
        self.set_font("Body", "B", 13)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 6.8, text)
        self.set_draw_color(*GOLD)
        self.set_line_width(0.7)
        y = self.get_y()
        self.line(16, y, 95, y)
        self.ln(3.5)

    def h2(self, text):
        if self.get_y() > 250:
            self.add_page()
        self.ln(2)
        self.set_font("Body", "B", 10.8)
        self.set_text_color(*NAVY_LIGHT)
        self.multi_cell(0, 5.8, text)
        self.ln(1)

    def p(self, text):
        self.set_font("Body", "", 9.5)
        self.set_text_color(*INK)
        self.multi_cell(0, 5.0, text)
        self.ln(1.5)

    def bullet(self, text):
        self.set_font("Body", "", 9.5)
        self.set_text_color(*INK)
        x = self.get_x()
        self.cell(5, 5.0, "•")
        self.multi_cell(0, 5.0, text)
        self.set_x(x)

    def step(self, n, text):
        self.set_font("Body", "B", 9.5)
        self.set_text_color(*GOLD)
        self.cell(7, 5.1, f"{n}.")
        self.set_font("Body", "", 9.5)
        self.set_text_color(*INK)
        self.multi_cell(0, 5.1, text)
        self.ln(0.5)

    def say(self, text):
        """Speech script for presenter."""
        if self.get_y() > 245:
            self.add_page()
        self.ln(1)
        self.set_font("Body", "B", 9.8)
        self.set_text_color(*GOLD)
        self.cell(0, 4.8, "[!] PRESENTER SPEECH SCRIPT (Say to Audience):")
        self.ln(5.0)
        
        self.set_fill_color(*CREAM)
        self.set_font("Body", "I", 9.3)
        self.set_text_color(*INK)
        self.multi_cell(0, 4.8, f'"{text}"', fill=True)
        self.ln(2.2)

    def click(self, steps):
        """Action steps to perform in Odoo."""
        if self.get_y() > 250:
            self.add_page()
        self.set_font("Body", "B", 9.8)
        self.set_text_color(*NAVY)
        self.cell(0, 4.8, "[>] DEMO ACTIONS ON ODOO SCREEN:")
        self.ln(5.0)
        for i, st in enumerate(steps, 1):
            self.step(str(i), st)
        self.ln(1.5)

    def screen(self, text):
        """Expected visual output on screen."""
        if self.get_y() > 250:
            self.add_page()
        self.set_font("Body", "B", 9.8)
        self.set_text_color(*GREEN)
        self.cell(0, 4.8, "[v] EXPECTED SCREEN DISPLAY:")
        self.ln(5.0)
        
        self.set_fill_color(*GREEN_BG)
        self.set_font("Body", "", 9.1)
        self.set_text_color(20, 70, 45)
        self.multi_cell(0, 4.6, text, fill=True)
        self.ln(2.2)

    def note(self, text):
        if self.get_y() > 255:
            self.add_page()
        self.set_fill_color(*BLUE_BG)
        self.set_font("Body", "", 9.0)
        self.set_text_color(*NAVY)
        self.multi_cell(0, 4.6, f"TECHNICAL ARCHITECTURE NOTE: {text}", fill=True)
        self.ln(2.2)

    def _table_header(self, headers, widths):
        self.set_font("Body", "B", 8.5)
        self.set_fill_color(*NAVY)
        self.set_text_color(255, 255, 255)
        for h, w in zip(headers, widths):
            self.cell(w, 6.2, h, border=0, fill=True, align="C")
        self.ln()
        self.set_font("Body", "", 8.5)
        self.set_text_color(*INK)

    def table(self, headers, rows, widths):
        self._table_header(headers, widths)
        fill = False
        for row in rows:
            self.set_font("Body", "", 8.3)
            heights = []
            for cell, width in zip(row, widths):
                lines = self.multi_cell(width, 4.6, str(cell), dry_run=True, output="LINES")
                heights.append(max(1, len(lines)) * 4.6)
            height = max(heights)
            if self.get_y() + height > 275:
                self.add_page()
                self._table_header(headers, widths)
            self.set_fill_color(248, 250, 252) if fill else self.set_fill_color(255, 255, 255)
            x0, y0 = self.get_x(), self.get_y()
            x = x0
            for cell, width in zip(row, widths):
                self.set_xy(x, y0)
                self.multi_cell(width, 4.6, str(cell), border=0, fill=True)
                x += width
            self.set_xy(x0, y0 + height)
            fill = not fill
        self.ln(2.2)


def build_master_guide():
    pdf = MasterUATGuide()
    pdf.add_page()

    # Cover Title
    pdf.cover_header(
        "Master UAT Presentation Script & Complete Operational Guide\n"
        "Integrated Construction, Procurement, Stock & Finance ERP",
        "Clean-Slate Edition (18 November 2026) · Odoo 19 Enterprise\n"
        "Start-From-Zero Guide: Settings, Security, Master Data, SPK, Stock Gates, Accounting & Non-Project Flows"
    )

    pdf.p(
        "This master handbook is designed for the lead presenter conducting the formal User Acceptance Testing (UAT) "
        "and executive demonstration for PT Bangun Prima Sejati Propertindo (BPSP). "
        "The system database starts from a pristine zero state, allowing you to demonstrate the authentic end-to-end "
        "lifecycle of all modules: from initial configuration, user security groups, and master data creation, "
        "to full project execution, stock control gates, Phase 2 financial accounting, and general internal operational flows."
    )

    # Master Environment Metadata
    pdf.table(
        ["System Environment Parameter", "Live Production Setting"],
        [
            ["Server Access URL", "http://localhost:8119"],
            ["Database Name", "BPSP_CUSTOM (Clean Zero State, Pristine Baseline)"],
            ["Company Name", "PT Bangun Prima Sejati Propertindo"],
            ["Employer / Developer Partner", "PT BCP (Housing Project Developer)"],
            ["Interface Language & Currency", "English (en_US)  ·  IDR (Indonesian Rupiah)  ·  Timezone: WIB (Asia/Jakarta)"],
            ["Master Administrator Account", "Login: admin  ·  Password: BpspTemp2026"],
        ],
        [60, 118]
    )

    pdf.h2("Master Roles & Security Permission Matrix")
    pdf.p(
        "During the demonstration, you can create and assign these key enterprise roles to demonstrate strict segregation of duties:"
    )
    pdf.table(
        ["Role / Designation", "Recommended Login", "Security Groups & Permissions in Odoo"],
        [
            ["Administrator", "admin", "Superuser: System settings, configuration, access rights, all modules unconstrained"],
            ["Project Manager", "david.liang@bpsp.invalid", "BPSP RFQ Manager, Stock Transfer Approver, Project Manager, Purchase Administrator"],
            ["Purchasing & Admin Project", "elvin.procurement@bpsp.invalid", "BPSP Admin Project (PO Approver), BPSP Product Manager, Purchase User, Stock User"],
            ["Site Manager", "ruslan.site@bpsp.invalid", "Project Manager, BPSP SPK Manager (Confirm/Close SPKs), Stock User"],
            ["Site Engineer", "farhan.engineer@bpsp.invalid", "Project User, BPSP SPK Creator (Draft SPKs, BoM loader, Requisitions)"],
            ["Finance & Accounting", "jani.finance@bpsp.invalid", "Accountant / Invoicing User, Purchase User, Analytic Accounting View"],
        ],
        [35, 52, 91]
    )

    # -------------------------------------------------------------
    # STAGE 1: SETTINGS & SYSTEM CONFIGURATION
    # -------------------------------------------------------------
    pdf.h1("1. System Configuration & Governance Policies (Settings First)")
    pdf.say(
        "Good morning, directors and team. In evaluating enterprise software, the first question is whether the system "
        "is rigid and hardcoded, or dynamically configurable to our company policies. "
        "We begin in the Settings app, where BPSP management configures purchase order numbering formats, work order patterns, "
        "two-step purchase approval controls, material tolerance limits, and warehouse security gates."
    )
    pdf.click([
        "Login as Administrator (admin) with password BpspTemp2026.",
        "From the main menu, navigate to Settings -> BPSP Construction.",
        "Review and explain the primary configurable governance policies:",
        "  • PO Number Pattern: PO/{project}/{year}/{seq:05d} (Generates e.g. PO/Astro/2026/00001).",
        "  • Unit SPK Pattern: SPK/{project}/{year}/{block}{unit}/{seq:03d} (e.g. SPK/Astro/2026/A01/001).",
        "  • General SPK Pool Pattern: SPK/{project}/{year}/{block}-POOL/{seq:03d}.",
        "  • PO Must Come From Approved RFQ: Check active (enforces formal quotation before purchase order).",
        "  • Material Tolerance (%): Set to 5.0% (standard allowed variance for site off-cuts and leftover).",
        "  • Require Outbound Transfer Approval: Enabled (blocks ad-hoc warehouse issues without confirmed SPK).",
        "  • Require Inter-Site Transfer Approval: Enabled (governs movement of stock between different sites).",
        "  • Hide Trailing Zeros on Quantity: Enabled (clean presentation: '10' instead of '10.0000').",
        "Click Save to verify configuration persistence.",
    ])
    pdf.screen(
        "Settings page saved successfully. Notice how every pattern placeholder ({project}, {year}, {block}, {unit}) "
        "is dynamically evaluated across all operational transactions."
    )
    pdf.note(
        "Addresses core Phase 1 requirements P1-B02 (PO Pattern), P1-A03 (SPK Pattern & Gates), and P1-A05 (Tolerance Policy)."
    )

    # -------------------------------------------------------------
    # STAGE 2: USER SETUP & ROLE-BASED ACCESS CONTROL
    # -------------------------------------------------------------
    pdf.h1("2. User Setup & Role-Based Access Control (RBAC)")
    pdf.say(
        "To guarantee internal control, BPSP separates procurement requestors from financial approvers. "
        "Let us demonstrate how an administrator registers a staff member and assigns their exact operational permissions."
    )
    pdf.click([
        "From Settings, navigate to Users & Companies -> Users -> Click New.",
        "Create Purchasing User 'Elvin':",
        "  • Name: Elvin (Purchasing & Admin Project)",
        "  • Email: elvin.procurement@bpsp.invalid",
        "  • Purchase: User",
        "  • BPSP Admin Project: Checked (allows Step 2 PO Approval)",
        "  • BPSP Product Manager: Checked (restricts product catalog creation to authorized staff)",
        "  • Inventory: User",
        "  • Action -> Change Password -> BpspTemp2026 -> Save.",
        "Create Project Manager User 'David Liang':",
        "  • Name: David Liang (Project Manager)",
        "  • Email: david.liang@bpsp.invalid",
        "  • Purchase: Administrator  ·  BPSP RFQ Manager: Checked",
        "  • BPSP Stock Transfer Approver: Checked  ·  Project: Project Manager",
        "  • Action -> Change Password -> BpspTemp2026 -> Save.",
    ])
    pdf.screen(
        "Users configured with precise security boundaries. Unauthorized buttons (such as Approve or Validate) "
        "will automatically disappear when lower-tier users login."
    )

    # -------------------------------------------------------------
    # STAGE 3: FOUNDATION MASTER DATA, UNIT TYPES & INDONESIAN UoMs
    # -------------------------------------------------------------
    pdf.h1("3. Foundation Master Data: Unit Types, Disciplines, UoMs & BoMs")
    pdf.say(
        "Before creating projects and contracts, we define the building blocks of our construction operations: "
        "Configurable Housing Unit Types, Work Disciplines, Indonesian Construction Packaging Units of Measure, "
        "and standard Bills of Materials."
    )
    pdf.click([
        "A. CONFIGURABLE HOUSING UNIT TYPES: Open Project -> Configuration -> Unit Types.",
        "   Show how unit types are completely configurable by users (not hardcoded):",
        "   • Pre-configured standards: Type 36/72, Type 45/90, Type 60/120, Type A, Type B, Type C.",
        "   • Click New to demonstrate creating a custom model: Name: 'Type 54/105 Luxury', Building Surface: 54 m2, Ground Surface: 105 m2.",
        "B. WORK DISCIPLINES: Open Construction -> Work Disciplines.",
        "   Show pre-configured standard disciplines: Structure (STR), Architecture (ARC), Plumbing (PLB), Electrical (ELC), Finishing (FIN).",
        "C. INDONESIAN CONSTRUCTION UoMs: Go to Inventory -> Configuration -> Units of Measure.",
        "   Show specialized Indonesian construction packaging UoMs with precise conversion ratios:",
        "   • Batang (Bar) with Ikat (50 btg) ratio = 50, and Ikat (100 btg) ratio = 100.",
        "   • Sak (50 kg) and Sak (40 kg) for cement packaging.",
        "   • Pail (20 kg) and Pail (20 L) for paint / chemical waterproofing.",
        "   • Rit / Truk (6 m3) for sand and gravel truckloads.",
        "D. MATERIAL PRODUCTS: Go to Inventory -> Products -> Products -> Click New.",
        "   Create 'Besi Beton 10mm SNI':",
        "   • Type: Storable Product  ·  Category: Structure",
        "   • Base UoM: Batang  ·  Purchase Packaging: Ikat (50 btg)  ·  Cost: Rp 85,000",
        "   Create 'Semen Tiga Roda 50kg': Base UoM: Sak (50 kg)  ·  Cost: Rp 68,000.",
        "E. BILL OF MATERIALS (BoM): Go to Manufacturing -> Products -> Bills of Materials -> New.",
        "   • Product: Housing Unit Type 36/72 (Structure)",
        "   • Components: Besi Beton (40 Batang), Semen (60 Sak), Bata Merah (2,000 Biji).",
    ])
    pdf.screen(
        "Master data established: Configurable Unit Types catalog ready, dual UoM packaging operational, and engineering BoM structures defined."
    )

    # -------------------------------------------------------------
    # STAGE 4: STAKEHOLDERS (DEVELOPER, VENDORS, SUBCONTRACTORS)
    # -------------------------------------------------------------
    pdf.h1("4. Stakeholder Master Data (Developer, Vendors & Subcontractors)")
    pdf.say(
        "In BPSP's ecosystem, we manage three distinct stakeholder groups: "
        "The Property Developer who employs us, Material Suppliers who sell us raw materials, "
        "and Subcontractors (Mandor) who execute physical construction."
    )
    pdf.click([
        "Go to Contacts -> Click New.",
        "1. Employer / Developer: Name: 'PT BCP' -> Set as Customer -> Address: Jakarta / Batam.",
        "2. Material Supplier: Name: 'PT Baja Utama Indonesia' -> Set as Vendor -> Rebar distributor.",
        "3. Material Supplier: Name: 'CV Sumber Berkah Material' -> Set as Vendor -> Cement supplier.",
        "4. Labor Subcontractor: Name: 'Mandor Sukirno (Subcon Struktur)' -> Vendor & Subcontractor.",
    ])
    pdf.screen(
        "Contacts registered with clear commercial designations, enabling clean vendor matching and client milestone invoicing."
    )

    # -------------------------------------------------------------
    # STAGE 5: PROJECT SETUP, BLOCKS, UNITS & APPROVED RAB
    # -------------------------------------------------------------
    pdf.h1("5. Project Setup, Blocks, Units & Approved RAB Lines")
    pdf.say(
        "Every project is an independent cost center with an analytical account. "
        "In BPSP, each housing project is organized into Blocks (Stages) and Housing Units (Tasks). "
        "Notice our intelligent automation: when creating a unit via Kanban Quick Create, "
        "the Block field auto-populates from the stage name, the Unit Number is auto-extracted from the unit title, "
        "and configurable Unit Types and Deadlines can be assigned right from the card creation form! "
        "Directly within the project form, management defines the 'Approved RAB Lines'—the approved engineering budget "
        "that acts as an automated cap against procurement overspending."
    )
    pdf.click([
        "Open Project -> New Project.",
        "Project Name: 'Aster Tropika' (BPSP Code: Astro).",
        "In Project Settings: Set Material Tolerance (%) = 5.0%.",
        "Open the 'Approved RAB' tab, click 'Add a line' to input the approved engineering budget:",
        "  • Besi Beton 10mm SNI: Approved Qty = 400 Batang @ Rp 85,000",
        "  • Semen Tiga Roda 50kg: Approved Qty = 500 Sak @ Rp 68,000",
        "  • Bata Merah Standar: Approved Qty = 15,000 Biji @ Rp 900",
        "Click Save. Note that 'Remaining Qty' automatically equals 'Approved Qty'.",
        "Configure Project Stages as Blocks: In Project Kanban, create stages 'Block A', 'Block B'.",
        "Create Unit Tasks inside 'Block A' using the Kanban Quick Create (+ button):",
        "  • Click '+' in Block A -> Enter Title: 'Unit 01' -> Select Unit Type: 'Type 36/72'.",
        "    Notice: Block is automatically 'A', Unit Number is automatically '01'!",
        "  • Create 'Unit 02' (Type 36/72) and 'Unit 03' (Type 45/90).",
        "Observe Kanban Cards: Badges clearly display 'Blk A - Unit 01', 'Type 36/72', and SPK Progress %.",
        "Open any Unit Task form: Notice irrelevant 'Allocated Time' fields are cleanly hidden, keeping the screen focused on real estate construction metrics.",
    ])
    pdf.screen(
        "Project established with Approved RAB quotas and Unit housing tasks with auto-populated Block and Unit Types, ready to govern procurement and site SPKs."
    )

    # -------------------------------------------------------------
    # STAGE 6: PROJECT PROCUREMENT & TWO-STEP APPROVAL
    # -------------------------------------------------------------
    pdf.h1("6. Project Procurement: RFQ, RAB Quota Gate & Two-Step Approval")
    pdf.say(
        "Now let us examine the governed purchasing workflow. "
        "A buyer cannot issue an uncontrolled PO; they must create an RFQ linked to a Project. "
        "The system checks the project's Approved RAB quota. If the requested quantity exceeds the quota, "
        "the order is blocked. Once verified, it requires two sequential approvals: "
        "Step 1: RFQ Manager (David) approves commercial terms. "
        "Step 2: Admin Project (Elvin) approves the order, generating the official PO number PO/Astro/2026/00001."
    )
    pdf.click([
        "Login as Elvin (elvin.procurement@bpsp.invalid).",
        "Open Purchase -> Requests for Quotation (RFQ) -> New.",
        "Vendor: PT Baja Utama Indonesia  ·  Project: Aster Tropika.",
        "Add Material Line: Besi Beton 10mm SNI  ·  Quantity: 50 Batang  ·  Unit Price: Rp 85,000.",
        "DEMO QUOTA GATE: Change quantity to 1,000 Batang (exceeds RAB 400) -> Click Save -> System throws strict ValidationError: 'Requested quantity exceeds remaining Approved RAB quota (400 remaining)!'",
        "Revert quantity to 50 Batang and save.",
        "STEP 1 APPROVAL: Login as David Liang (david.liang@bpsp.invalid) -> Open RFQ -> Click 'Approve RFQ (RFQ Manager)'. Status moves to 'To Approve'.",
        "STEP 2 APPROVAL: Login as Elvin -> Open the approved RFQ -> Click 'Approve PO (Admin Project)'.",
        "Official PO number is generated: PO/Astro/2026/00001. State becomes 'Purchase Order'.",
        "Click Print -> Purchase Order to show the formal document with dual signature boxes.",
    ])
    pdf.screen(
        "Purchase Order confirmed with dynamic project-based sequence. Remaining RAB quota for rebar drops from 400 to 350."
    )

    # -------------------------------------------------------------
    # STAGE 7: WAREHOUSE RECEIPT & VENDOR DELIVERY NOTE
    # -------------------------------------------------------------
    pdf.h1("7. Warehouse Receipt & Vendor Delivery Note Verification")
    pdf.say(
        "When delivery trucks arrive at the central warehouse, stock controllers must record the vendor's delivery note (Surat Jalan), "
        "delivery date, and confirm physical arrival before stock is received."
    )
    pdf.click([
        "On PO/Astro/2026/00001, click the 'Receipt' smart button.",
        "Notice Arrival Status badge: 'Waiting Arrival / En Route'.",
        "Open the 'Physical Proof & Documents' tab.",
        "Enter Vendor Delivery Note: 'SJ/BAJA-8892'.",
        "Change Arrival Status to 'Goods Arrived'.",
        "Enter Done Quantity: 50 Batang -> Click 'Validate'.",
        "Open Inventory -> Products -> Besi Beton: Central warehouse (WH/Stock) on-hand quantity increases by 50 Batang!",
    ])
    pdf.screen(
        "Warehouse receipt completed. Delivery note is archived in chatter and stock balance is verified."
    )

    # -------------------------------------------------------------
    # STAGE 8: CONSTRUCTION SPK (MULTI-UNIT BLOCK CONTRACTS & AUTO-SYNC)
    # -------------------------------------------------------------
    pdf.h1("8. Construction Work Orders (SPK): Multi-Unit Block Contracts & Subcon/Deadline Sync")
    pdf.say(
        "In residential property construction, contracts are typically awarded per Block—such as structural framing for Block A. "
        "In BPSP's updated architecture, issuing a work order is remarkably streamlined: "
        "When the project manager selects the Project and Block (Stage), the system automatically loads ALL units in that block. "
        "Furthermore, it dynamically computes a categorized breakdown by Unit Type (e.g. 2 units of Type 36/72 and 1 unit of Type 45/90). "
        "Selecting the Subcontractor (Mandor) and Planned End date automatically assigns the Subcontractor as the Task Assignee "
        "and sets the Deadline on every housing unit in that block! "
        "The confusing manual 'SPK Type' radio has been eliminated—1 SPK covers the block contract directly, "
        "and when loading BoM material components, the wizard automatically defaults the multiplier quantity to the total units count!"
    )
    pdf.click([
        "Login as Ruslan Weng (ruslan.site@bpsp.invalid).",
        "Open Construction -> SPK (Work Orders) -> New.",
        "Demonstrate Block & Multi-Unit Automation:",
        "  1. Select Project 'Aster Tropika'.",
        "  2. Select Block: 'Block A' (Project Stage).",
        "  3. Notice how Housing Units (task_ids) automatically populates with all units in Block A: [Unit A-01, Unit A-02, Unit A-03]!",
        "  4. Examine the 'Housing Units Categorized by Type' summary table directly on the form:",
        "     • Type 36/72: 2 units (Unit A-01, Unit A-02)",
        "     • Type 45/90: 1 unit (Unit A-03)",
        "     • Total Units Count: 3 Units",
        "  5. Note that the redundant 'SPK Type' radio button is cleanly omitted from the interface.",
        "Fill Contract Details:",
        "  • Subcontractor: Mandor Sukirno  ·  Discipline: Structure.",
        "  • Planned Start: 01/12/2026  ·  Planned End: 31/12/2026.",
        "  • Scope of Work: Structural Framing Block A (Rp 50,000,000).",
        "Click Save / Confirm -> SPK sequence assigned: SPK/Astro/2026/A-POOL/001.",
        "DEMO SUBCONTRACTOR & DEADLINE AUTO-ASSIGNMENT TO UNITS:",
        "  • Open Project -> Tasks / Kanban view -> Check Block A units.",
        "  • Notice that 'Mandor Sukirno' is now automatically assigned to all 3 units as Assignee!",
        "  • Notice that the Deadline is automatically set to 31/12/2026 across all 3 units!",
        "Click 'Load from BoM' on SPK -> Select BoM: Housing Unit Type 36/72 (Structure).",
        "Notice BoM Wizard Quantity defaults automatically to 3 (matching Total Units Count) -> Click Load.",
        "Materials are multiplied and loaded into Planned Materials tab (e.g. 120 Batang Besi, 180 Sak Semen)!",
        "Click Print -> 'SPK Agreement' (Legal Contract) and 'SPK RAB Attachment'.",
    ])
    pdf.screen(
        "Block SPK dynamically groups units by Unit Type, auto-assigns subcontractor and deadlines to all unit tasks, and accurately loads BoM requirements across the entire block."
    )

    # -------------------------------------------------------------
    # STAGE 9: WAREHOUSE MATERIAL ISSUE & STOCK CONTROL GATES
    # -------------------------------------------------------------
    pdf.h1("9. Warehouse Material Issue, Approval Gate & 1-Page SPM")
    pdf.say(
        "When subcontractors draw materials from the warehouse, BPSP applies three layers of protection: "
        "1. A clean, compact 1-Page Material Requisition Note (Surat Permintaan Material - SPM). "
        "2. The Outbound Transfer Approval Gate: materials cannot leave the warehouse without Stock Approver authorization. "
        "3. Mandatory physical photo proof of material handover."
    )
    pdf.click([
        "On Unit SPK A-01, click 'Issue Material to Site'.",
        "Click Print -> 'Material Requisition (SPM)': Verify compact 1-PAGE layout with 3 signature boxes.",
        "Notice Transfer Status: 'Waiting Transfer Approval' (Outbound Approval Gate).",
        "Warehouse cannot validate the transfer; the Validate button is locked!",
        "Login as David Liang (Stock Transfer Approver) -> Open the transfer -> Click 'Approve Issue'.",
        "(Optional: Show Reject Wizard with required written reason).",
        "Upload physical handover photo in 'Physical Proof & Documents' tab.",
        "Warehouse enters delivered quantity: 20 Batang -> Click 'Validate'.",
        "Return to Unit SPK A-01: 'Delivered Qty' is now locked to 20 Batang!",
    ])
    pdf.screen(
        "Material transfer completed through security gate. Stock moved from central warehouse to site location WH/Aster Tropika."
    )

    # -------------------------------------------------------------
    # STAGE 10: SUBCON LABOR, TOLERANCE & LEFTOVER RESOLUTION
    # -------------------------------------------------------------
    pdf.h1("10. Subcon Labor Tracking, Material Tolerance & SPK Closure")
    pdf.say(
        "Field execution requires logging subcontractor labor hours without cluttering the HR master database. "
        "Furthermore, our smart Material Tolerance Policy automatically handles normal site waste (<= 5%)."
    )
    pdf.click([
        "On Unit SPK A-01, open tab 'Subcon Labor Tracking'.",
        "Add Line: Subcontractor 'Mandor Sukirno', Worker: 'Budi (Foreman)', Hours: 8:00, Wage: Rp 200,000.",
        "Open tab 'Material Requirements': Planned = 20, Delivered = 20, enter Consumed Qty = 19.5 (Leftover = 0.5 = 2.5%).",
        "Because 2.5% is within the 5.0% tolerance, the system assigns the green badge: 'Within Tolerance (Sisa Wajar)'.",
        "Click 'Done' (Work Complete) -> Status becomes 'Done' without requiring forced returns.",
        "Click 'Close' -> SPK closes permanently.",
        "(Note: If leftover exceeded 5%, the supervisor uses 'Handle Leftover' wizard to return, buffer, or reallocate).",
        "(Show SPK Addendum: Click 'Create Addendum' to demonstrate contract variation history).",
    ])
    pdf.screen(
        "SPK closed with accurate cost accounting, subcon labor hours recorded, and waste tolerance fully documented."
    )

    # -------------------------------------------------------------
    # STAGE 11: BUDGET VS ACTUAL EXECUTIVE ANALYSIS
    # -------------------------------------------------------------
    pdf.h1("11. Real-Time Budget vs Actual Executive Analysis")
    pdf.say(
        "Executive management has continuous visibility over project profitability. "
        "The Budget vs Actual dashboard compares contract values against actual material costs and subcontractor labor."
    )
    pdf.click([
        "Open Construction -> Budget vs Actual.",
        "Review columns: Budget (Contract Value), Actual Material, Actual Labor, Actual Total, and Variance.",
        "Click the Pivot View icon in the top right -> Group by Project -> Block -> Discipline -> SPK.",
    ])
    pdf.screen(
        "Executive pivot analysis displayed instantly without requiring manual spreadsheet consolidation."
    )

    # -------------------------------------------------------------
    # STAGE 12: PHASE 2 ENTERPRISE ACCOUNTING & FINANCE
    # -------------------------------------------------------------
    pdf.h1("12. Phase 2 Preview: Enterprise Accounting & Project Finance")
    pdf.say(
        "As an executive first-look into Phase 2, Odoo 19 Enterprise Accounting is live and fully integrated. "
        "We demonstrate two fundamental flows: "
        "1. Expense Side: Vendor Bill automatically matched from our PO receipt. "
        "2. Revenue Side: Milestone Customer Invoicing to Developer PT BCP for housing progress. "
        "Both flows feed directly into the Real-Time Project Profit & Loss (P&L) Report."
    )
    pdf.click([
        "A. VENDOR BILL (EXPENSES):",
        "   1. Go to Purchase -> Open PO/Astro/2026/00001 -> Click 'Create Bill'.",
        "   2. Match lines against received quantities -> Enter Bill Date and Bill Reference 'INV-BAJA-8892'.",
        "   3. Click 'Confirm' -> Accounts Payable booked directly to Aster Tropika analytic account.",
        "B. CUSTOMER INVOICING TO DEVELOPER PT BCP (REVENUE):",
        "   1. Go to Accounting -> Customers -> Invoices -> New.",
        "   2. Customer: PT BCP  ·  Analytic Distribution: Aster Tropika.",
        "   3. Product: Construction Milestone / Progress Billing.",
        "   4. Description: 'Termin 1 (20% Advance Payment) - Aster Tropika Block A'.",
        "   5. Amount: Rp 100,000,000 -> Click 'Confirm'.",
        "C. REAL-TIME PROJECT PROFIT & LOSS (P&L) REPORT:",
        "   1. Go to Accounting -> Reporting -> Profit and Loss.",
        "   2. Filter by Analytic Account: 'Aster Tropika'.",
        "   3. Demonstrate on screen: Milestone Revenue minus Material & Subcon Costs = Net Project Profit Margin!",
    ])
    pdf.screen(
        "Project P&L report reflects live revenue and direct project expenditure, proving full operational-financial integration."
    )

    # -------------------------------------------------------------
    # STAGE 13: SECONDARY & NON-PROJECT OPERATIONAL FLOWS
    # -------------------------------------------------------------
    pdf.h1("13. Secondary Operational Workflows: Non-Project & Internal Costs")
    pdf.say(
        "While project-linked construction is our primary focus, our ERP also seamlessly handles non-project operations: "
        "general commodity purchases, central warehouse replenishment, and direct office operational expenses."
    )
    pdf.click([
        "A. NON-PROJECT PURCHASE ORDERS (GENERAL COMMODITY & CENTRAL STOCK):",
        "   1. Open Purchase -> RFQ -> New  ·  Vendor: PT Baja Utama Indonesia.",
        "   2. Leave the 'Project' field EMPTY (Not linked to any housing project).",
        "   3. Add Lines: Safety Helmets, General Gloves, or Central Bulk Cement.",
        "   4. Notice: RAB quota validation does not trigger because no project ceiling applies.",
        "   5. Two-step approval (RFQ Manager -> Admin Project) operates normally for commercial control.",
        "   6. Confirm PO -> Receive goods into Central Warehouse (WH/Stock) as unallocated buffer stock.",
        "B. DIRECT OVERHEAD VENDOR BILLS (INTERNAL EXPENSES & UTILITIES):",
        "   1. Open Accounting -> Vendors -> Bills -> New.",
        "   2. Vendor: PLN (Electricity), Telkom (Internet), or Head Office Landlord.",
        "   3. Leave Analytic Distribution empty (or tag 'Head Office Administration').",
        "   4. Expense Account: General & Administrative Expenses (600000).",
        "   5. Confirm Bill and register payment via Bank / Petty Cash.",
        "C. DIRECT INVENTORY ADJUSTMENTS (STOCKTAKE & SCRAP):",
        "   1. Open Inventory -> Operations -> Physical Inventory.",
        "   2. Perform physical count adjustments for damaged goods or warehouse stock audits.",
    ])
    pdf.screen(
        "Secondary operational flows verified. Head office overhead and general commodity procurement operate without interfering with project accounting."
    )

    # -------------------------------------------------------------
    # STAGE 14: PRESENTATION CHEATSHEET & EXECUTIVE Q&A
    # -------------------------------------------------------------
    pdf.h1("14. Presentation Cheatsheet & Executive Q&A Handling")
    pdf.p(
        "Follow this recommended time breakdown during your live presentation:"
    )
    demo_schedule = [
        "MIN 00-03: Introduction & Settings -> Show configurable PO/SPK numbering patterns and 5% tolerance policy.",
        "MIN 03-06: RBAC & Master Data -> Configurable Unit Types (Type 36/72, 45/90), Indonesian UoMs, and BoMs.",
        "MIN 06-10: Project Setup -> Create Aster Tropika, Block stages, Unit Tasks with auto-populated Block, and Approved RAB lines.",
        "MIN 10-15: Governed Procurement -> Create RFQ, demonstrate RAB quota blocking, 2-step approval, and delivery receipt.",
        "MIN 15-20: Construction SPK -> Select Block, show auto-populated units categorized by Unit Type, BoM load, 1-Page SPM print, and Outbound Approval Gate.",
        "MIN 20-25: Tolerance Policy & Accounting -> Sisa Wajar closure, Vendor Bill matching, and PT BCP Milestone Invoice.",
        "MIN 25-30: Project P&L Report, Non-Project flows overview, and Executive Q&A session.",
    ]
    for ds in demo_schedule:
        pdf.bullet(ds)

    pdf.ln(2)
    pdf.h2("How to Confidently Answer Executive Questions")
    pdf.bullet(
        "Q: 'What happens if material prices fluctuate after RAB approval?'\n"
        "A: 'The Approved RAB lines record estimated price and quantity. If vendor prices rise, the PO reflects actual vendor pricing while the quantity quota remains strictly governed, preserving budget discipline.'"
    )
    pdf.bullet(
        "Q: 'Can site engineers bypass the warehouse approval gate in an emergency?'\n"
        "A: 'No. Outbound stock transfers without authorization are locked. However, an authorized Stock Approver can approve immediately from their mobile or browser in seconds.'"
    )
    pdf.bullet(
        "Q: 'How does the system ensure subcontractors do not overclaim beyond contract?'\n"
        "A: 'Every Unit SPK is locked to a specific work scope and volume. Additional claims require a formal SPK Addendum approved by project management.'"
    )

    pdf.ln(3)
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.3)
    pdf.line(16, pdf.get_y(), 194, pdf.get_y())
    pdf.ln(2)
    pdf.set_font("Body", "I", 8.2)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 5, "Official BPSP Master UAT Operating Manual · Clean Baseline · PT Bangun Prima Sejati Propertindo 2026", align="C")

    pdf.output(OUT)
    print("SUCCESS: Generated Master UAT Guide at", OUT)


if __name__ == "__main__":
    build_master_guide()
