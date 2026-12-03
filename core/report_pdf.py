"""
Modul pembuat PDF Laporan Analisis Ujian (Fase 5).
Menghasilkan dokumen PDF laporan ringkasan ujian, tabel analisis butir soal berwarna,
dan daftar butir soal ter-highlight (terlalu mudah / terlalu sulit).
Sesuai aturan: Tidak menampilkan nama atau ID peserta.
Mendukung progress_callback.
"""

from pathlib import Path
from typing import Callable, List, Optional
from xml.sax.saxutils import escape as _xml_escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
    PageBreak,
    HRFlowable,
)
from reportlab.pdfgen import canvas

from .models import Exam, ExamAnalysisReport, Question, QuestionAnalysisResult, SheetScanResult
from .analyzer import calculate_sheet_score
from .gsheets_uploader import format_scanned_exam_date


class ReportNumberedCanvas(canvas.Canvas):
    """
    Canvas dua-tahap (two-pass) untuk laporan analisis,
    menghitung total halaman dinamis dan menggambar footer halaman.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setStrokeColor(colors.HexColor("#CCCCCC"))
        self.setLineWidth(0.5)

        width, height = A4
        margin_x = 1.5 * cm
        footer_y = 1.0 * cm

        # Garis horizontal footer
        self.line(margin_x, footer_y + 12, width - margin_x, footer_y + 12)

        # Teks footer (kiri: identifikasi laporan, kanan: nomor halaman)
        self.setFillColor(colors.HexColor("#555555"))
        left_text = "Exam Generator — Examination Results & Item Performance Analysis Report"
        self.drawString(margin_x, footer_y, left_text)

        page_str = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(width - margin_x, footer_y, page_str)
        self.restoreState()


def _esc(text: object) -> str:
    """Escape karakter XML (<, >, &) dan ubah baris baru menjadi <br/> untuk ReportLab Paragraph."""
    return _xml_escape(str(text if text is not None else "")).replace("\n", "<br/>")


def generate_analysis_report_pdf(
    report: ExamAnalysisReport,
    output_pdf_path: str | Path,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Path:
    """
    Membuat file PDF Laporan Analisis Ujian resmi.

    Args:
        report: Objek ExamAnalysisReport berisi seluruh metrik dan analisis soal.
        output_pdf_path: Path tujuan file PDF yang akan dibuat.
        progress_callback: Callback progres opsional (persen: 0.0 - 1.0, pesan: str).

    Returns:
        Path: Path absolut file PDF yang dihasilkan.
    """
    out_path = Path(output_pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(0.1, "Preparing PDF report layout...")

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.8 * cm,
    )

    styles = getSampleStyleSheet()

    # Kustomisasi Typography Styles
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        textColor=colors.HexColor("#1A2530"),
        alignment=1,  # Center
        spaceAfter=4,
    )

    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#4A5568"),
        alignment=1,
        spaceAfter=12,
    )

    h2_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=10,
        spaceAfter=6,
    )

    cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#2D3748"),
    )

    cell_bold_style = ParagraphStyle(
        "TableCellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )

    story = []

    # 1. Judul Laporan
    story.append(Paragraph("EXAMINATION RESULTS ANALYSIS REPORT", title_style))
    course_info = (
        f"{_esc(report.config.title)} — {_esc(report.config.course_name)} "
        f"(Course Code: {_esc(report.config.course_code)})"
    )
    story.append(Paragraph(course_info, subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E1"), spaceAfter=10))

    if progress_callback:
        progress_callback(0.25, "Building statistical summary table...")

    # 2. Ringkasan Statistik
    story.append(Paragraph("1. EXAMINATION STATISTICAL SUMMARY", h2_style))

    summary = report.summary
    summary_data = [
        [
            Paragraph("<b>Total Participants</b>", cell_style),
            Paragraph(f"{summary.total_sheets} participants (Set A: {summary.total_sheets_a}, Set B: {summary.total_sheets_b})", cell_style),
            Paragraph("<b>Pass Mark</b>", cell_style),
            Paragraph(f"{summary.pass_mark}%", cell_style),
        ],
        [
            Paragraph("<b>Total Passed</b>", cell_style),
            Paragraph(f"{summary.passed_count} participants ({summary.pass_percentage}%)", cell_style),
            Paragraph("<b>Total Failed</b>", cell_style),
            Paragraph(f"{summary.failed_count} participants ({round(100.0 - summary.pass_percentage, 2)}%)", cell_style),
        ],
        [
            Paragraph("<b>Overall Average Score</b>", cell_style),
            Paragraph(f"<b>{summary.average_score_total}</b> (A: {summary.average_score_a}, B: {summary.average_score_b})", cell_style),
            Paragraph("<b>Score Range</b>", cell_style),
            Paragraph(f"Highest: {summary.highest_score} | Lowest: {summary.lowest_score}", cell_style),
        ],
    ]

    summary_table = Table(summary_data, colWidths=[3.8 * cm, 5.0 * cm, 4.2 * cm, 5.0 * cm])
    summary_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(summary_table)
    story.append(Spacer(1, 10))

    if progress_callback:
        progress_callback(0.45, "Building question item analysis table...")

    # 3. Tabel Analisis Butir Soal
    story.append(Paragraph("2. QUESTION ITEM SUCCESS RATE ANALYSIS", h2_style))
    keterangan_style = ParagraphStyle(
        "Keterangan", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=7.5, leading=9, textColor=colors.HexColor("#64748B"), spaceAfter=6
    )
    story.append(
        Paragraph(
            "* Highlight Legend: Green = Success rate >90% (Review Question); "
            "Light Red = Success rate <50% (Review Question). Exact 90% and 50% are not highlighted.",
            keterangan_style,
        )
    )

    headers = [
        Paragraph("<b>No A</b>", cell_bold_style),
        Paragraph("<b>No B</b>", cell_bold_style),
        Paragraph("<b>Question Code</b>", cell_bold_style),
        Paragraph("<b>ATA</b>", cell_bold_style),
        Paragraph("<b>Key</b>", cell_bold_style),
        Paragraph("<b>Rate A</b>", cell_bold_style),
        Paragraph("<b>Rate B</b>", cell_bold_style),
        Paragraph("<b>Combined</b>", cell_bold_style),
        Paragraph("<b>Status</b>", cell_bold_style),
    ]

    analysis_rows = [headers]
    row_bg_styles = []

    for idx, q_res in enumerate(report.question_analyses, start=1):
        rate_a_str = f"{q_res.rate_a}%" if q_res.rate_a is not None else "-"
        rate_b_str = f"{q_res.rate_b}%" if q_res.rate_b is not None else "-"
        rate_tot_str = f"{q_res.total_rate}%"

        status_label = "-"
        if q_res.highlight_status == "TERLALU_MUDAH":
            status_label = "Review Question"
            row_bg_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor("#D4EDDA")))
        elif q_res.highlight_status == "TERLALU_SULIT":
            status_label = "Review Question"
            row_bg_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor("#F8D7DA")))
        elif idx % 2 == 0:
            row_bg_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor("#F9FAFB")))

        row = [
            Paragraph(_esc(q_res.order_number_a or "-"), cell_style),
            Paragraph(_esc(q_res.order_number_b or "-"), cell_style),
            Paragraph(_esc(q_res.question_code), cell_bold_style),
            Paragraph(_esc(q_res.ata), cell_style),
            Paragraph(_esc(q_res.correct_answer), cell_bold_style),
            Paragraph(_esc(rate_a_str), cell_style),
            Paragraph(_esc(rate_b_str), cell_style),
            Paragraph(_esc(rate_tot_str), cell_bold_style),
            Paragraph(_esc(status_label), cell_style),
        ]
        analysis_rows.append(row)

    col_widths = [1.2 * cm, 1.2 * cm, 3.5 * cm, 1.5 * cm, 1.2 * cm, 2.0 * cm, 2.0 * cm, 2.4 * cm, 3.0 * cm]
    analysis_table = Table(analysis_rows, colWidths=col_widths, repeatRows=1)
    
    t_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ] + row_bg_styles

    analysis_table.setStyle(TableStyle(t_style))
    story.append(analysis_table)
    story.append(Spacer(1, 14))

    if progress_callback:
        progress_callback(0.9, "Building final PDF document...")

    doc.build(story, canvasmaker=ReportNumberedCanvas)

    if progress_callback:
        progress_callback(1.0, f"Finished generating PDF report: {out_path.name}")

    return out_path


def generate_student_details_pdf(
    exam_a: Exam,
    exam_b: Exam,
    sheets_a: List[SheetScanResult],
    sheets_b: List[SheetScanResult],
    output_pdf_path: str | Path,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Path:
    """
    Membuat 1 file PDF gabungan berisi detail hasil kunci jawaban dari setiap murid.
    Setiap murid memiliki 3 section:
    - Section 1: Informasi Murid (ID Number, Tanggal, Exam Code A/B, Course Code)
    - Section 2: Informasi Soal (Nomor Soal 1-N, Question Code, Jawaban Murid, Kunci Jawaban, Benar/Salah)
    - Section 3: Informasi Final (Jumlah Benar, Jumlah Salah, Nilai)
    Setiap murid selalu dimulai pada halaman baru (PageBreak antar murid).
    """
    out_path = Path(output_pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(0.1, "Preparing participant answer details PDF...")

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.8 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "StudentReportTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=17,
        textColor=colors.HexColor("#1A2530"),
        alignment=1,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "StudentReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=12,
        textColor=colors.HexColor("#4A5568"),
        alignment=1,
        spaceAfter=10,
    )
    sec_style = ParagraphStyle(
        "StudentSectionHeader",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=8,
        spaceAfter=5,
    )
    cell_style = ParagraphStyle(
        "StudentCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=10.5,
        textColor=colors.HexColor("#1F2937"),
    )
    cell_center = ParagraphStyle(
        "StudentCellCenter",
        parent=cell_style,
        alignment=1,
    )
    cell_bold_center = ParagraphStyle(
        "StudentCellBoldCenter",
        parent=cell_center,
        fontName="Helvetica-Bold",
    )

    q_map_a = {q.order_number: q for q in exam_a.questions if q.order_number}
    q_map_b = {q.order_number: q for q in exam_b.questions if q.order_number}
    keys_a = {no: q.correct_answer for no, q in q_map_a.items()}
    keys_b = {no: q.correct_answer for no, q in q_map_b.items()}

    total_q = exam_a.config.total_questions
    pass_mark = exam_a.config.pass_mark

    # Gabungkan daftar murid berurutan: Set A lalu Set B
    entries = [("A", s, q_map_a, keys_a) for s in sheets_a] + [("B", s, q_map_b, keys_b) for s in sheets_b]
    story = []

    if not entries:
        story.append(Paragraph("NO PARTICIPANT ANSWER SHEETS AVAILABLE", title_style))
        doc.build(story, canvasmaker=ReportNumberedCanvas)
        return out_path

    total_entries = len(entries)
    for idx, (set_label, sheet, q_map, key_map) in enumerate(entries, start=1):
        if progress_callback:
            pct = 0.1 + 0.8 * (idx / total_entries)
            progress_callback(pct, f"Building participant answer details {idx} of {total_entries}...")

        score_res = calculate_sheet_score(
            sheet=sheet,
            key_by_order=key_map,
            total_questions=total_q,
            pass_mark=pass_mark,
            set_name=set_label,
        )
        wrong_count = total_q - score_res.correct_count

        # Header halaman murid
        story.append(Paragraph("PARTICIPANT EXAMINATION ANSWER DETAILS", title_style))
        story.append(
            Paragraph(
                f"{_esc(exam_a.config.title)} — {_esc(exam_a.config.course_name)}",
                subtitle_style,
            )
        )
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E1"), spaceAfter=8))

        # ------------------------------------------------------------------
        # Section 1: Informasi Murid
        # ------------------------------------------------------------------
        story.append(Paragraph("SECTION 1 — PARTICIPANT INFORMATION", sec_style))
        t_id = sheet.trainee_id if sheet.trainee_id else "-"
        t_date = format_scanned_exam_date(sheet.date_str, short_month=False)
        t_cc = sheet.course_code if sheet.course_code else exam_a.config.course_code
        t_exam = sheet.detected_set if sheet.detected_set in ("A", "B", "R") else set_label

        sec1_data = [
            [
                Paragraph("<b>ID Number</b>", cell_style),
                Paragraph(_esc(t_id), cell_style),
                Paragraph("<b>Date</b>", cell_style),
                Paragraph(_esc(t_date), cell_style),
            ],
            [
                Paragraph("<b>Exam Code</b>", cell_style),
                Paragraph(_esc(t_exam), cell_style),
                Paragraph("<b>Course Code</b>", cell_style),
                Paragraph(_esc(t_cc), cell_style),
            ],
        ]
        sec1_table = Table(sec1_data, colWidths=[3.5 * cm, 5.5 * cm, 3.5 * cm, 5.5 * cm])
        sec1_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#94A3B8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ])
        )
        story.append(sec1_table)
        story.append(Spacer(1, 8))

        # ------------------------------------------------------------------
        # Section 2: Informasi Soal (Nomor 1 - N)
        # ------------------------------------------------------------------
        story.append(Paragraph(f"SECTION 2 — QUESTION ANSWER DETAILS (NO. 1 – {total_q})", sec_style))
        sec2_headers = [
            Paragraph("<b>Question No.</b>", cell_bold_center),
            Paragraph("<b>Question Code</b>", cell_bold_center),
            Paragraph("<b>Participant Answer</b>", cell_bold_center),
            Paragraph("<b>Answer Key</b>", cell_bold_center),
            Paragraph("<b>Status</b>", cell_bold_center),
        ]
        sec2_rows = [sec2_headers]
        sec2_bg_styles = []

        for q_no in range(1, total_q + 1):
            q_obj = q_map.get(q_no)
            q_code_str = q_obj.question_code if q_obj else str(q_no)
            expected_key = key_map.get(q_no, "-")

            ans_obj = sheet.answers.get(q_no)
            user_ans = ans_obj.selected_option if (ans_obj and ans_obj.selected_option) else "-"
            is_correct = (user_ans != "-") and (user_ans == expected_key)
            status_str = "Correct" if is_correct else "Incorrect"

            if is_correct:
                sec2_bg_styles.append(("BACKGROUND", (4, q_no), (4, q_no), colors.HexColor("#D4EDDA")))
            else:
                sec2_bg_styles.append(("BACKGROUND", (4, q_no), (4, q_no), colors.HexColor("#F8D7DA")))

            if q_no % 2 == 0:
                sec2_bg_styles.append(("BACKGROUND", (0, q_no), (3, q_no), colors.HexColor("#F9FAFB")))

            sec2_rows.append([
                Paragraph(_esc(q_no), cell_center),
                Paragraph(_esc(q_code_str), cell_bold_center),
                Paragraph(_esc(user_ans), cell_center),
                Paragraph(_esc(expected_key), cell_bold_center),
                Paragraph(f"<b>{_esc(status_str)}</b>", cell_center),
            ])

        sec2_table = Table(
            sec2_rows,
            colWidths=[2.8 * cm, 4.4 * cm, 3.6 * cm, 3.6 * cm, 3.6 * cm],
            repeatRows=1,
        )
        sec2_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                    ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#94A3B8")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
                + sec2_bg_styles
            )
        )
        story.append(sec2_table)
        story.append(Spacer(1, 10))

        # ------------------------------------------------------------------
        # Section 3: Informasi Final (Benar, Salah, Nilai bulat dibulatkan ke bawah)
        # ------------------------------------------------------------------
        score_floor_str = str(score_res.score)

        sec3_data = [
            [
                Paragraph("<b>Total Correct</b>", cell_bold_center),
                Paragraph("<b>Total Incorrect</b>", cell_bold_center),
                Paragraph("<b>Final Score</b>", cell_bold_center),
            ],
            [
                Paragraph(f"<b>{score_res.correct_count}</b> / {total_q}", cell_center),
                Paragraph(f"<b>{wrong_count}</b> / {total_q}", cell_center),
                Paragraph(f"<b>{score_floor_str}</b>", cell_bold_center),
            ],
        ]
        sec3_table = Table(sec3_data, colWidths=[6.0 * cm, 6.0 * cm, 6.0 * cm])
        sec3_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#EFF6FF")),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#1E3A8A")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#93C5FD")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        # Gunakan KeepTogether untuk Section 3 agar tabel hasil akhir tidak terpotong
        story.append(
            KeepTogether([
                Paragraph("SECTION 3 — FINAL RESULT", sec_style),
                sec3_table,
            ])
        )

        # Wajib mulai di halaman baru untuk murid berikutnya
        if idx < total_entries:
            story.append(PageBreak())

    if progress_callback:
        progress_callback(0.95, "Saving participant answer details PDF...")

    doc.build(story, canvasmaker=ReportNumberedCanvas)

    if progress_callback:
        progress_callback(1.0, f"Finished generating participant answer details PDF: {out_path.name}")

    return out_path
