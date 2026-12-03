"""
Modul Antarmuka Grafis (Front-End) Exam Generator menggunakan CustomTkinter.
Semua logika pembuatan soal, pembacaan Excel, pemindaian OMR, dan analisis
memanggil fungsi dari `core/`. Hasil keluaran disimpan ke folder Downloads pengguna.

Versi tampilan: tema Corporate (navy + biru, kartu putih, tipografi bersih).
Catatan: hanya tampilan yang diubah; fungsi, handler, dan nama atribut widget
tetap sama seperti versi sebelumnya.
"""

import os
import sys
import tempfile
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional, Sequence
import customtkinter as ctk
from PIL import Image

from core import (
    Exam,
    ExcelValidationError,
    SheetScanResult,
    analyze_exam_results,
    create_set_b,
    generate_analysis_report_excel,
    generate_analysis_report_pdf,
    generate_student_details_pdf,
    generate_answer_key_excel,
    generate_exam_pdf,
    generate_exam_template_excel,
    load_and_validate_exam_excel,
    load_exams_from_answer_key,
    scan_pdf_batch,
    split_sheets_by_set,
    upload_analysis_to_gsheets,
)

PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
APP_ICON_PATH = PROJECT_ROOT / "assets" / "icon logo.ico"


# ======================================================================
# TEMA CORPORATE (palet warna, font, dan gaya tombol)
# ======================================================================
FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"

NAVY = "#0B2545"            # header / teks judul
NAVY_SOFT = "#B8C7DD"       # teks sekunder di atas header navy
PRIMARY = "#1F4E8C"         # aksi utama
PRIMARY_HOVER = "#173B6B"
SUCCESS = "#15803D"
SUCCESS_HOVER = "#166534"
WARNING = "#B45309"

BG = "#EEF1F6"              # latar jendela
CARD = "#FFFFFF"            # latar kartu
BORDER = "#D5DBE5"
FIELD_BG = "#FFFFFF"
LOG_BG = "#F8FAFC"
TEXT = "#1F2937"
MUTED = "#64748B"

TAB_IDLE = "#64748B"
TAB_IDLE_HOVER = "#475569"

BTN_PRIMARY = dict(
    fg_color=PRIMARY, hover_color=PRIMARY_HOVER, text_color="#FFFFFF", corner_radius=6
)
BTN_SUCCESS = dict(
    fg_color=SUCCESS, hover_color=SUCCESS_HOVER, text_color="#FFFFFF", corner_radius=6
)
BTN_SECONDARY = dict(
    fg_color="#E5EAF2",
    hover_color="#D3DBE8",
    text_color=NAVY,
    border_width=1,
    border_color=BORDER,
    corner_radius=6,
)
BTN_NEUTRAL = dict(
    fg_color="#94A3B8", hover_color="#64748B", text_color="#FFFFFF", corner_radius=6
)
SEG_STYLE = dict(
    fg_color="#DDE3EC",
    selected_color=PRIMARY,
    selected_hover_color=PRIMARY_HOVER,
    unselected_color=TAB_IDLE,
    unselected_hover_color=TAB_IDLE_HOVER,
    text_color="#FFFFFF",
)
ENTRY_STYLE = dict(
    fg_color=FIELD_BG, border_color=BORDER, border_width=1, text_color=TEXT, height=34, corner_radius=6
)
CARD_STYLE = dict(fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=8)


def _font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)


def get_user_downloads_dir() -> Path:
    """Mengembalikan path folder Downloads milik pengguna saat ini."""
    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    return downloads


def action_download_template(output_dir: Optional[str | Path] = None) -> Path:
    """
    Menyimpan file format/template Excel soal dari assets/Template Question.xlsx
    ke folder Downloads pengguna (atau output_dir bila ditentukan).
    """
    target_dir = Path(output_dir) if output_dir else get_user_downloads_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = target_dir / "Template Question.xlsx"
    return generate_exam_template_excel(out_file)


