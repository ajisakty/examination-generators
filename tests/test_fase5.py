from pathlib import Path
import pytest
from core.models import (
    Exam,
    ExamConfig,
    Question,
    QuestionAnswerResult,
    SheetScanResult,
)
from core.analyzer import calculate_sheet_score, analyze_exam_results
from core.report_pdf import generate_analysis_report_pdf, generate_student_details_pdf
from core.report_excel import generate_analysis_report_excel
from core.excel_loader import load_and_validate_exam_excel, generate_exam_template_excel
from core.scanner import scan_pdf_batch, split_sheets_by_set


def test_calculate_sheet_score_floor_rounding():
    """
    Uji kalkulasi skor per lembar:
    - Pembulatan ke bawah (floor) ke integer terdekat.
    - 28 / 32 = 87.5% -> skor 87.
    - 23 / 32 = 71.875% -> skor 71.
    - 24 / 32 = 75.0% -> skor 75 (sama dengan pass_mark 75 -> is_passed = True).
    """
    keys = {i: "A" for i in range(1, 33)}

    # Lembar 28 benar
    answers_28 = {
        i: QuestionAnswerResult(
            question_number=i,
            selected_option="A" if i <= 28 else "B",
            status="jelas",
            needs_review=False,
        )
        for i in range(1, 33)
    }
    sheet_28 = SheetScanResult(sheet_index=1, detected_set="A", answers=answers_28)
    res_28 = calculate_sheet_score(sheet_28, keys, total_questions=32, pass_mark=75.0)

    assert res_28.correct_count == 28
    assert res_28.score == 87  # 87.5 dibulatkan ke bawah menjadi 87
    assert res_28.is_passed is True
    assert res_28.wrong_questions == [29, 30, 31, 32]

    # Lembar 23 benar (71.875% -> 71, gagal)
    answers_23 = {
        i: QuestionAnswerResult(
            question_number=i,
            selected_option="A" if i <= 23 else "B",
            status="jelas",
            needs_review=False,
        )
        for i in range(1, 33)
    }
    sheet_23 = SheetScanResult(sheet_index=2, detected_set="A", answers=answers_23)
    res_23 = calculate_sheet_score(sheet_23, keys, total_questions=32, pass_mark=75.0)

    assert res_23.correct_count == 23
    assert res_23.score == 71
    assert res_23.is_passed is False

    # Lembar 24 benar (75.0% -> 75, pas lulus)
    answers_24 = {
        i: QuestionAnswerResult(
            question_number=i,
            selected_option="A" if i <= 24 else "B",
            status="jelas",
            needs_review=False,
        )
        for i in range(1, 33)
    }
    sheet_24 = SheetScanResult(sheet_index=3, detected_set="A", answers=answers_24)
    res_24 = calculate_sheet_score(sheet_24, keys, total_questions=32, pass_mark=75.0)

    assert res_24.correct_count == 24
    assert res_24.score == 75
    assert res_24.is_passed is True


