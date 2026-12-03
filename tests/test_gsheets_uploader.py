from datetime import datetime
import io
import json
from pathlib import Path
import re
import urllib.error
import urllib.request

from core.analyzer import analyze_exam_results
from core.gsheets_uploader import (
    build_gsheets_payload,
    extract_majority_exam_date_short,
    format_date_dd_mmm_yyyy,
    format_date_dd_mmmm_yyyy,
    format_scanned_exam_date,
    load_gsheets_webapp_url,
    upload_analysis_to_gsheets,
)
from core.models import (
    Exam,
    ExamConfig,
    Question,
    QuestionAnswerResult,
    SheetScanResult,
)


def _make_sample_report():
    config = ExamConfig(
        title="B737 MAX",
        course_name="PHASE 1 EXAMINATION",
        course_code="JCT-0274203",
        duration_minutes=60,
        total_questions=3,
        num_options=4,
        pass_mark=75.0,
    )
    questions = [
        Question(
            question_code="B737-29A-001",
            ata="29A",
            question_text="Hydraulic system A pressure?",
            options=["A", "B", "C", "D"],
            correct_answer="A",
            order_number=1,
        ),
        Question(
            question_code="01E29",
            ata="29",
            question_text="Standby pump activation?",
            options=["A", "B", "C", "D"],
            correct_answer="B",
            order_number=2,
        ),
        Question(
            question_code="HYD-003",
            ata="29",
            question_text="PTU operation condition?",
            options=["A", "B", "C", "D"],
            correct_answer="C",
            order_number=3,
        ),
    ]
    exam_a = Exam(config=config, set_name="A", questions=questions)
    exam_b = Exam(config=config, set_name="B", questions=questions)

    sheets_a = [
        SheetScanResult(
            sheet_index=1,
            detected_set="A",
            answers={
                1: QuestionAnswerResult(1, "A", "jelas", False),  # 100% -> >90%
                2: QuestionAnswerResult(2, "B", "jelas", False),
                3: QuestionAnswerResult(3, "A", "jelas", False),  # 0% -> <50%
            },
        ),
        SheetScanResult(
            sheet_index=2,
            detected_set="A",
            answers={
                1: QuestionAnswerResult(1, "A", "jelas", False),
                2: QuestionAnswerResult(2, "A", "jelas", False),  # 50% -> Normal
                3: QuestionAnswerResult(3, "D", "jelas", False),
            },
        ),
    ]
    return analyze_exam_results(exam_a, exam_b, sheets_a=sheets_a, sheets_b=[])


def test_google_apps_script_and_setup_guide_exist():
    """Verifikasi file skrip Google Apps Script, fungsi setup(), index.html & panduan tersedia."""
    script_path = Path("docs/google_apps_script.gs")
    guide_path = Path("docs/SETUP_GOOGLE_SHEETS.md")
    index_path = Path("docs/index.html")

    assert script_path.is_file()
    assert guide_path.is_file()
    assert index_path.is_file()

    content = script_path.read_text(encoding="utf-8")
    assert "function setup()" in content
    assert "function doPost(e)" in content
    assert "function getDashboardData()" in content
    assert "function submitQuestionReview(" in content
    assert "function formatDateDDMMMYYYY_" in content
    assert "Raw_Analysis_Log" in content
    assert "Dashboard" in content
    assert "Review_History" in content
    assert "Date of Exam" in content
    assert "Parent Code" in content
    assert "Replaced By" in content
    assert "Review Question" in content
    assert "Reviewed" in content
    assert "item.count >= 3" in content
    assert 'setNumberFormat("@")' in content
    assert "Question Text" not in content
    assert "Course Code" not in content
    assert "Last Updated" not in content

    html = index_path.read_text(encoding="utf-8")
    assert "EXAM QUESTION BANK" in html
    assert "Review Highlight" in html
    assert "Highlight Breakdown" in html
    assert "Review Question" in html
    assert "Reviewed" in html
    assert "Times Appeared" in html
    assert "Cumulative Rate (%)" in html
    assert "Date of Exam" in html
    assert "detailModal" in html
    assert "handleSubmitReview" in html
    assert "Parent Question Code" in html
    assert "Question Text" not in html
    assert "Last Course Code" not in html
    assert "Last Updated" not in html


