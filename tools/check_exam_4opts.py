"""
CATATAN PENTING:
File ini HANYA alat uji coba (test runner) untuk membaca scan lembar jawaban 4 opsi.
Seluruh proses membaca Excel soal, memindai PDF lembar jawaban (Exam Code, ID Number,
Tanggal, Course Code, dan jawaban soal), serta menghitung nilai menggunakan modul `core/`.
Dilarang membuat logika scanner, koordinat kotak, atau rumus nilai sendiri di dalam file ini.
"""

import argparse
import sys
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.analyzer import calculate_sheet_score
from core.excel_loader import load_and_validate_exam_excel
from core.scanner import scan_pdf_batch


def main():
    parser = argparse.ArgumentParser(
        description="Alat Uji Fitur 2: Pengecekan Scan Lembar Jawaban 4 Opsi menggunakan core/."
    )
    parser.add_argument(
        "--excel", "-e",
        default=str(ROOT_DIR / "tests" / "fixtures" / "Exam Sample A.xlsx"),
        help="Path ke file Excel soal/kunci (default: tests/fixtures/Exam Sample A.xlsx)",
    )
    parser.add_argument(
        "--pdf", "-p",
        default=str(ROOT_DIR / "tests" / "fixtures" / "exam A_261124_123544.pdf"),
        help="Path ke file PDF lembar jawaban scan 4 opsi (default: tests/fixtures/exam A_261124_123544.pdf)",
    )
    parser.add_argument(
        "--set", "-s",
        default=None,
        help="Set ujian yang diharapkan: A atau B (opsional)",
    )
    parser.add_argument(
        "--output", "-o",
        default=str(ROOT_DIR / "output" / "check_exam_4opts_results.xlsx"),
        help="Path file output Excel .xlsx (default: output/check_exam_4opts_results.xlsx)",
    )
    args = parser.parse_args()

    excel_path = Path(args.excel)
    pdf_path = Path(args.pdf)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not excel_path.is_file() or not pdf_path.is_file():
        print("Error: File input Excel atau PDF tidak ditemukan.")
        sys.exit(1)

    # 1. Baca soal dan kunci jawaban melalui core.excel_loader
    exam, _ = load_and_validate_exam_excel(excel_path, set_name=args.set or "A")
    keys = {q.order_number: q.correct_answer for q in exam.questions if q.order_number}
    question_codes = {q.order_number: q.question_code for q in exam.questions if q.order_number}
    total_q = len(exam.questions)

    print("=" * 110)
    print("ALAT UJI SCANNER 4 OPSI (MURNI MENGGUNAKAN CORE ENGINE)")
    print("=" * 110)
    print(f"File PDF          : {pdf_path.resolve()}")
    print(f"File Excel Acuan  : {excel_path.resolve()} (Course Code Excel: {exam.config.course_code})")
    print(f"Total Soal        : {total_q} butir")

    # 2. Pindai PDF lembar jawaban melalui core.scanner.scan_pdf_batch
    batch = scan_pdf_batch(
        pdf_path=pdf_path,
        total_questions=total_q,
        expected_set=args.set,
        expected_course_code=exam.config.course_code,
    )
    print(f"Hasil Scan        : {batch.total_sheets} lembar selesai dipindai (Perlu Review: {batch.review_count})")

    results = []
    print("\n" + "=" * 115)
    header_title = (
        f"{'Hal':<4} | {'ID (Core)':<8} | {'Tgl (Core)':<8} | {'CC (Core)':<12} | "
        f"{'Set':<3} | {'Review':<6} | {'Q1-Q' + str(total_q):<32} | {'Benar':<6} | {'Skor':<4}"
    )
    print(header_title)
    print("=" * 115)

    for sheet in batch.sheets:
        # Seluruh metadata diambil murni dari hasil scan core.scanner (bukan dari Excel!)
        trainee_id = sheet.trainee_id
        exam_date = sheet.date_str
        scanned_cc = sheet.course_code
        detected_set = sheet.detected_set

        # Hitung skor melalui core.analyzer.calculate_sheet_score
        score_res = calculate_sheet_score(
            sheet=sheet,
            key_by_order=keys,
            total_questions=total_q,
            pass_mark=exam.config.pass_mark,
            set_name=detected_set,
        )

        q_scores = [
            0 if q_no in score_res.wrong_questions else 1
            for q_no in range(1, total_q + 1)
        ]
        q_str_preview = "".join(str(s) for s in q_scores[:32])
        rev_label = "REVIEW" if sheet.needs_review else "OK"
        benar_str = f"{score_res.correct_count}/{total_q}"

        print(
            f"{sheet.sheet_index:<4} | {trainee_id:<9} | {exam_date:<10} | {scanned_cc:<12} | "
            f"{detected_set:<3} | {rev_label:<6} | {q_str_preview:<32} | {benar_str:<6} | {score_res.score:>4}"
        )
        for w in sheet.warnings:
            print(f"     [Peringatan Core] {w}")

        results.append({
            "id": trainee_id,
            "date": exam_date,
            "course_code": scanned_cc,
            "exam_code": detected_set,
            "q_scores": q_scores,
            "score": score_res.score,
        })

    print("=" * 115)

    # 3. Simpan ke Excel (.xlsx)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Hasil Pengecekan 4 Opsi"

    total_cols = 4 + total_q + 1
    row1 = ["ID", "Tanggal", "Course Code", "Exam Code"] + [question_codes.get(q, q) for q in range(1, total_q + 1)] + ["Nilai"]
    row2 = ["", "", "", ""] + [f"Q{q}" for q in range(1, total_q + 1)] + [""]
    ws.append(row1)
    ws.append(row2)

    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    for r in (1, 2):
        for c in range(1, total_cols + 1):
            cell = ws.cell(row=r, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border

    for col_idx in (1, 2, 3, 4, total_cols):
        ws.merge_cells(start_row=1, start_column=col_idx, end_row=2, end_column=col_idx)

    for r_idx, res in enumerate(results, start=3):
        row_vals = [res["id"], res["date"], res["course_code"], res["exam_code"]] + res["q_scores"] + [res["score"]]
        ws.append(row_vals)
        for c_idx in range(1, total_cols + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center")

    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 6)

    wb.save(output_path)
    print(f">> Hasil berhasil diekspor ke file Excel: {output_path.resolve()}\n")


if __name__ == "__main__":
    main()