def test_highlight_rate_exact_boundaries():
    """
    Uji aturan PLAN.md:
    Highlight: rate > 90% (terlalu mudah) dan < 50% (terlalu sulit / periksa soal).
    Tepat 90% dan 50% TIDAK ditandai.
    """
    config = ExamConfig(
        title="Uji Highlight",
        course_name="Highlight Test",
        course_code="TST-001",
        duration_minutes=60,
        total_questions=5,
        num_options=4,
        pass_mark=75.0,
    )

    # Buat 5 butir soal
    # Q1: 10 peserta, 10 benar = 100% -> TERLALU_MUDAH
    # Q2: 10 peserta, 9 benar = 90% -> None (tepat 90% TIDAK ditandai)
    # Q3: 10 peserta, 7 benar = 70% -> None
    # Q4: 10 peserta, 5 benar = 50% -> None (tepat 50% TIDAK ditandai)
    # Q5: 10 peserta, 4 benar = 40% -> TERLALU_SULIT
    questions = [
        Question(question_code=f"QC-{i}", ata="21", question_text=f"Soal {i}", options=["A", "B", "C", "D"], correct_answer="A", order_number=i)
        for i in range(1, 6)
    ]
    exam_a = Exam(config=config, set_name="A", questions=questions)
    exam_b = Exam(config=config, set_name="B", questions=questions)

    # Buat 10 lembar jawaban Set A
    sheets_a = []
    for s_idx in range(1, 11):
        ans = {}
        # Q1: semua benar
        ans[1] = QuestionAnswerResult(question_number=1, selected_option="A", status="jelas", needs_review=False)
        # Q2: peserta 1..9 benar (90%)
        ans[2] = QuestionAnswerResult(question_number=2, selected_option="A" if s_idx <= 9 else "B", status="jelas", needs_review=False)
        # Q3: peserta 1..7 benar (70%)
        ans[3] = QuestionAnswerResult(question_number=3, selected_option="A" if s_idx <= 7 else "B", status="jelas", needs_review=False)
        # Q4: peserta 1..5 benar (50%)
        ans[4] = QuestionAnswerResult(question_number=4, selected_option="A" if s_idx <= 5 else "B", status="jelas", needs_review=False)
        # Q5: peserta 1..4 benar (40%)
        ans[5] = QuestionAnswerResult(question_number=5, selected_option="A" if s_idx <= 4 else "B", status="jelas", needs_review=False)

        sheets_a.append(SheetScanResult(sheet_index=s_idx, detected_set="A", answers=ans))

    report = analyze_exam_results(exam_a, exam_b, sheets_a=sheets_a, sheets_b=[])

    analyses = {q.question_code: q for q in report.question_analyses}
    assert analyses["QC-1"].total_rate == 100.0
    assert analyses["QC-1"].highlight_status == "TERLALU_MUDAH"

    assert analyses["QC-2"].total_rate == 90.0
    assert analyses["QC-2"].highlight_status is None  # Tepat 90% tidak ditandai

    assert analyses["QC-3"].total_rate == 70.0
    assert analyses["QC-3"].highlight_status is None

    assert analyses["QC-4"].total_rate == 50.0
    assert analyses["QC-4"].highlight_status is None  # Tepat 50% tidak ditandai

    assert analyses["QC-5"].total_rate == 40.0
    assert analyses["QC-5"].highlight_status == "TERLALU_SULIT"

    # Hanya QC-1 dan QC-5 yang masuk daftar highlighted_questions
    assert [q.question_code for q in report.highlighted_questions] == ["QC-1", "QC-5"]


def test_guard_unresolved_needs_review():
    """
    Memastikan analyze_exam_results menolak memproses jika masih ada
    lembar jawaban yang berstatus needs_review.
    """
    config = ExamConfig(
        title="Uji Guard",
        course_name="Guard Test",
        course_code="TST-002",
        duration_minutes=30,
        total_questions=1,
        num_options=4,
    )
    questions = [
        Question(question_code="QC-1", ata="21", question_text="Soal 1", options=["A", "B", "C", "D"], correct_answer="A", order_number=1)
    ]
    exam = Exam(config=config, set_name="A", questions=questions)

    # Lembar dengan needs_review = True
    sheet_ambiguous = SheetScanResult(
        sheet_index=1,
        detected_set="A",
        answers={1: QuestionAnswerResult(question_number=1, selected_option="A", status="ganda", needs_review=True)},
        needs_review=True,
    )

    with pytest.raises(ValueError, match="perlu review"):
        analyze_exam_results(exam, exam, sheets_a=[sheet_ambiguous], sheets_b=[])