def action_generate_exam_feature1(
    excel_path: str | Path,
    output_dir: Optional[str | Path] = None,
    seed: Optional[int] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Menjalankan alur lengkap Fitur 1 melalui `core/`:
    1. Membaca dan memvalidasi file Excel soal.
    2. Mengacak urutan soal per ATA untuk menghasilkan Set B.
    3. Membuat PDF Soal Set A dan Set B di folder Downloads pengguna.
    4. Membuat Excel Kunci Jawaban (4-sheet + Hash) di folder Downloads pengguna.
    """
    target_dir = Path(output_dir) if output_dir else get_user_downloads_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(0.1, "Reading and validating question Excel file...")

    exam_a, warnings_a = load_and_validate_exam_excel(excel_path, set_name="A")

    if progress_callback:
        progress_callback(0.25, "Shuffling questions per ATA for Set B...")

    exam_b, seed_used, warnings_b = create_set_b(exam_a, seed=seed)
    all_warnings: List[str] = list(warnings_a) + list(warnings_b)

    code_clean = exam_a.config.course_code.strip().replace("/", "_").replace("\\", "_")
    pdf_a_path = target_dir / f"Exam_{code_clean}_Set_A.pdf"
    pdf_b_path = target_dir / f"Exam_{code_clean}_Set_B.pdf"
    key_xlsx_path = target_dir / f"Answer_Key_{code_clean}.xlsx"

    if progress_callback:
        progress_callback(0.4, f"Generating Set A Exam PDF ({pdf_a_path.name})...")
    generate_exam_pdf(exam_a, pdf_a_path)

    if progress_callback:
        progress_callback(0.7, f"Generating Set B Exam PDF ({pdf_b_path.name})...")
    generate_exam_pdf(exam_b, pdf_b_path)

    if progress_callback:
        progress_callback(0.9, f"Generating Answer Key Excel ({key_xlsx_path.name})...")
    generate_answer_key_excel(exam_a, exam_b, key_xlsx_path, seed=seed_used)

    if progress_callback:
        progress_callback(1.0, "Completed! All files have been saved to your Downloads folder.")

    return {
        "exam_a": exam_a,
        "exam_b": exam_b,
        "pdf_a": pdf_a_path,
        "pdf_b": pdf_b_path,
        "answer_key": key_xlsx_path,
        "seed": seed_used,
        "warnings": all_warnings,
    }


def action_scan_automatic(
    key_excel_path: str | Path,
    pdf_paths: Sequence[str | Path],
    review_dir: Optional[str | Path] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Sub-Fitur A — Scan Otomatis:
    Pengguna mengupload satu atau beberapa PDF scan berisi seluruh lembar jawaban.
    Sistem otomatis membaca Exam Code (A atau B) di tiap lembar dan mengelompokkannya.
    """
    if not pdf_paths:
        raise ValueError("Please select at least one scanned answer sheet PDF file.")

    if progress_callback:
        progress_callback(0.05, "Reading and verifying Answer Key Excel...")

    exam_a, exam_b, key_warnings = load_exams_from_answer_key(key_excel_path)
    total_q = exam_a.config.total_questions
    rev_path = Path(review_dir) if review_dir else Path(tempfile.gettempdir()) / "exam_generator_reviews"

    all_sheets: List[SheetScanResult] = []
    running_idx = 1
    num_pdfs = len(pdf_paths)

    for p_i, pdf_p in enumerate(pdf_paths):
        def _sub_prog(pct: float, msg: str) -> None:
            if progress_callback:
                overall = 0.1 + 0.8 * ((p_i + pct) / num_pdfs)
                progress_callback(overall, f"[{Path(pdf_p).name}] {msg}")

        batch = scan_pdf_batch(
            pdf_path=pdf_p,
            total_questions=total_q,
            expected_set=None,
            review_output_dir=rev_path,
            progress_callback=_sub_prog,
            expected_course_code=exam_a.config.course_code,
        )
        for s in batch.sheets:
            s.sheet_index = running_idx
            running_idx += 1
            all_sheets.append(s)

    sheets_a, sheets_b, unknown_sheets = split_sheets_by_set(all_sheets)

    if progress_callback:
        progress_callback(1.0, f"Scanning complete: {len(sheets_a)} Set A, {len(sheets_b)} Set B.")

    return {
        "exam_a": exam_a,
        "exam_b": exam_b,
        "sheets_a": sheets_a,
        "sheets_b": sheets_b,
        "unknown_sheets": unknown_sheets,
        "all_sheets": all_sheets,
        "key_warnings": key_warnings,
    }


def action_scan_manual(
    key_excel_path: str | Path,
    pdf_a_path: Optional[str | Path] = None,
    pdf_b_path: Optional[str | Path] = None,
    review_dir: Optional[str | Path] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Sub-Fitur B — Scan Manual:
    Pengguna mengupload file PDF scan untuk Exam Code A dan/atau Exam Code B secara terpisah.
    """
    if not pdf_a_path and not pdf_b_path:
        raise ValueError("Please select at least one scanned PDF file (Exam Code A or Exam Code B).")

    if progress_callback:
        progress_callback(0.05, "Reading and verifying Answer Key Excel...")

    exam_a, exam_b, key_warnings = load_exams_from_answer_key(key_excel_path)
    total_q = exam_a.config.total_questions
    rev_path = Path(review_dir) if review_dir else Path(tempfile.gettempdir()) / "exam_generator_reviews"

    sheets_a: List[SheetScanResult] = []
    sheets_b: List[SheetScanResult] = []

    if pdf_a_path:
        def _prog_a(pct: float, msg: str) -> None:
            if progress_callback:
                progress_callback(0.1 + 0.4 * pct, f"[Exam A] {msg}")

        batch_a = scan_pdf_batch(
            pdf_path=pdf_a_path,
            total_questions=total_q,
            expected_set="A",
            review_output_dir=rev_path / "set_a",
            progress_callback=_prog_a,
            expected_course_code=exam_a.config.course_code,
        )
        sheets_a = batch_a.sheets

    if pdf_b_path:
        def _prog_b(pct: float, msg: str) -> None:
            if progress_callback:
                progress_callback(0.5 + 0.4 * pct, f"[Exam B] {msg}")

        batch_b = scan_pdf_batch(
            pdf_path=pdf_b_path,
            total_questions=total_q,
            expected_set="B",
            review_output_dir=rev_path / "set_b",
            progress_callback=_prog_b,
            expected_course_code=exam_a.config.course_code,
        )
        sheets_b = batch_b.sheets

    if progress_callback:
        progress_callback(1.0, f"Manual scanning complete: {len(sheets_a)} Set A, {len(sheets_b)} Set B.")

    return {
        "exam_a": exam_a,
        "exam_b": exam_b,
        "sheets_a": sheets_a,
        "sheets_b": sheets_b,
        "unknown_sheets": [],
        "all_sheets": sheets_a + sheets_b,
        "key_warnings": key_warnings,
    }


def action_export_analysis_feature2(
    exam_a: Exam,
    exam_b: Exam,
    sheets_a: List[SheetScanResult],
    sheets_b: List[SheetScanResult],
    output_dir: Optional[str | Path] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Menghitung hasil analisis ujian melalui `core.analyzer.analyze_exam_results()`
    dan mengekspor laporan Excel (.xlsx) beserta PDF ke folder Downloads pengguna.
    """
    target_dir = Path(output_dir) if output_dir else get_user_downloads_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(0.2, "Calculating scores and analyzing question item success rates...")

    report = analyze_exam_results(
        exam_a=exam_a,
        exam_b=exam_b,
        sheets_a=sheets_a,
        sheets_b=sheets_b,
    )

    code_clean = exam_a.config.course_code.strip().replace("/", "_").replace("\\", "_")
    out_xlsx = target_dir / f"Analysis_Report_{code_clean}.xlsx"
    out_analysis_pdf = target_dir / f"Analysis_Report_{code_clean}.pdf"
    out_student_pdf = target_dir / f"Student_Answer_Results_{code_clean}.pdf"

    if progress_callback:
        progress_callback(0.5, f"Saving Excel Analysis Report ({out_xlsx.name})...")
    generate_analysis_report_excel(report, out_xlsx, sheets_a=sheets_a, sheets_b=sheets_b)

    if progress_callback:
        progress_callback(0.7, f"Saving PDF Analysis Report ({out_analysis_pdf.name})...")
    generate_analysis_report_pdf(report, out_analysis_pdf)

    if progress_callback:
        progress_callback(0.88, f"Saving Participant Answer Results PDF ({out_student_pdf.name})...")
    generate_student_details_pdf(
        exam_a=exam_a,
        exam_b=exam_b,
        sheets_a=sheets_a,
        sheets_b=sheets_b,
        output_pdf_path=out_student_pdf,
    )

    gsheets_res = upload_analysis_to_gsheets(
        report=report,
        sheets=list(sheets_a) + list(sheets_b),
        progress_callback=progress_callback,
    )

    if progress_callback:
        progress_callback(1.0, "Completed! 3 report files (.xlsx & 2 .pdf) saved to Downloads.")

    return {
        "report": report,
        "excel_path": out_xlsx,
        "pdf_path": out_analysis_pdf,
        "analysis_pdf_path": out_analysis_pdf,
        "student_pdf_path": out_student_pdf,
        "gsheets_result": gsheets_res,
    }


class ReviewDialog(ctk.CTkToplevel):
    """Jendela pop-up untuk menyelesaikan lembar atau nomor jawaban yang berstatus perlu_review."""

    def __init__(self, parent: ctk.CTk, all_sheets: List[SheetScanResult], num_options: int = 4):
        super().__init__(parent)
        self.title("Ambiguous Answer Verification (Review Required)")
        self.geometry("720x580")
        self.configure(fg_color=BG)
        if APP_ICON_PATH.is_file():
            try:
                self.after(200, lambda: self.iconbitmap(str(APP_ICON_PATH)))
            except Exception:
                pass
        self.transient(parent)
        self.grab_set()

        self.all_sheets = all_sheets
        self.num_options = num_options
        self.resolved = False
        self.set_vars: Dict[int, ctk.StringVar] = {}
        self.ans_vars: Dict[tuple, ctk.StringVar] = {}
        self._img_refs: List[ctk.CTkImage] = []

        # Header dialog
        dlg_header = ctk.CTkFrame(self, fg_color=NAVY, corner_radius=0)
        dlg_header.pack(fill="x")
        ctk.CTkLabel(
            dlg_header,
            text="Ambiguous Answer Verification",
            font=_font(16, "bold"),
            text_color="#FFFFFF",
        ).pack(anchor="w", padx=18, pady=(12, 0))
        ctk.CTkLabel(
            dlg_header,
            text="Some answer sheets or question items require manual confirmation before generating the analysis.",
            font=_font(12),
            text_color=NAVY_SOFT,
            wraplength=660,
            justify="left",
        ).pack(anchor="w", padx=18, pady=(2, 12))

        scroll = ctk.CTkScrollableFrame(
            self, corner_radius=8, fg_color=BG, scrollbar_button_color="#B6C0CF",
            scrollbar_button_hover_color="#94A3B8",
        )
        scroll.pack(fill="both", expand=True, padx=14, pady=(10, 4))

        opts_choices = ["A", "B", "C", "D"][:num_options] + ["BLANK"]

        for s in self.all_sheets:
            if not s.needs_review:
                continue

            card = ctk.CTkFrame(scroll, **CARD_STYLE)
            card.pack(fill="x", padx=4, pady=6)

            ctk.CTkLabel(
                card,
                text=f"Sheet #{s.sheet_index} (ID: {s.trainee_id or '?'})",
                font=_font(13, "bold"),
                text_color=NAVY,
            ).pack(anchor="w", padx=12, pady=(10, 4))

            for w in s.warnings:
                ctk.CTkLabel(card, text=f"• {w}", font=_font(11), text_color=WARNING).pack(
                    anchor="w", padx=16, pady=1
                )

            if s.detected_set not in ("A", "B"):
                row_set = ctk.CTkFrame(card, fg_color="transparent")
                row_set.pack(fill="x", padx=12, pady=4)
                ctk.CTkLabel(row_set, text="Select Exam Code (Set):", font=_font(12), text_color=TEXT).pack(
                    side="left", padx=(0, 8)
                )
                sv = ctk.StringVar(value="A")
                self.set_vars[id(s)] = sv
                ctk.CTkSegmentedButton(row_set, values=["A", "B"], variable=sv, font=_font(12), **SEG_STYLE).pack(
                    side="left"
                )

            for q_no, ans_res in sorted(s.answers.items()):
                if not ans_res.needs_review:
                    continue
                q_row = ctk.CTkFrame(card, fg_color="transparent")
                q_row.pack(fill="x", padx=12, pady=4)

                ctk.CTkLabel(
                    q_row,
                    text=f"Question No. {q_no} (Status: {ans_res.status}):",
                    width=170,
                    anchor="w",
                    font=_font(12),
                    text_color=TEXT,
                ).pack(side="left", padx=(0, 8))

                if ans_res.crop_image_path and Path(ans_res.crop_image_path).is_file():
                    try:
                        pil_im = Image.open(ans_res.crop_image_path)
                        ctk_im = ctk.CTkImage(light_image=pil_im, dark_image=pil_im, size=(160, 28))
                        self._img_refs.append(ctk_im)
                        ctk.CTkLabel(q_row, image=ctk_im, text="").pack(side="left", padx=6)
                    except Exception:
                        pass

                init_val = ans_res.selected_option if ans_res.selected_option in opts_choices else "BLANK"
                av = ctk.StringVar(value=init_val)
                self.ans_vars[(id(s), q_no)] = av
                ctk.CTkSegmentedButton(
                    q_row, values=opts_choices, variable=av, font=_font(12), **SEG_STYLE
                ).pack(side="right")

            # ruang napas di bawah kartu
            ctk.CTkFrame(card, fg_color="transparent", height=6).pack()

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=16, pady=12)

        ctk.CTkButton(
            btn_frame,
            text="Save Confirmation & Continue Analysis",
            height=36,
            font=_font(13, "bold"),
            command=self._on_apply_click,
            **BTN_SUCCESS,
        ).pack(side="right")

        ctk.CTkButton(
            btn_frame,
            text="Cancel",
            width=100,
            height=36,
            font=_font(13),
            command=self.destroy,
            **BTN_NEUTRAL,
        ).pack(side="right", padx=10)

    def _on_apply_click(self) -> None:
        for s in self.all_sheets:
            if id(s) in self.set_vars:
                s.detected_set = self.set_vars[id(s)].get()
            for q_no, ans_res in s.answers.items():
                key = (id(s), q_no)
                if key in self.ans_vars:
                    chosen = self.ans_vars[key].get()
                    ans_res.selected_option = None if chosen in ("BLANK", "KOSONG") else chosen
                    ans_res.status = "jelas"
                    ans_res.needs_review = False
            s.needs_review = False

        self.resolved = True
        self.destroy()


class ExamGeneratorApp(ctk.CTk):
    """Jendela utama aplikasi desktop Exam Generator."""

    def __init__(self):
        super().__init__()
        # Tema corporate: mode terang agar konsisten dengan palet
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")

        self.title("Exam Generator — Exam Paper Creator & OMR Analyzer (Offline)")
        self.geometry("980x740")
        self.minsize(900, 660)
        self.configure(fg_color=BG)
        if APP_ICON_PATH.is_file():
            try:
                self.iconbitmap(str(APP_ICON_PATH))
            except Exception:
                pass

        self.downloads_dir = get_user_downloads_dir()
        self.selected_excel_soal: Optional[Path] = None

        # State Fitur 2
        self.selected_key_excel: Optional[Path] = None
        self.auto_pdf_paths: List[Path] = []
        self.manual_pdf_a: Optional[Path] = None
        self.manual_pdf_b: Optional[Path] = None

        self._build_header()
        self._build_tabs()

    # ------------------------------------------------------------------
    # Helper tampilan (tidak mengubah fungsi aplikasi)
    # ------------------------------------------------------------------
    def _step_header(self, parent: ctk.CTkBaseClass, number: str, text: str) -> ctk.CTkFrame:
        """Baris judul langkah: lencana angka + judul. Widget lain dapat di-pack ke kanan baris ini."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(
            row,
            text=number,
            width=26,
            height=26,
            corner_radius=13,
            fg_color=PRIMARY,
            text_color="#FFFFFF",
            font=_font(12, "bold"),
        ).pack(side="left")
        ctk.CTkLabel(
            row,
            text=text,
            font=_font(14, "bold"),
            text_color=NAVY,
        ).pack(side="left", padx=10)
        return row

    def _make_log_box(self, parent: ctk.CTkBaseClass, height: int) -> ctk.CTkTextbox:
        ctk.CTkLabel(
            parent,
            text="ACTIVITY LOG",
            font=_font(11, "bold"),
            text_color=MUTED,
        ).pack(anchor="w", padx=16, pady=(8, 2))
        box = ctk.CTkTextbox(
            parent,
            height=height,
            corner_radius=8,
            fg_color=LOG_BG,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_MONO, size=12),
        )
        box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        return box

    def _build_header(self) -> None:
        header_frame = ctk.CTkFrame(self, corner_radius=0, fg_color=NAVY)
        header_frame.pack(fill="x")

        # garis aksen tipis di bawah header
        ctk.CTkFrame(self, height=3, corner_radius=0, fg_color=PRIMARY).pack(fill="x")

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.pack(side="left", padx=20, pady=14)

        title_lbl = ctk.CTkLabel(
            title_box,
            text="EXAM GENERATOR & OMR ANALYZER",
            font=_font(20, "bold"),
            text_color="#FFFFFF",
        )
        title_lbl.pack(anchor="w")

        ctk.CTkLabel(
            title_box,
            text="Examination paper generation, answer key management, and OMR answer sheet analysis",
            font=_font(12),
            text_color=NAVY_SOFT,
        ).pack(anchor="w")

        open_dl_btn = ctk.CTkButton(
            header_frame,
            text="Open Downloads Folder",
            width=185,
            height=36,
            font=_font(13, "bold"),
            fg_color="#FFFFFF",
            hover_color="#E5EAF2",
            text_color=NAVY,
            corner_radius=6,
            command=self._open_downloads_folder,
        )
        open_dl_btn.pack(side="right", padx=20, pady=14)

        dl_info_lbl = ctk.CTkLabel(
            header_frame,
            text=f"Output Folder: {self.downloads_dir}",
            font=_font(12),
            text_color=NAVY_SOFT,
        )
        dl_info_lbl.pack(side="right", padx=8, pady=14)

    def _build_tabs(self) -> None:
        self.tabview = ctk.CTkTabview(
            self,
            corner_radius=10,
            fg_color=BG,
            border_width=0,
            segmented_button_fg_color="#DDE3EC",
            segmented_button_selected_color=PRIMARY,
            segmented_button_selected_hover_color=PRIMARY_HOVER,
            segmented_button_unselected_color=TAB_IDLE,
            segmented_button_unselected_hover_color=TAB_IDLE_HOVER,
            text_color="#FFFFFF",
        )
        self.tabview.pack(fill="both", expand=True, padx=16, pady=(8, 14))
        try:
            self.tabview._segmented_button.configure(font=_font(13, "bold"), height=34)
        except Exception:
            pass

        self.tab_f1 = self.tabview.add("Feature 1: Generate Exam & Answer Key")
        self.tab_f2 = self.tabview.add("Feature 2: Answer Sheet Analysis")

        self._build_tab_feature1()
        self._build_tab_feature2()

    # ==================================================================
    # TAB 1 — FEATURE 1: GENERATE EXAM & ANSWER KEY
    # ==================================================================
    def _build_tab_feature1(self) -> None:
        step1_frame = ctk.CTkFrame(self.tab_f1, **CARD_STYLE)
        step1_frame.pack(fill="x", padx=14, pady=(10, 8))

        row1 = self._step_header(
            step1_frame, "1", "Need the question Excel format? Download the official template"
        )
        row1.pack_configure(pady=14)

        ctk.CTkButton(
            row1,
            text="Download Template Format (.xlsx)",
            width=240,
            height=36,
            font=_font(13, "bold"),
            command=self._on_download_template_click,
            **BTN_SUCCESS,
        ).pack(side="right")

        step2_frame = ctk.CTkFrame(self.tab_f1, **CARD_STYLE)
        step2_frame.pack(fill="x", padx=14, pady=8)

        self._step_header(step2_frame, "2", "Upload the completed question Excel file")

        file_row = ctk.CTkFrame(step2_frame, fg_color="transparent")
        file_row.pack(fill="x", padx=16, pady=(0, 14))

        self.f1_file_entry = ctk.CTkEntry(
            file_row,
            placeholder_text="Select question Excel file (.xlsx)...",
            state="readonly",
            font=_font(12),
            **ENTRY_STYLE,
        )
        self.f1_file_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ctk.CTkButton(
            file_row,
            text="Upload Excel Template",
            width=190,
            height=34,
            font=_font(13, "bold"),
            command=self._on_select_excel_soal_click,
            **BTN_SECONDARY,
        ).pack(side="right")

        step3_frame = ctk.CTkFrame(self.tab_f1, **CARD_STYLE)
        step3_frame.pack(fill="x", padx=14, pady=8)

        self._step_header(step3_frame, "3", "Generate examination papers and answer key")

        ctk.CTkButton(
            step3_frame,
            text="Generate Exam PDFs (Set A & Set B) + Answer Key Excel",
            height=44,
            font=_font(14, "bold"),
            command=self._on_generate_feature1_click,
            **BTN_PRIMARY,
        ).pack(fill="x", padx=16, pady=(0, 10))

        self.f1_progress = ctk.CTkProgressBar(
            step3_frame, height=8, corner_radius=4, fg_color="#DDE3EC", progress_color=PRIMARY
        )
        self.f1_progress.pack(fill="x", padx=16, pady=(0, 6))
        self.f1_progress.set(0.0)

        self.f1_status_lbl = ctk.CTkLabel(
            step3_frame,
            text="Ready. Generated files will be saved automatically to your Downloads folder.",
            font=_font(12),
            text_color=MUTED,
        )
        self.f1_status_lbl.pack(anchor="w", padx=16, pady=(0, 12))

        self.f1_log_box = self._make_log_box(self.tab_f1, height=160)
        self.f1_log_box.insert(
            "end",
            "Feature 1 Guide:\n"
            "1. Click 'Download Template Format (.xlsx)' if you need the official Excel template.\n"
            "2. Click 'Upload Excel Template' to select your completed question file.\n"
            "3. Click 'Generate Exam PDFs (Set A & Set B) + Answer Key Excel'.\n"
            "   All generated files will be saved automatically to your Downloads folder.\n",
        )
        self.f1_log_box.configure(state="disabled")

    # ==================================================================
    # TAB 2 — FEATURE 2: ANSWER SHEET ANALYSIS (AUTOMATIC & MANUAL)
    # ==================================================================
    def _build_tab_feature2(self) -> None:
        # Langkah 1: Upload Excel Kunci Jawaban
        key_frame = ctk.CTkFrame(self.tab_f2, **CARD_STYLE)
        key_frame.pack(fill="x", padx=14, pady=(10, 6))

        self._step_header(key_frame, "1", "Upload Answer Key Excel file (generated from Feature 1)")

        key_row = ctk.CTkFrame(key_frame, fg_color="transparent")
        key_row.pack(fill="x", padx=16, pady=(0, 14))

        self.f2_key_entry = ctk.CTkEntry(
            key_row,
            placeholder_text="Select Answer_Key_<CourseCode>.xlsx file...",
            state="readonly",
            font=_font(12),
            **ENTRY_STYLE,
        )
        self.f2_key_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ctk.CTkButton(
            key_row,
            text="Upload Answer Key",
            width=190,
            height=34,
            font=_font(13, "bold"),
            command=self._on_select_key_excel_click,
            **BTN_SECONDARY,
        ).pack(side="right")

        # Langkah 2: Pilih Sub-Fitur Mode Scan (Otomatis vs Manual)
        mode_frame = ctk.CTkFrame(self.tab_f2, **CARD_STYLE)
        mode_frame.pack(fill="x", padx=14, pady=6)

        mode_top = self._step_header(mode_frame, "2", "Select answer sheet scanning mode")

        self.scan_mode_var = ctk.StringVar(value="Automatic Scan (All Sheets)")
        self.mode_switch = ctk.CTkSegmentedButton(
            mode_top,
            values=["Automatic Scan (All Sheets)", "Manual Scan (Separate Exam A & B)"],
            variable=self.scan_mode_var,
            command=self._on_scan_mode_change,
            font=_font(12, "bold"),
            **SEG_STYLE,
        )
        self.mode_switch.pack(side="right")

        # Container Sub-Fitur Otomatis vs Manual
        self.mode_container = ctk.CTkFrame(mode_frame, fg_color="transparent")
        self.mode_container.pack(fill="x", padx=16, pady=(0, 14))

        # Frame Sub-Fitur Otomatis
        self.auto_frame = ctk.CTkFrame(self.mode_container, fg_color="transparent")
        ctk.CTkLabel(
            self.auto_frame,
            text="Automatic Mode: Upload all scanned answer sheet PDFs (automatically detects Exam Code A / B):",
            font=_font(12),
            text_color=MUTED,
        ).pack(anchor="w", pady=(0, 6))

        auto_row = ctk.CTkFrame(self.auto_frame, fg_color="transparent")
        auto_row.pack(fill="x")
        self.f2_auto_entry = ctk.CTkEntry(
            auto_row,
            placeholder_text="Select one or more scanned answer sheet PDF files...",
            state="readonly",
            font=_font(12),
            **ENTRY_STYLE,
        )
        self.f2_auto_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(
            auto_row,
            text="Upload Answer Sheet PDFs",
            width=190,
            height=34,
            font=_font(13, "bold"),
            command=self._on_select_auto_pdfs_click,
            **BTN_SECONDARY,
        ).pack(side="right")

        # Frame Sub-Fitur Manual
        self.manual_frame = ctk.CTkFrame(self.mode_container, fg_color="transparent")
        ctk.CTkLabel(
            self.manual_frame,
            text="Manual Mode: Upload scanned answer sheet PDFs separately for Exam Code A and Exam Code B:",
            font=_font(12),
            text_color=MUTED,
        ).pack(anchor="w", pady=(0, 6))

        man_row_a = ctk.CTkFrame(self.manual_frame, fg_color="transparent")
        man_row_a.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(
            man_row_a, text="Exam Code A:", width=100, anchor="w", font=_font(12, "bold"), text_color=NAVY
        ).pack(side="left")
        self.f2_man_a_entry = ctk.CTkEntry(
            man_row_a,
            placeholder_text="Select scanned PDF for Exam Code A (optional if only B)...",
            state="readonly",
            font=_font(12),
            **ENTRY_STYLE,
        )
        self.f2_man_a_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(
            man_row_a,
            text="Upload Exam A PDF",
            width=170,
            height=34,
            font=_font(13, "bold"),
            command=self._on_select_manual_a_click,
            **BTN_SECONDARY,
        ).pack(side="right")

        man_row_b = ctk.CTkFrame(self.manual_frame, fg_color="transparent")
        man_row_b.pack(fill="x")
        ctk.CTkLabel(
            man_row_b, text="Exam Code B:", width=100, anchor="w", font=_font(12, "bold"), text_color=NAVY
        ).pack(side="left")
        self.f2_man_b_entry = ctk.CTkEntry(
            man_row_b,
            placeholder_text="Select scanned PDF for Exam Code B (optional if only A)...",
            state="readonly",
            font=_font(12),
            **ENTRY_STYLE,
        )
        self.f2_man_b_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(
            man_row_b,
            text="Upload Exam B PDF",
            width=170,
            height=34,
            font=_font(13, "bold"),
            command=self._on_select_manual_b_click,
            **BTN_SECONDARY,
        ).pack(side="right")

        # Tampilkan mode default (Otomatis)
        self.auto_frame.pack(fill="x")

        # Langkah 3: Tombol Proses Scan & Analisis (.xlsx)
        act_frame = ctk.CTkFrame(self.tab_f2, **CARD_STYLE)
        act_frame.pack(fill="x", padx=14, pady=6)

        self._step_header(act_frame, "3", "Scan answer sheets and export analysis reports")

        ctk.CTkButton(
            act_frame,
            text="Scan Answer Sheets & Export Analysis Reports (.xlsx & .pdf) to Downloads",
            height=44,
            font=_font(14, "bold"),
            command=self._on_run_feature2_click,
            **BTN_PRIMARY,
        ).pack(fill="x", padx=16, pady=(0, 10))

        self.f2_progress = ctk.CTkProgressBar(
            act_frame, height=8, corner_radius=4, fg_color="#DDE3EC", progress_color=PRIMARY
        )
        self.f2_progress.pack(fill="x", padx=16, pady=(0, 6))
        self.f2_progress.set(0.0)

        self.f2_status_lbl = ctk.CTkLabel(
            act_frame,
            text="Ready. Analysis reports (.xlsx & .pdf with >90% and <50% highlights) will be saved to Downloads.",
            font=_font(12),
            text_color=MUTED,
        )
        self.f2_status_lbl.pack(anchor="w", padx=16, pady=(0, 12))

        self.f2_log_box = self._make_log_box(self.tab_f2, height=140)
        self.f2_log_box.insert(
            "end",
            "Feature 2 Guide:\n"
            "1. Upload the Answer Key Excel file (generated from Feature 1).\n"
            "2. Choose 'Automatic Scan' (upload all scanned PDFs together) or 'Manual Scan' (separate Exam A & B PDFs).\n"
            "3. Click 'Scan Answer Sheets & Export Analysis Reports (.xlsx & .pdf) to Downloads'.\n"
            "   The analysis reports automatically highlight questions >90% (Green) and <50% (Light Red).\n",
        )
        self.f2_log_box.configure(state="disabled")

    def _append_f1_log(self, text: str) -> None:
        self.f1_log_box.configure(state="normal")
        self.f1_log_box.insert("end", text + "\n")
        self.f1_log_box.see("end")
        self.f1_log_box.configure(state="disabled")

    def _append_f2_log(self, text: str) -> None:
        self.f2_log_box.configure(state="normal")
        self.f2_log_box.insert("end", text + "\n")
        self.f2_log_box.see("end")
        self.f2_log_box.configure(state="disabled")

    def _open_downloads_folder(self) -> None:
        if os.name == "nt":
            os.startfile(str(self.downloads_dir))

    def _on_scan_mode_change(self, selected_mode: str) -> None:
        if "Automatic" in selected_mode or "Otomatis" in selected_mode:
            self.manual_frame.pack_forget()
            self.auto_frame.pack(fill="x")
        else:
            self.auto_frame.pack_forget()
            self.manual_frame.pack(fill="x")

    # --- Handlers Fitur 1 ---
    def _on_download_template_click(self) -> None:
        try:
            saved_path = action_download_template(self.downloads_dir)
            self.f1_status_lbl.configure(text=f"Template saved to: {saved_path}")
            self._append_f1_log(f"[SUCCESS] Excel Template saved to: {saved_path}")
            messagebox.showinfo(
                "Template Downloaded",
                f"The official question Excel template has been saved to your Downloads folder:\n\n{saved_path}",
            )
        except Exception as e:
            messagebox.showerror("Failed to Download Template", str(e))

    def _on_select_excel_soal_click(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Select Exam Question Excel File",
            filetypes=[("Excel Workbook", "*.xlsx")],
        )
        if file_path:
            self.selected_excel_soal = Path(file_path)
            self.f1_file_entry.configure(state="normal")
            self.f1_file_entry.delete(0, "end")
            self.f1_file_entry.insert(0, str(self.selected_excel_soal))
            self.f1_file_entry.configure(state="readonly")
            self._append_f1_log(f"[FILE SELECTED] {self.selected_excel_soal}")

    def _on_generate_feature1_click(self) -> None:
        if not self.selected_excel_soal or not self.selected_excel_soal.is_file():
            messagebox.showwarning(
                "No File Selected",
                "Please select/upload the question Excel file first in Step 2.",
            )
            return

        def update_prog(pct: float, msg: str) -> None:
            self.f1_progress.set(pct)
            self.f1_status_lbl.configure(text=msg)
            self.update_idletasks()

        try:
            res = action_generate_exam_feature1(
                excel_path=self.selected_excel_soal,
                output_dir=self.downloads_dir,
                progress_callback=update_prog,
            )
            self._append_f1_log("=" * 55)
            self._append_f1_log("[COMPLETED] Generated exam files saved to Downloads:")
            self._append_f1_log(f"  - Set A PDF       : {res['pdf_a']}")
            self._append_f1_log(f"  - Set B PDF       : {res['pdf_b']} (Seed: {res['seed']})")
            self._append_f1_log(f"  - Answer Key XLSX : {res['answer_key']}")
            for w in res["warnings"]:
                self._append_f1_log(f"  [Warning] {w}")

            messagebox.showinfo(
                "Exam Generation Successful",
                f"Exam PDFs (Set A & Set B) and Answer Key Excel have been saved to your Downloads folder:\n\n"
                f"• {res['pdf_a'].name}\n"
                f"• {res['pdf_b'].name}\n"
                f"• {res['answer_key'].name}",
            )
        except ExcelValidationError as ve:
            self.f1_progress.set(0.0)
            self.f1_status_lbl.configure(text="Excel validation failed. Please review the error messages.")
            self._append_f1_log("[EXCEL VALIDATION ERROR]:\n" + "\n".join(f"  - {err}" for err in ve.errors))
            messagebox.showerror("Excel Format Error", "\n".join(ve.errors))
        except Exception as e:
            self.f1_progress.set(0.0)
            self.f1_status_lbl.configure(text=f"An error occurred: {e}")
            self._append_f1_log(f"[ERROR] {e}")
            messagebox.showerror("Failed to Generate Exam", str(e))

    # --- Handlers Fitur 2 ---
    def _on_select_key_excel_click(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Select Answer Key Excel File",
            filetypes=[("Excel Workbook", "*.xlsx")],
        )
        if file_path:
            self.selected_key_excel = Path(file_path)
            self.f2_key_entry.configure(state="normal")
            self.f2_key_entry.delete(0, "end")
            self.f2_key_entry.insert(0, str(self.selected_key_excel))
            self.f2_key_entry.configure(state="readonly")
            self._append_f2_log(f"[ANSWER KEY SELECTED] {self.selected_key_excel}")

    def _on_select_auto_pdfs_click(self) -> None:
        files = filedialog.askopenfilenames(
            title="Select One or More Scanned Answer Sheet PDF Files",
            filetypes=[("PDF Document", "*.pdf")],
        )
        if files:
            self.auto_pdf_paths = [Path(f) for f in files]
            display_str = "; ".join(p.name for p in self.auto_pdf_paths)
            self.f2_auto_entry.configure(state="normal")
            self.f2_auto_entry.delete(0, "end")
            self.f2_auto_entry.insert(0, display_str)
            self.f2_auto_entry.configure(state="readonly")
            self._append_f2_log(f"[AUTOMATIC SCAN] {len(self.auto_pdf_paths)} PDF file(s) selected: {display_str}")

    def _on_select_manual_a_click(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Select Scanned PDF File for Exam Code A",
            filetypes=[("PDF Document", "*.pdf")],
        )
        if file_path:
            self.manual_pdf_a = Path(file_path)
            self.f2_man_a_entry.configure(state="normal")
            self.f2_man_a_entry.delete(0, "end")
            self.f2_man_a_entry.insert(0, str(self.manual_pdf_a))
            self.f2_man_a_entry.configure(state="readonly")
            self._append_f2_log(f"[MANUAL SCAN - SET A] {self.manual_pdf_a}")

    def _on_select_manual_b_click(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Select Scanned PDF File for Exam Code B",
            filetypes=[("PDF Document", "*.pdf")],
        )
        if file_path:
            self.manual_pdf_b = Path(file_path)
            self.f2_man_b_entry.configure(state="normal")
            self.f2_man_b_entry.delete(0, "end")
            self.f2_man_b_entry.insert(0, str(self.manual_pdf_b))
            self.f2_man_b_entry.configure(state="readonly")
            self._append_f2_log(f"[MANUAL SCAN - SET B] {self.manual_pdf_b}")

    def _on_run_feature2_click(self) -> None:
        if not self.selected_key_excel or not self.selected_key_excel.is_file():
            messagebox.showwarning(
                "Answer Key Not Selected",
                "Please select/upload the Answer Key Excel file first in Step 1.",
            )
            return

        is_auto = "Automatic" in self.scan_mode_var.get() or "Otomatis" in self.scan_mode_var.get()

        def update_prog(pct: float, msg: str) -> None:
            self.f2_progress.set(pct)
            self.f2_status_lbl.configure(text=msg)
            self.update_idletasks()

        try:
            if is_auto:
                if not self.auto_pdf_paths:
                    messagebox.showwarning(
                        "No Scanned PDF Selected",
                        "Please select at least one scanned answer sheet PDF file for Automatic Mode.",
                    )
                    return
                scan_res = action_scan_automatic(
                    key_excel_path=self.selected_key_excel,
                    pdf_paths=self.auto_pdf_paths,
                    progress_callback=update_prog,
                )
            else:
                if not self.manual_pdf_a and not self.manual_pdf_b:
                    messagebox.showwarning(
                        "No Scanned PDF Selected",
                        "Please select at least one scanned PDF file (Exam Code A or Exam Code B).",
                    )
                    return
                scan_res = action_scan_manual(
                    key_excel_path=self.selected_key_excel,
                    pdf_a_path=self.manual_pdf_a,
                    pdf_b_path=self.manual_pdf_b,
                    progress_callback=update_prog,
                )

            exam_a: Exam = scan_res["exam_a"]
            exam_b: Exam = scan_res["exam_b"]
            all_sheets: List[SheetScanResult] = scan_res["all_sheets"]

            for kw in scan_res["key_warnings"]:
                self._append_f2_log(f"  [Key Warning] {kw}")

            # Jika ada lembar yang needs_review, buka dialog review terlebih dahulu
            if any(s.needs_review for s in all_sheets):
                dlg = ReviewDialog(self, all_sheets, num_options=exam_a.config.num_options)
                self.wait_window(dlg)
                if not dlg.resolved:
                    self.f2_status_lbl.configure(text="Analysis cancelled because manual review was not completed.")
                    return

            # Kelompokkan ulang lembar A dan B apabila baru diselesaikan di dialog review
            if is_auto:
                sheets_a = [s for s in all_sheets if s.detected_set == "A"]
                sheets_b = [s for s in all_sheets if s.detected_set == "B"]
            else:
                sheets_a = scan_res["sheets_a"]
                sheets_b = scan_res["sheets_b"]

            export_res = action_export_analysis_feature2(
                exam_a=exam_a,
                exam_b=exam_b,
                sheets_a=sheets_a,
                sheets_b=sheets_b,
                output_dir=self.downloads_dir,
                progress_callback=update_prog,
            )

            rep = export_res["report"]
            sm = rep.summary
            easy_qs = [q.question_code for q in rep.question_analyses if q.highlight_status == "TERLALU_MUDAH"]
            hard_qs = [q.question_code for q in rep.question_analyses if q.highlight_status == "TERLALU_SULIT"]

            self._append_f2_log("=" * 60)
            self._append_f2_log("[COMPLETED] 3 Analysis & Participant Result Files Saved to Downloads:")
            self._append_f2_log(f"  1. Question Analysis (.xlsx)      : {export_res['excel_path']}")
            self._append_f2_log(f"  2. Question Analysis (.pdf)       : {export_res['analysis_pdf_path']}")
            self._append_f2_log(f"  3. Participant Answers (.pdf)     : {export_res['student_pdf_path']}")
            self._append_f2_log(
                f"  - Participant Summary : Total {sm.total_sheets} (Set A: {sm.total_sheets_a}, Set B: {sm.total_sheets_b})"
            )
            self._append_f2_log(
                f"  - Average Score       : {sm.average_score_total} | Passed: {sm.passed_count}/{sm.total_sheets} ({sm.pass_percentage}%)"
            )
            self._append_f2_log(
                f"  - Highlight >90% (Review Question): {len(easy_qs)} item(s) ({', '.join(easy_qs[:10]) or '-'})"
            )
            self._append_f2_log(
                f"  - Highlight <50% (Review Question): {len(hard_qs)} item(s) ({', '.join(hard_qs[:10]) or '-'})"
            )
            gs_info = export_res.get("gsheets_result") or {}
            if gs_info.get("message"):
                self._append_f2_log(f"  - [GOOGLE SHEETS] {gs_info['message']}")

            messagebox.showinfo(
                "Analysis Completed",
                f"3 analysis report files have been saved to your Downloads folder:\n\n"
                f"1. Excel Question Analysis: {export_res['excel_path'].name}\n"
                f"2. PDF Question Analysis: {export_res['analysis_pdf_path'].name}\n"
                f"3. PDF Participant Answer Results: {export_res['student_pdf_path'].name}\n\n"
                f"Total Participants: {sm.total_sheets} (Set A: {sm.total_sheets_a}, Set B: {sm.total_sheets_b})\n"
                f"Overall Average Score: {sm.average_score_total} | Pass Rate: {sm.pass_percentage}%\n"
                f"Items >90% (Too Easy): {len(easy_qs)} | Items <50% (Too Difficult): {len(hard_qs)}",
            )
        except Exception as e:
            self.f2_progress.set(0.0)
            self.f2_status_lbl.configure(text=f"Failed to process analysis: {e}")
            self._append_f2_log(f"[ERROR] {e}")
            messagebox.showerror("Failed to Process Analysis", str(e))
