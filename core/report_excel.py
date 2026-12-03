"""
Modul pembuat Excel (.xlsx) Laporan Analisis Hasil Ujian & Performa Butir Soal.
Menampilkan persentase siswa yang menjawab benar untuk setiap Question Code
beserta warna highlight:
- Hijau (#D4EDDA): tingkat benar > 90% (Terlalu Mudah)
- Merah Muda (#F8D7DA): tingkat benar < 50% (Terlalu Sulit / Periksa Soal)
- Tepat 90% dan 50% tidak diberi warna highlight.
"""

from pathlib import Path
from typing import Callable, Dict, List, Optional
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from .models import ExamAnalysisReport, SheetScanResult, SheetScoreResult
from .gsheets_uploader import format_scanned_exam_date


def generate_analysis_report_excel(
    report: ExamAnalysisReport,
    output_xlsx_path: str | Path,
    sheets_a: Optional[List[SheetScanResult]] = None,
    sheets_b: Optional[List[SheetScanResult]] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Path:
    """
    Membuat file Excel (.xlsx) Laporan Analisis Ujian lengkap dengan 3 sheet:
    1. 'Analisis Soal': Performa per Question Code (% benar Set A, Set B, Gabungan) + warna highlight >90% dan <50%.
    2. 'Rekap Peserta': Rincian skor dan jawaban benar/salah (1/0) per lembar peserta.
    3. 'Ringkasan': Statistik ringkasan ujian.
    """
    out_path = Path(output_xlsx_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if progress_callback:
        progress_callback(0.1, "Preparing Excel analysis report workbook...")

    wb = openpyxl.Workbook()

    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    easy_fill = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")
    hard_fill = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")
    zebra_fill = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")

    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    # ------------------------------------------------------------------
    # Sheet 1: Question Analysis
    # ------------------------------------------------------------------
    ws_q = wb.active
    ws_q.title = "Question Analysis"

    q_headers = [
        "Question Code",
        "ATA",
        "No. Set A",
        "No. Set B",
        "Answer Key",
        "Question Text",
        "Correct A",
        "Participants A",
        "Rate A (%)",
        "Correct B",
        "Participants B",
        "Rate B (%)",
        "Total Correct",
        "Total Participants",
        "Overall Success Rate (%)",
        "Highlight Status",
    ]
    ws_q.append(q_headers)

    for col_idx in range(1, len(q_headers) + 1):
        c = ws_q.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = thin_border

    if progress_callback:
        progress_callback(0.4, "Writing question item success rate analysis...")

    for r_idx, qa in enumerate(report.question_analyses, start=2):
        if qa.highlight_status == "TERLALU_MUDAH":
            status_text = "Review Question"
            row_fill = easy_fill
        elif qa.highlight_status == "TERLALU_SULIT":
            status_text = "Review Question"
            row_fill = hard_fill
        else:
            status_text = "Normal"
            row_fill = zebra_fill if r_idx % 2 == 0 else None

        row_data = [
            qa.question_code,
            qa.ata,
            qa.order_number_a if qa.order_number_a is not None else "-",
            qa.order_number_b if qa.order_number_b is not None else "-",
            qa.correct_answer,
            qa.question_text,
            qa.correct_count_a,
            qa.total_participants_a,
            qa.rate_a if qa.rate_a is not None else "-",
            qa.correct_count_b,
            qa.total_participants_b,
            qa.rate_b if qa.rate_b is not None else "-",
            qa.total_correct,
            qa.total_participants,
            qa.total_rate,
            status_text,
        ]
        ws_q.append(row_data)

        for c_idx in range(1, len(q_headers) + 1):
            cell = ws_q.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if row_fill:
                cell.fill = row_fill
            if c_idx == 6:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            else:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            if c_idx in (9, 12, 15) and isinstance(cell.value, (int, float)):
                cell.number_format = "0.00"

    q_col_widths = [16, 10, 10, 10, 11, 50, 10, 14, 12, 10, 14, 12, 13, 16, 22, 32]
    for idx, w in enumerate(q_col_widths, start=1):
        col_letter = ws_q.cell(row=1, column=idx).column_letter
        ws_q.column_dimensions[col_letter].width = w

    # ------------------------------------------------------------------
    # Sheet 2: Participant Summary
    # ------------------------------------------------------------------
    if progress_callback:
        progress_callback(0.7, "Writing participant score summary...")

    ws_p = wb.create_sheet(title="Participant Summary")
    total_q = report.config.total_questions

    # Peta metadata scan per (set_name, sheet_index)
    scan_lookup: Dict[tuple, SheetScanResult] = {}
    if sheets_a:
        for s in sheets_a:
            scan_lookup[("A", s.sheet_index)] = s
    if sheets_b:
        for s in sheets_b:
            scan_lookup[("B", s.sheet_index)] = s

    p_headers = (
        ["No", "Participant ID", "Date", "Course Code", "Exam Code"]
        + [f"Q{i}" for i in range(1, total_q + 1)]
        + ["Total Correct", "Score", "Status"]
    )
    ws_p.append(p_headers)

    for col_idx in range(1, len(p_headers) + 1):
        c = ws_p.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = thin_border

    for idx, sc in enumerate(report.sheet_scores, start=1):
        r_idx = idx + 1
        scan_sheet = scan_lookup.get((sc.set_name, sc.sheet_index))
        t_id = scan_sheet.trainee_id if scan_sheet and scan_sheet.trainee_id else "-"
        t_date = format_scanned_exam_date(scan_sheet.date_str, short_month=False) if scan_sheet else "-"
        t_cc = scan_sheet.course_code if scan_sheet and scan_sheet.course_code else report.config.course_code

        wrong_set = set(sc.wrong_questions)
        q_binary = [0 if q_no in wrong_set else 1 for q_no in range(1, total_q + 1)]
        pass_label = "PASSED" if sc.is_passed else "FAILED"

        row_vals = [idx, t_id, t_date, t_cc, sc.set_name] + q_binary + [sc.correct_count, sc.score, pass_label]
        ws_p.append(row_vals)

        for c_idx in range(1, len(p_headers) + 1):
            cell = ws_p.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if c_idx == len(p_headers):
                cell.fill = easy_fill if sc.is_passed else hard_fill

    for col in ws_p.columns:
        col_letter = col[0].column_letter
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws_p.column_dimensions[col_letter].width = max(max_len + 3, 6)

    # ------------------------------------------------------------------
    # Sheet 3: Summary
    # ------------------------------------------------------------------
    ws_s = wb.create_sheet(title="Summary")
    ws_s.append(["Examination Summary Metric", "Value"])
    for col_idx in (1, 2):
        c = ws_s.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.border = thin_border

    sm = report.summary
    easy_count = sum(1 for q in report.question_analyses if q.highlight_status == "TERLALU_MUDAH")
    hard_count = sum(1 for q in report.question_analyses if q.highlight_status == "TERLALU_SULIT")

    summary_rows = [
        ("Course Title", report.config.title),
        ("Course / Exam Name", report.config.course_name),
        ("Course Code", report.config.course_code),
        ("Total Questions", report.config.total_questions),
        ("Pass Mark (%)", sm.pass_mark),
        ("Total Participants", sm.total_sheets),
        ("Participants Set A", sm.total_sheets_a),
        ("Participants Set B", sm.total_sheets_b),
        ("Overall Average Score", sm.average_score_total),
        ("Average Score Set A", sm.average_score_a),
        ("Average Score Set B", sm.average_score_b),
        ("Highest Score", sm.highest_score),
        ("Lowest Score", sm.lowest_score),
        ("Total Passed", sm.passed_count),
        ("Total Failed", sm.failed_count),
        ("Pass Rate (%)", sm.pass_percentage),
        ("Too Easy Questions (>90%)", easy_count),
        ("Too Difficult Questions (<50%)", hard_count),
    ]
    for r_idx, (k, v) in enumerate(summary_rows, start=2):
        ws_s.append([k, v])
        ws_s.cell(row=r_idx, column=1).border = thin_border
        ws_s.cell(row=r_idx, column=2).border = thin_border
        ws_s.cell(row=r_idx, column=2).alignment = Alignment(horizontal="center")

    ws_s.column_dimensions["A"].width = 36
    ws_s.column_dimensions["B"].width = 32

    wb.save(out_path)
    wb.close()

    if progress_callback:
        progress_callback(1.0, f"Finished saving Excel report: {out_path.name}")

    return out_path