def test_full_analysis_and_pdf_generation(tmp_path):
    """
    Uji integrasi menyeluruh:
    - Memuat fixture Exam Sample A dan B
    - Memindai PDF fixture scan Exam A (3 lembar) dan Exam B (3 lembar)
    - Menjalankan analyze_exam_results
    - Menghasilkan laporan PDF dengan generate_analysis_report_pdf
    - Memvalidasi isi laporan dan keberadaan file PDF
    """
    sample_a_path = Path("tests/fixtures/Exam Sample A.xlsx")
    sample_b_path = Path("tests/fixtures/Exam Sample B.xlsx")
    pdf_a_path = Path("tests/fixtures/exam A_261124_123544.pdf")
    pdf_b_path = Path("tests/fixtures/exam B_261124_123524.pdf")

    if not (pdf_a_path.is_file() and pdf_b_path.is_file()):
        pytest.skip("Fixture PDF scan tidak ditemukan")

    exam_a, _ = load_and_validate_exam_excel(sample_a_path, set_name="A")
    exam_b, _ = load_and_validate_exam_excel(sample_b_path, set_name="B")

    batch_a = scan_pdf_batch(pdf_a_path, total_questions=32, expected_set="A")
    batch_b = scan_pdf_batch(pdf_b_path, total_questions=32, expected_set="B")

    assert batch_a.total_sheets == 3
    assert batch_b.total_sheets == 3

    # Analisis hasil ujian
    report = analyze_exam_results(exam_a, exam_b, sheets_a=batch_a.sheets, sheets_b=batch_b.sheets)

    # Verifikasi ringkasan
    assert report.summary.total_sheets_a == 3
    assert report.summary.total_sheets_b == 3
    assert report.summary.total_sheets == 6
    assert len(report.sheet_scores) == 6
    assert len(report.question_analyses) == 32

    # Skor A1 (28/32 = 87), A2 (29/32 = 90), A3 (29/32 = 90) -> Rata-rata A ~ 89.0
    # Skor B1 (31/32 = 96), B2 (31/32 = 96), B3 (30/32 = 93) -> Rata-rata B ~ 95.0
    assert report.summary.passed_count == 6
    assert report.summary.pass_percentage == 100.0

    # Buat file PDF laporan
    out_pdf = tmp_path / "Laporan_Analisis_Hasil_Ujian.pdf"
    progress_log = []

    def p_cb(pct, msg):
        progress_log.append((pct, msg))

    res_path = generate_analysis_report_pdf(report, out_pdf, progress_callback=p_cb)

    assert res_path.is_file()
    assert res_path.stat().st_size > 2000  # File PDF terbentuk dan memiliki isi
    assert len(progress_log) >= 4
    assert progress_log[-1][0] == 1.0

    import pypdfium2 as pdfium
    rep_doc = pdfium.PdfDocument(str(res_path))
    full_txt = "\n".join(rep_doc[i].get_textpage().get_text_range() for i in range(len(rep_doc)))
    assert "3. HIGHLIGHTED QUESTIONS" not in full_txt
    assert "Too Easy" not in full_txt


def test_report_pdf_special_xml_characters(tmp_path):
    """Pastikan generate_analysis_report_pdf aman terhadap karakter <, >, dan & pada teks soal."""
    config = ExamConfig(
        title="Ujian <Sistem> & Kontrol",
        course_name="Sub <A&B>",
        course_code="JCT-01",
        duration_minutes=60,
        total_questions=1,
        num_options=4,
    )
    q = Question(
        question_code="QC<1>&2",
        ata="21&22",
        question_text="Apakah tekanan < 3000 psi & suhu > 90 C pada mode <CLOSED>?",
        options=["A", "B", "C", "D"],
        correct_answer="A",
        order_number=1,
    )
    exam = Exam(config=config, set_name="A", questions=[q])
    sheet = SheetScanResult(
        sheet_index=1,
        detected_set="A",
        answers={1: QuestionAnswerResult(question_number=1, selected_option="B", status="jelas", needs_review=False)},
    )
    report = analyze_exam_results(exam, exam, sheets_a=[sheet], sheets_b=[])
    out_pdf = tmp_path / "report_special_chars.pdf"
    res = generate_analysis_report_pdf(report, out_pdf)
    assert res.is_file() and res.stat().st_size > 1000


