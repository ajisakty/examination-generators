import copy
from pathlib import Path
import openpyxl
import pytest

from gui.app import (
    get_user_downloads_dir,
    action_download_template,
    action_generate_exam_feature1,
    action_scan_automatic,
    action_scan_manual,
    action_export_analysis_feature2,
)
from core import (
    generate_answer_key_excel,
    load_and_validate_exam_excel,
    load_exams_from_answer_key,
)


@pytest.fixture(autouse=True)
def _isolate_gsheets_network_in_tests(monkeypatch):
    """Pastikan pytest tidak pernah mengirim data fixture ke URL Google Sheets sungguhan."""
    import core.gsheets_uploader as gsu

    monkeypatch.setattr(gsu, "load_gsheets_webapp_url", lambda config_path=None: "")


def test_get_user_downloads_dir():
    """Pastikan fungsi folder Downloads pengguna mengarah ke Path.home() / 'Downloads'."""
    dl_dir = get_user_downloads_dir()
    assert dl_dir == Path.home() / "Downloads"
    assert dl_dir.is_dir()


def test_action_download_template(tmp_path):
    """Uji tombol Download Format Template menyalin file assets/Template Question.xlsx."""
    out_file = action_download_template(output_dir=tmp_path)
    assert out_file.is_file()
    assert out_file.name == "Template Question.xlsx"

    asset_tpl = Path("assets/Template Question.xlsx")
    if asset_tpl.is_file():
        assert out_file.stat().st_size == asset_tpl.stat().st_size


def test_action_generate_exam_feature1(tmp_path):
    """Uji tombol Generate Fitur 1 menghasilkan PDF Set A, PDF Set B, dan Excel Kunci di folder tujuan."""
    sample_a = Path("tests/fixtures/Exam Sample A.xlsx")
    if not sample_a.is_file():
        pytest.skip("Fixture Exam Sample A.xlsx tidak ditemukan")

    progress_steps = []

    def track_prog(pct, msg):
        progress_steps.append((pct, msg))

    res = action_generate_exam_feature1(
        excel_path=sample_a,
        output_dir=tmp_path,
        seed=42,
        progress_callback=track_prog,
    )

    assert res["pdf_a"].is_file() and res["pdf_a"].stat().st_size > 5000
    assert res["pdf_b"].is_file() and res["pdf_b"].stat().st_size > 5000
    assert res["answer_key"].is_file()
    assert res["seed"] == 42
    assert len(progress_steps) >= 4
    assert progress_steps[-1][0] == 1.0

    exam_a, exam_b, msgs = load_exams_from_answer_key(res["answer_key"])
    assert len(msgs) == 0
    assert len(exam_a.questions) == 32
    assert len(exam_b.questions) == 32


@pytest.fixture
def harmonized_key_excel(tmp_path):
    """
    Membuat file Excel Kunci Jawaban dari Exam Sample A dan Exam Sample B
    (dengan menyamakan kunci kode soal 10 & 11 sesuai catatan PLAN.md Bagian 8).
    """
    path_a = Path("tests/fixtures/Exam Sample A.xlsx")
    path_b = Path("tests/fixtures/Exam Sample B.xlsx")
    if not (path_a.is_file() and path_b.is_file()):
        pytest.skip("Fixture Exam Sample A/B tidak ditemukan")

    exam_a, _ = load_and_validate_exam_excel(path_a, set_name="A")
    exam_b, _ = load_and_validate_exam_excel(path_b, set_name="B")

    # Samakan kunci soal kode 10 & 11 di exam_b dengan exam_a agar lolos validasi lintas-set
    map_a = {q.question_code: q for q in exam_a.questions}
    for qb in exam_b.questions:
        if qb.question_code in map_a:
            qb.correct_answer = map_a[qb.question_code].correct_answer
            qb.question_text = map_a[qb.question_code].question_text
            qb.options = copy.deepcopy(map_a[qb.question_code].options)

    key_path = tmp_path / "Kunci_Jawaban_Harmonized.xlsx"
    generate_answer_key_excel(exam_a, exam_b, key_path, seed=12345)
    return key_path