def test_build_gsheets_payload_alphanumeric_question_codes():
    """Pastikan payload mengirim Question Code tanpa question_text & tanpa course_code, serta Date of Exam DD MMM YYYY."""
    assert format_date_dd_mmmm_yyyy(datetime(2026, 11, 30, 8, 45)) == "30 November 2026"
    assert format_date_dd_mmm_yyyy(datetime(2026, 11, 30, 8, 45)) == "30 Nov 2026"
    assert format_scanned_exam_date("241126", short_month=False) == "24 November 2026"
    assert format_scanned_exam_date("241126", short_month=True) == "24 Nov 2026"
    assert format_scanned_exam_date("??????") == "-"

    sheets = [
        SheetScanResult(sheet_index=1, detected_set="A", date_str="241128"),
        SheetScanResult(sheet_index=2, detected_set="A", date_str="241126"),
        SheetScanResult(sheet_index=3, detected_set="B", date_str="241126"),
    ]
    assert extract_majority_exam_date_short(sheets) == "24 Nov 2026"

    report = _make_sample_report()
    payload = build_gsheets_payload(report, sheets=sheets)

    assert "course_code" not in payload
    assert payload["date_of_exam"] == "24 Nov 2026"
    assert re.match(r"^\d{2} [A-Za-z]{3} \d{4}$", payload["date_of_exam"])
    assert payload["total_sheets"] == 2
    assert len(payload["questions"]) == 3

    for item in payload["questions"]:
        assert "question_text" not in item
        assert "course_code" not in item

    by_code = {q["question_code"]: q for q in payload["questions"]}
    assert isinstance(by_code["01E29"]["question_code"], str)
    assert by_code["B737-29A-001"]["total_rate"] == 100.0
    assert by_code["B737-29A-001"]["status"] == "Review Question"
    assert by_code["01E29"]["total_rate"] == 50.0
    assert by_code["01E29"]["status"] == "Normal"
    assert by_code["HYD-003"]["total_rate"] == 0.0
    assert by_code["HYD-003"]["status"] == "Review Question"


def test_upload_analysis_to_gsheets_skipped_when_url_empty():
    """Jika Web App URL kosong, fungsi wajib aman (status skipped, tidak error)."""
    report = _make_sample_report()
    res = upload_analysis_to_gsheets(report, webapp_url="")
    assert res["uploaded"] is False
    assert res["status"] == "skipped"


def test_upload_analysis_to_gsheets_success_mock(monkeypatch):
    """Uji pengiriman JSON ke Google Apps Script menggunakan mock HTTP (tanpa internet)."""
    report = _make_sample_report()
    captured = {}

    class DummyResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            return False

        def read(self):
            return json.dumps(
                {"status": "ok", "appended_rows": 3, "unique_questions": 3, "review_questions": 2}
            ).encode("utf-8")

    def fake_urlopen(req, timeout=12.0):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return DummyResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    res = upload_analysis_to_gsheets(
        report,
        webapp_url="https://script.google.com/macros/s/FAKE_DEPLOYMENT_ID/exec",
    )

    assert res["uploaded"] is True
    assert res["status"] == "ok"
    assert res["items_count"] == 3
    assert captured["method"] == "POST"
    assert len(captured["body"]["questions"]) == 3
    assert captured["body"]["questions"][0]["question_code"] == "B737-29A-001"


def test_upload_analysis_to_gsheets_offline_never_raises(monkeypatch):
    """Saat komputer sedang offline, fungsi mengembalikan status error dengan aman tanpa melempar exception."""
    report = _make_sample_report()

    def fake_offline_urlopen(req, timeout=12.0):
        raise urllib.error.URLError("getaddrinfo failed")

    monkeypatch.setattr(urllib.request, "urlopen", fake_offline_urlopen)

    res = upload_analysis_to_gsheets(
        report,
        webapp_url="https://script.google.com/macros/s/FAKE_DEPLOYMENT_ID/exec",
    )

    assert res["uploaded"] is False
    assert res["status"] == "error"
    assert "Offline" in res["message"]
    assert "Local files are saved safely" in res["message"]


def test_load_gsheets_webapp_url_from_config(tmp_path):
    """Pastikan pembacaan URL dari file JSON konfigurasi berjalan benar."""
    cfg = tmp_path / "gsheets_config.json"
    cfg.write_text(
        json.dumps({"webapp_url": "https://script.google.com/macros/s/TEST123/exec"}),
        encoding="utf-8",
    )
    assert load_gsheets_webapp_url(cfg) == "https://script.google.com/macros/s/TEST123/exec"