def test_generate_exam_template_excel_valid(tmp_path):
    """Uji file template yang disalin dari assets/Template Question.xlsx ada dan memiliki sheet wajib."""
    import openpyxl

    tpl_path = tmp_path / "Template Question.xlsx"
    res = generate_exam_template_excel(tpl_path)
    assert res.is_file()

    asset_tpl = Path("assets/Template Question.xlsx")
    if asset_tpl.is_file():
        assert res.stat().st_size == asset_tpl.stat().st_size

    wb = openpyxl.load_workbook(res, data_only=True)
    assert "Config" in wb.sheetnames
    assert "Questions" in wb.sheetnames
    wb.close()


def test_split_sheets_by_set_automatic_mode():
    """Uji fungsi pemisah otomatis lembar scan Set A, Set B, dan tidak dikenal ('?')."""
    s1 = SheetScanResult(sheet_index=1, detected_set="A")
    s2 = SheetScanResult(sheet_index=2, detected_set="B")
    s3 = SheetScanResult(sheet_index=3, detected_set="?")

    sheets_a, sheets_b, unknown = split_sheets_by_set([s1, s2, s3])
    assert len(sheets_a) == 1 and sheets_a[0].sheet_index == 1
    assert len(sheets_b) == 1 and sheets_b[0].sheet_index == 2
    assert len(unknown) == 1 and unknown[0].sheet_index == 3
    assert unknown[0].needs_review is True


def test_generate_analysis_report_excel_highlights(tmp_path):
    """Uji pembuatan file Excel hasil analisis soal (.xlsx) beserta warna highlight >90% dan <50%."""
    import openpyxl

    config = ExamConfig(
        title="Uji Export Excel Analisis",
        course_name="Excel Report Test",
        course_code="JCT-999",
        duration_minutes=60,
        total_questions=3,
        num_options=4,
        pass_mark=75.0,
    )
    questions = [
        Question(question_code="QC-EASY", ata="21", question_text="Soal Mudah", options=["A", "B", "C", "D"], correct_answer="A", order_number=1),
        Question(question_code="QC-NORM", ata="21", question_text="Soal Normal", options=["A", "B", "C", "D"], correct_answer="A", order_number=2),
        Question(question_code="QC-HARD", ata="24", question_text="Soal Sulit", options=["A", "B", "C", "D"], correct_answer="A", order_number=3),
    ]
    exam_a = Exam(config=config, set_name="A", questions=questions)
    exam_b = Exam(config=config, set_name="B", questions=questions)

    # 4 peserta: Q1 benar semua (100% > 90%), Q2 benar 3 (75% normal), Q3 benar 1 (25% < 50%)
    sheets_a = []
    for idx in range(1, 5):
        ans = {
            1: QuestionAnswerResult(1, "A", "jelas", False),
            2: QuestionAnswerResult(2, "A" if idx <= 3 else "B", "jelas", False),
            3: QuestionAnswerResult(3, "A" if idx == 1 else "B", "jelas", False),
        }
        sheets_a.append(SheetScanResult(sheet_index=idx, detected_set="A", trainee_id=f"58000{idx}", date_str="241126", course_code="JCT-999", answers=ans))

    report = analyze_exam_results(exam_a, exam_b, sheets_a=sheets_a, sheets_b=[])
    out_xlsx = tmp_path / "Laporan_Analisis.xlsx"
    res_path = generate_analysis_report_excel(report, out_xlsx, sheets_a=sheets_a, sheets_b=[])
    assert res_path.is_file()

    wb = openpyxl.load_workbook(res_path, data_only=True)
    assert set(wb.sheetnames) == {"Question Analysis", "Participant Summary", "Summary"}

    ws_q = wb["Question Analysis"]
    # Baris 2: QC-EASY (100% -> Review Question, warna hijau D4EDDA)
    assert ws_q.cell(row=2, column=1).value == "QC-EASY"
    assert ws_q.cell(row=2, column=15).value == 100.0
    assert ws_q.cell(row=2, column=16).value == "Review Question"
    assert "D4EDDA" in str(ws_q.cell(row=2, column=16).fill.start_color.rgb)

    # Baris 3: QC-NORM (75% -> Normal)
    assert ws_q.cell(row=3, column=1).value == "QC-NORM"
    assert ws_q.cell(row=3, column=15).value == 75.0
    assert ws_q.cell(row=3, column=16).value == "Normal"

    # Baris 4: QC-HARD (25% -> Review Question, warna merah muda F8D7DA)
    assert ws_q.cell(row=4, column=1).value == "QC-HARD"
    assert ws_q.cell(row=4, column=15).value == 25.0
    assert ws_q.cell(row=4, column=16).value == "Review Question"
    assert "F8D7DA" in str(ws_q.cell(row=4, column=16).fill.start_color.rgb)

    ws_p = wb["Participant Summary"]
    assert ws_p.cell(row=2, column=3).value == "24 November 2026"
    wb.close()