def test_action_scan_automatic_and_export_xlsx(tmp_path, harmonized_key_excel):
    """
    Uji Sub-Fitur A (Scan Otomatis) di Fitur 2:
    Mengupload PDF scan Set A dan Set B sekaligus, sistem otomatis memisahkan
    3 lembar Set A dan 3 lembar Set B berdasarkan Exam Code yang terbaca di lembar,
    lalu menghasilkan file analisis .xlsx di folder tujuan.
    """
    pdf_a = Path("tests/fixtures/exam A_261124_123544.pdf")
    pdf_b = Path("tests/fixtures/exam B_261124_123524.pdf")
    if not (pdf_a.is_file() and pdf_b.is_file()):
        pytest.skip("Fixture PDF scan A/B tidak ditemukan")

    scan_res = action_scan_automatic(
        key_excel_path=harmonized_key_excel,
        pdf_paths=[pdf_a, pdf_b],
        review_dir=tmp_path / "rev_auto",
    )

    assert len(scan_res["sheets_a"]) == 3
    assert len(scan_res["sheets_b"]) == 3
    assert len(scan_res["unknown_sheets"]) == 0

    export_res = action_export_analysis_feature2(
        exam_a=scan_res["exam_a"],
        exam_b=scan_res["exam_b"],
        sheets_a=scan_res["sheets_a"],
        sheets_b=scan_res["sheets_b"],
        output_dir=tmp_path,
    )

    assert export_res["excel_path"].is_file()
    assert export_res["analysis_pdf_path"].is_file()
    assert export_res["student_pdf_path"].is_file()
    assert "Analysis_Report" in export_res["analysis_pdf_path"].name
    assert "Student_Answer_Results" in export_res["student_pdf_path"].name

    import pypdfium2 as pdfium
    pdf_doc = pdfium.PdfDocument(str(export_res["student_pdf_path"]))
    # 6 murid (3 Set A + 3 Set B), masing-masing dimulai di halaman baru -> minimal 6 halaman
    assert len(pdf_doc) >= 6
    first_page_txt = pdf_doc[0].get_textpage().get_text_range()
    assert "SECTION 1" in first_page_txt and "SECTION 2" in first_page_txt

    wb = openpyxl.load_workbook(export_res["excel_path"], data_only=True)
    assert set(wb.sheetnames) == {"Question Analysis", "Participant Summary", "Summary"}
    ws_q = wb["Question Analysis"]
    assert ws_q.max_row == 33  # 1 header + 32 kode soal
    ws_p = wb["Participant Summary"]
    assert ws_p.max_row == 7   # 1 header + 6 peserta (3 Set A + 3 Set B)
    wb.close()


def test_action_scan_manual_and_export_xlsx(tmp_path, harmonized_key_excel):
    """
    Uji Sub-Fitur B (Scan Manual) di Fitur 2:
    Mengupload PDF scan Exam A dan Exam B pada kolom terpisah,
    lalu mengekspor file analisis .xlsx ke folder tujuan.
    """
    pdf_a = Path("tests/fixtures/exam A_261124_123544.pdf")
    pdf_b = Path("tests/fixtures/exam B_261124_123524.pdf")
    if not (pdf_a.is_file() and pdf_b.is_file()):
        pytest.skip("Fixture PDF scan A/B tidak ditemukan")

    scan_res = action_scan_manual(
        key_excel_path=harmonized_key_excel,
        pdf_a_path=pdf_a,
        pdf_b_path=pdf_b,
        review_dir=tmp_path / "rev_manual",
    )

    assert len(scan_res["sheets_a"]) == 3
    assert len(scan_res["sheets_b"]) == 3

    export_res = action_export_analysis_feature2(
        exam_a=scan_res["exam_a"],
        exam_b=scan_res["exam_b"],
        sheets_a=scan_res["sheets_a"],
        sheets_b=scan_res["sheets_b"],
        output_dir=tmp_path,
    )

    assert export_res["excel_path"].is_file()
    assert export_res["report"].summary.total_sheets == 6
    assert "gsheets_result" in export_res
    assert export_res["gsheets_result"]["status"] in ("ok", "skipped", "error")


def test_action_export_analysis_feature2_triggers_gsheets_upload(tmp_path, monkeypatch):
    """Pastikan Feature 2 otomatis memanggil upload_analysis_to_gsheets setelah 3 file lokal tersimpan."""
    import gui.app as gui_app
    from core.models import Exam, ExamConfig, Question, QuestionAnswerResult, SheetScanResult

    called = {}

    def fake_upload(report, sheets=None, progress_callback=None):
        called["course_code"] = report.config.course_code
        called["questions_count"] = len(report.question_analyses)
        called["sheets_count"] = len(sheets) if sheets is not None else 0
        return {
            "uploaded": True,
            "status": "ok",
            "message": "Uploaded 2 question item(s) to Google Sheets Dashboard.",
            "items_count": 2,
            "response": {"status": "ok"},
        }

    monkeypatch.setattr(gui_app, "upload_analysis_to_gsheets", fake_upload)

    cfg = ExamConfig(
        title="A320",
        course_name="EXAM 1",
        course_code="JCT-0274203",
        duration_minutes=30,
        total_questions=2,
        num_options=4,
        pass_mark=75.0,
    )
    qs = [
        Question("A320-29-01", "29", "Q1?", ["A", "B", "C", "D"], "A", 1),
        Question("A320-29-02", "29", "Q2?", ["A", "B", "C", "D"], "B", 2),
    ]
    exam_a = Exam(config=cfg, set_name="A", questions=qs)
    exam_b = Exam(config=cfg, set_name="B", questions=qs)
    s1 = SheetScanResult(
        sheet_index=1,
        detected_set="A",
        trainee_id="580001",
        date_str="301126",
        course_code="JCT-0274203",
        answers={
            1: QuestionAnswerResult(1, "A", "jelas", False),
            2: QuestionAnswerResult(2, "B", "jelas", False),
        },
    )

    res = action_export_analysis_feature2(
        exam_a=exam_a,
        exam_b=exam_b,
        sheets_a=[s1],
        sheets_b=[],
        output_dir=tmp_path,
    )

    assert res["excel_path"].is_file()
    assert res["analysis_pdf_path"].is_file()
    assert res["student_pdf_path"].is_file()
    assert res["gsheets_result"]["uploaded"] is True
    assert called["course_code"] == "JCT-0274203"
    assert called["questions_count"] == 2
    assert called["sheets_count"] == 1


def test_main_entrypoint_importable():
    """Pastikan main.py ada dan dapat diimpor dengan bersih untuk preview GUI & paket .exe."""
    import main as app_main

    assert Path("main.py").is_file()
    assert callable(app_main.main)

