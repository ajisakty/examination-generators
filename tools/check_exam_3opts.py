"""
CATATAN PENTING:
File ini HANYA alat uji coba (test runner) untuk membaca scan lembar jawaban 3 opsi.
Seluruh proses membaca gambar, meluruskan halaman, mendeteksi Exam Code, ID Number,
Tanggal, Course Code, jawaban soal, serta menghitung nilai menggunakan modul `core/`.
Dilarang membuat logika scanner, koordinat kotak, atau rumus nilai sendiri di dalam file ini.
"""

import argparse
import csv
import sys
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.analyzer import calculate_sheet_score
from core.scanner import scan_pdf_batch


def main():
    parser = argparse.ArgumentParser(
        description="Alat Uji Fitur 2: Pengecekan Scan Lembar Jawaban 3 Opsi menggunakan core/."
    )
    parser.add_argument(
        "--pdf", "-p",
        default=str(ROOT_DIR / "tests" / "fixtures" / "answer sheet and result_exam 4.pdf"),
        help="Path ke file PDF lembar jawaban scan 3 opsi",
    )
    parser.add_argument(
        "--gt", "-g",
        default=str(ROOT_DIR / "tests" / "fixtures" / "ground_truth_3opsi.csv"),
        help="Path ke file CSV ground truth sebagai pembanding hasil core/",
    )
    parser.add_argument(
        "--questions", "-q",
        type=int,
        default=12,
        help="Jumlah soal yang dievaluasi (default: 12)",
    )
    parser.add_argument(
        "--output", "-o",
        default=str(ROOT_DIR / "output" / "check_exam_3opts_results.xlsx"),
        help="Path file output Excel .xlsx (default: output/check_exam_3opts_results.xlsx)",
    )
    parser.add_argument(
        "--sheet", "-s",
        type=int,
        default=None,
        help="Cek nomor lembar tertentu secara detail (1..N) (opsional)",
    )
    args = parser.parse_args()

    pdf_path = Path(args.pdf)
    gt_path = Path(args.gt)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not pdf_path.is_file():
        print(f"Error: File PDF '{pdf_path}' tidak ditemukan.")
        sys.exit(1)

    gt_data = {}
    if gt_path.is_file():
        with open(gt_path, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                halaman = int(row["halaman"])
                gt_data[halaman] = {
                    "set": row["set"],
                    "jumlah_soal": int(row["jumlah_soal"]),
                    "jumlah_salah": int(row["jumlah_salah"]),
                    "nilai_tulisan_tangan": int(row.get("nilai_tulisan_tangan", 0)),
                }

    print("=" * 105)
    print("ALAT UJI SCANNER 3 OPSI (MURNI MENGGUNAKAN CORE ENGINE)")
    print("=" * 105)
    print(f"File PDF   : {pdf_path.resolve()}")
    if gt_data:
        print(f"Pembanding : {gt_path.resolve()} ({len(gt_data)} lembar)")
    print(f"Total Soal : {args.questions} nomor")

    # 1. Panggil core.scanner.scan_pdf_batch satu kali
    batch = scan_pdf_batch(pdf_path, total_questions=args.questions)
    print(f"Hasil Scan : {batch.total_sheets} lembar selesai dipindai (Perlu Review: {batch.review_count})")

    # Kunci referensi diambil dari lembar S=0 (Lembar 2 untuk Set A, Lembar 14 untuk Set B)
    # sebagaimana dijelaskan pada PLAN.md Bagian 8 (24 lembar lama tanpa Excel kunci).
    sheet_map = {s.sheet_index: s for s in batch.sheets}
    key_a = {q: sheet_map[2].answers[q].selected_option for q in range(1, args.questions + 1)} if 2 in sheet_map else {}
    key_b = {q: sheet_map[14].answers[q].selected_option for q in range(1, args.questions + 1)} if 14 in sheet_map else {}

    results = []
    mismatches = []

    print("\n" + "=" * 115)
    header_title = (
        f"{'Hal':<4} | {'ID (Core)':<8} | {'Tgl (Core)':<8} | {'Course Code':<12} | "
        f"{'Set':<3} | {'Review':<6} | {'Q1-Q' + str(args.questions):<16} | {'Skor':<5} | {'Cek GT':<10}"
    )
    print(header_title)
    print("=" * 115)

    for sheet in batch.sheets:
        sheet_idx = sheet.sheet_index
        # Gunakan murni hasil pembacaan dari core/ (tanpa menimpa dari CSV ground truth)
        detected_set = sheet.detected_set
        trainee_id = sheet.trainee_id
        exam_date = sheet.date_str
        course_code = sheet.course_code

        ref_key = key_a if detected_set == "A" else (key_b if detected_set == "B" else {})
        score_res = calculate_sheet_score(
            sheet=sheet,
            key_by_order=ref_key,
            total_questions=args.questions,
            set_name=detected_set,
        )

        q_scores = [
            0 if q_no in score_res.wrong_questions else 1
            for q_no in range(1, args.questions + 1)
        ]
        q_str_preview = "".join(str(s) for s in q_scores)
        rev_label = "REVIEW" if sheet.needs_review else "OK"

        # Bandingkan secara jujur terhadap CSV ground truth jika ada
        gt_status = "-"
        if sheet_idx in gt_data:
            gt = gt_data[sheet_idx]
            actual_wrong = len(score_res.wrong_questions)
            set_ok = detected_set == gt["set"]
            wrong_ok = actual_wrong == gt["jumlah_salah"]
            score_ok = score_res.score == gt["nilai_tulisan_tangan"]
            if set_ok and wrong_ok and score_ok:
                gt_status = "COCOK"
            else:
                gt_status = f"BEDA(S={actual_wrong}/{gt['jumlah_salah']})"
                mismatches.append(sheet_idx)

        print(
            f"{sheet_idx:<4} | {trainee_id:<9} | {exam_date:<10} | {course_code:<12} | "
            f"{detected_set:<3} | {rev_label:<6} | {q_str_preview:<16} | {score_res.score:>5} | {gt_status:<10}"
        )

        results.append({
            "hal": sheet_idx,
            "id": trainee_id,
            "date": exam_date,
            "course_code": course_code,
            "exam_code": detected_set,
            "q_scores": q_scores,
            "score": score_res.score,
        })

    print("=" * 115)
    if gt_data:
        if not mismatches:
            print(">> VERIFIKASI GROUND TRUTH: 100% COCOK (Set, Jumlah Salah, dan Skor cocok di semua lembar).")
        else:
            print(f">> VERIFIKASI GROUND TRUTH: Ditemukan ketidaksesuaian pada lembar: {mismatches}")

    # Simpan ke Excel (.xlsx)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Hasil Pengecekan 3 Opsi"

    total_cols = 4 + args.questions + 1
    row1 = ["ID", "Tanggal", "Course Code", "Exam Code"] + list(range(1, args.questions + 1)) + ["Nilai"]
    row2 = ["", "", "", ""] + [f"Q{q}" for q in range(1, args.questions + 1)] + [""]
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

    if args.sheet and args.sheet in sheet_map:
        target = sheet_map[args.sheet]
        ref_key = key_a if target.detected_set == "A" else key_b
        print("=" * 50)
        print(f"DETAIL LEMBAR KE-{args.sheet} (DARI CORE)")
        print("=" * 50)
        print(f"ID Peserta    : {target.trainee_id}")
        print(f"Tanggal       : {target.date_str}")
        print(f"Course Code   : {target.course_code}")
        print(f"Detected Set  : {target.detected_set}")
        print(f"Status Review : {'PERLU REVIEW' if target.needs_review else 'OK'}")
        for w in target.warnings:
            print(f"Peringatan    : {w}")
        for q in range(1, args.questions + 1):
            ans_obj = target.answers[q]
            kunci = ref_key.get(q, "-")
            print(f"No {q:02d} | Kunci: {kunci} | Terbaca: {ans_obj.selected_option or '-'} ({ans_obj.status})")


if __name__ == "__main__":
    main()