def test_generate_student_details_pdf_sections_and_page_breaks(tmp_path):
    """
    Uji Tahap 9: generate_student_details_pdf menghasilkan 1 file PDF gabungan
    yang memiliki 3 section per murid, dan setiap murid dimulai pada halaman baru.
    """
    import pypdfium2 as pdfium

    config = ExamConfig(
        title="Ujian Sistem Pesawat",
        course_name="Phase 1",
        course_code="JCT-0220408",
        duration_minutes=60,
        total_questions=3,
        num_options=4,
        pass_mark=75.0,
    )
    questions = [
        Question(question_code="QC-01", ata="21", question_text="Soal 1", options=["A", "B", "C", "D"], correct_answer="A", order_number=1),
        Question(question_code="QC-02", ata="21", question_text="Soal 2", options=["A", "B", "C", "D"], correct_answer="B", order_number=2),
        Question(question_code="QC-03", ata="24", question_text="Soal 3", options=["A", "B", "C", "D"], correct_answer="C", order_number=3),
    ]
    exam_a = Exam(config=config, set_name="A", questions=questions)
    exam_b = Exam(config=config, set_name="B", questions=questions)

    # 3 lembar jawaban (2 di Set A, 1 di Set B)
    s1 = SheetScanResult(
        sheet_index=1,
        detected_set="A",
        trainee_id="584001",
        date_str="241126",
        course_code="JCT-0220408",
        answers={
            1: QuestionAnswerResult(1, "A", "jelas", False),
            2: QuestionAnswerResult(2, "B", "jelas", False),
            3: QuestionAnswerResult(3, "C", "jelas", False),
        },
    )
    s2 = SheetScanResult(
        sheet_index=2,
        detected_set="A",
        trainee_id="584002",
        date_str="241126",
        course_code="JCT-0220408",
        answers={
            1: QuestionAnswerResult(1, "A", "jelas", False),
            2: QuestionAnswerResult(2, "A", "jelas", False),  # salah
            3: QuestionAnswerResult(3, "C", "jelas", False),
        },
    )
    s3 = SheetScanResult(
        sheet_index=3,
        detected_set="B",
        trainee_id="584003",
        date_str="241126",
        course_code="JCT-0220408",
        answers={
            1: QuestionAnswerResult(1, "D", "jelas", False),  # salah
            2: QuestionAnswerResult(2, "A", "jelas", False),  # salah
            3: QuestionAnswerResult(3, "C", "jelas", False),
        },
    )

    out_pdf = tmp_path / "Hasil_Jawaban_Siswa.pdf"
    res_path = generate_student_details_pdf(
        exam_a=exam_a,
        exam_b=exam_b,
        sheets_a=[s1, s2],
        sheets_b=[s3],
        output_pdf_path=out_pdf,
    )
    assert res_path.is_file() and res_path.stat().st_size > 2000

    doc = pdfium.PdfDocument(str(res_path))
    # 3 murid dengan 3 soal -> masing-masing 1 halaman (total tepat 3 halaman karena PageBreak)
    assert len(doc) == 3

    p1_text = doc[0].get_textpage().get_text_range()
    p2_text = doc[1].get_textpage().get_text_range()
    p3_text = doc[2].get_textpage().get_text_range()

    # Pastikan setiap halaman memuat 3 section milik murid masing-masing dengan nilai bulat dibulatkan ke bawah & tanggal DD MMMM YYYY
    assert "584001" in p1_text and "24 November 2026" in p1_text
    assert "SECTION 1" in p1_text and "SECTION 2" in p1_text and "SECTION 3" in p1_text
    assert "100" in p1_text and "100.00" not in p1_text
    assert "584002" in p2_text and "66" in p2_text and "66.67" not in p2_text
    assert "584003" in p3_text and "33" in p3_text and "33.33" not in p3_text


def test_analysis_relates_to_student_sheets_when_set_b_codes_differ():
    """
    Pastikan analisis butir soal (Rate A, Rate B, No B, dan Gabungan) selalu
    konsisten dengan hasil penilaian lembar jawaban Kode A dan Kode B, bahkan
    jika Question Code di Set B berbeda format atau tidak identik dengan Set A.
    """
    config = ExamConfig(
        title="B737 MAX",
        course_name="EXAMINATION 3",
        course_code="JCT-0274203",
        duration_minutes=18,
        total_questions=3,
        num_options=4,
        pass_mark=75.0,
    )
    qa_list = [
        Question(question_code="1", ata="29", question_text="Q1", options=[], correct_answer="D", order_number=1),
        Question(question_code="2", ata="29", question_text="Q2", options=[], correct_answer="D", order_number=2),
        Question(question_code="3", ata="29", question_text="Q3", options=[], correct_answer="C", order_number=3),
    ]
    # Di Set B: hanya kode '2' yang sama di No. 3, sedangkan No. 1 dan No. 2 memakai kode berbeda
    qb_list = [
        Question(question_code="B-01", ata="29", question_text="", options=[], correct_answer="C", order_number=1),
        Question(question_code="B-02", ata="29", question_text="", options=[], correct_answer="D", order_number=2),
        Question(question_code="2", ata="29", question_text="", options=[], correct_answer="D", order_number=3),
    ]
    exam_a = Exam(config=config, set_name="A", questions=qa_list)
    exam_b = Exam(config=config, set_name="B", questions=qb_list)

    sheet_a = SheetScanResult(
        sheet_index=1,
        detected_set="A",
        answers={
            1: QuestionAnswerResult(1, "D", "jelas", False),
            2: QuestionAnswerResult(2, "D", "jelas", False),
            3: QuestionAnswerResult(3, "C", "jelas", False),
        },
    )
    sheet_b = SheetScanResult(
        sheet_index=2,
        detected_set="B",
        answers={
            1: QuestionAnswerResult(1, "C", "jelas", False),
            2: QuestionAnswerResult(2, "D", "jelas", False),
            3: QuestionAnswerResult(3, "D", "jelas", False),
        },
    )

    rep = analyze_exam_results(exam_a, exam_b, sheets_a=[sheet_a], sheets_b=[sheet_b])
    assert rep.summary.average_score_a == 100.0
    assert rep.summary.average_score_b == 100.0

    # Semua No. B wajib terisi (1, 2, 3) dan semua Rate B wajib 100.0% (bukan '-' atau 0.0%)
    assert sorted(q.order_number_b for q in rep.question_analyses) == [1, 2, 3]
    for q in rep.question_analyses:
        assert q.rate_a == 100.0
        assert q.rate_b == 100.0
        assert q.total_rate == 100.0

