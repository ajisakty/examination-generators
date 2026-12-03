"""
Modul pengirim hasil analisis butir soal ke Google Spreadsheet (via Google Apps Script Web App)
serta pemformat tanggal ujian (DD MMMM YYYY untuk laporan lokal & DD MMM YYYY untuk Dashboard).
Backend murni tanpa tampilan GUI atau print langsung.
Menggunakan library standar Python (json & urllib.request) dan aman saat offline (tidak crash).
"""

from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any, Callable, Dict, Optional, Sequence
import urllib.error
import urllib.request

from .models import ExamAnalysisReport, SheetScanResult

PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "assets" / "gsheets_config.json"
DEFAULT_GSHEETS_WEBAPP_URL = ""

_ENGLISH_MONTHS_FULL = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

_ENGLISH_MONTHS_SHORT = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def format_date_dd_mmmm_yyyy(dt: Optional[datetime] = None) -> str:
    """Menghasilkan format tanggal 'DD MMMM YYYY' (contoh: '24 November 2026')."""
    d = dt or datetime.now()
    return f"{d.day:02d} {_ENGLISH_MONTHS_FULL[d.month - 1]} {d.year}"


def format_date_dd_mmm_yyyy(dt: Optional[datetime] = None) -> str:
    """Menghasilkan format tanggal bulan singkat 'DD MMM YYYY' (contoh: '24 Nov 2026')."""
    d = dt or datetime.now()
    return f"{d.day:02d} {_ENGLISH_MONTHS_SHORT[d.month - 1]} {d.year}"


def parse_scanned_date_6digit(date_str: Optional[str]) -> Optional[datetime]:
    """
    Mengubah string 6 digit DDMMYY dari lembar jawaban (contoh: '241126') menjadi objek datetime.
    Mengembalikan None apabila kosong, memuat '?', atau bukan tanggal kalender yang valid.
    """
    if not date_str:
        return None
    raw = str(date_str).strip()
    if len(raw) != 6 or not raw.isdigit():
        return None
    dd = int(raw[0:2])
    mm = int(raw[2:4])
    yy = int(raw[4:6])
    year = 2000 + yy
    try:
        return datetime(year, mm, dd)
    except ValueError:
        return None


def format_scanned_exam_date(date_str: Optional[str], short_month: bool = False) -> str:
    """
    Memformat nilai date_str hasil scan lembar jawaban:
    - Jika 6 digit DDMMYY valid (contoh '241126'):
      -> '24 November 2026' (short_month=False) atau '24 Nov 2026' (short_month=True).
    - Jika kosong atau seluruhnya '?' / '-': mengembalikan '-'.
    - Jika sebagian '?' atau angka tidak valid: mengembalikan '-' bila memuat '?', atau string aslinya.
    """
    if not date_str:
        return "-"
    raw = str(date_str).strip()
    if not raw or set(raw) <= {"?", "-", " "}:
        return "-"

    parsed = parse_scanned_date_6digit(raw)
    if parsed is not None:
        return format_date_dd_mmm_yyyy(parsed) if short_month else format_date_dd_mmmm_yyyy(parsed)

    if "?" in raw:
        return "-"
    return raw


def extract_majority_exam_date_short(
    sheets: Optional[Sequence[SheetScanResult]] = None,
    fallback_dt: Optional[datetime] = None,
) -> str:
    """
    Mengambil tanggal ujian (format 'DD MMM YYYY', contoh '24 Nov 2026') berdasarkan tanggal
    valid yang paling banyak muncul (modus) pada lembar jawaban peserta.
    Jika seluruh lembar tidak memiliki tanggal valid, memakai tanggal fallback / hari ini.
    """
    if sheets:
        valid_dates = []
        for s in sheets:
            dt = parse_scanned_date_6digit(getattr(s, "date_str", None))
            if dt is not None:
                valid_dates.append(dt.date())
        if valid_dates:
            most_common_date, _ = Counter(valid_dates).most_common(1)[0]
            return format_date_dd_mmm_yyyy(
                datetime(most_common_date.year, most_common_date.month, most_common_date.day)
            )
    return format_date_dd_mmm_yyyy(fallback_dt)


def load_gsheets_webapp_url(config_path: Optional[str | Path] = None) -> str:
    """
    Membaca Web App URL Google Apps Script dari urutan prioritas:
    1. Path config eksplisit (bila diberikan)
    2. File eksternal 'gsheets_config.json' di sebelah file .exe (jika dibundel PyInstaller)
    3. File 'assets/gsheets_config.json'
    4. Konstanta DEFAULT_GSHEETS_WEBAPP_URL
    """
    candidates = []
    if config_path is not None:
        candidates.append(Path(config_path))
    else:
        if getattr(sys, "frozen", False):
            candidates.append(Path(sys.executable).resolve().parent / "gsheets_config.json")
        candidates.append(DEFAULT_CONFIG_PATH)

    for path in candidates:
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                url = str(data.get("webapp_url") or "").strip()
                if url:
                    return url
            except Exception:
                continue

    return DEFAULT_GSHEETS_WEBAPP_URL.strip()


def build_gsheets_payload(
    report: ExamAnalysisReport,
    sheets: Optional[Sequence[SheetScanResult]] = None,
    date_of_exam: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Menyusun payload JSON dari ExamAnalysisReport untuk dikirim ke Google Apps Script.
    - Tidak mengirim teks soal (question_text) maupun course_code.
    - Mengirim date_of_exam dalam format bulan singkat 'DD MMM YYYY' (contoh: '24 Nov 2026').
    """
    exam_date_str = (
        str(date_of_exam).strip()
        if date_of_exam
        else extract_majority_exam_date_short(sheets)
    )

    questions_payload = []
    for qa in report.question_analyses:
        is_review = qa.highlight_status in ("TERLALU_MUDAH", "TERLALU_SULIT")
        questions_payload.append(
            {
                "question_code": str(qa.question_code).strip(),
                "ata": str(qa.ata).strip(),
                "order_number_a": qa.order_number_a,
                "order_number_b": qa.order_number_b,
                "correct_answer": str(qa.correct_answer).strip(),
                "correct_count_a": int(qa.correct_count_a),
                "total_participants_a": int(qa.total_participants_a),
                "rate_a": qa.rate_a,
                "correct_count_b": int(qa.correct_count_b),
                "total_participants_b": int(qa.total_participants_b),
                "rate_b": qa.rate_b,
                "total_correct": int(qa.total_correct),
                "total_participants": int(qa.total_participants),
                "total_rate": float(qa.total_rate),
                "status": "Review Question" if is_review else "Normal",
            }
        )

    return {
        "date_of_exam": exam_date_str,
        "course_title": str(report.config.title).strip(),
        "course_name": str(report.config.course_name).strip(),
        "total_sheets": int(report.summary.total_sheets),
        "questions": questions_payload,
    }


def upload_analysis_to_gsheets(
    report: ExamAnalysisReport,
    webapp_url: Optional[str] = None,
    config_path: Optional[str | Path] = None,
    timeout: float = 12.0,
    progress_callback: Optional[Callable[[float, str], None]] = None,
    sheets: Optional[Sequence[SheetScanResult]] = None,
    date_of_exam: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Mengirim seluruh daftar analisis butir soal ke Google Spreadsheet melalui Web App URL.
    Fungsi ini TIDAK pernah melempar exception jaringan agar file lokal tetap aman saat offline.
    """
    target_url = (webapp_url if webapp_url is not None else load_gsheets_webapp_url(config_path)).strip()
    if not target_url:
        return {
            "uploaded": False,
            "status": "skipped",
            "message": "Skipped — Google Sheets Web App URL is not configured in assets/gsheets_config.json.",
            "items_count": 0,
            "response": None,
        }

    if not target_url.startswith(("https://", "http://")):
        return {
            "uploaded": False,
            "status": "error",
            "message": "Failed — Invalid Google Sheets Web App URL format.",
            "items_count": 0,
            "response": None,
        }

    payload = build_gsheets_payload(report, sheets=sheets, date_of_exam=date_of_exam)
    items_count = len(payload["questions"])

    if progress_callback:
        progress_callback(0.95, "Uploading question analysis data to Google Sheets Dashboard...")

    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url=target_url,
        data=body_bytes,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_resp = resp.read().decode("utf-8", errors="replace").strip()

        parsed_resp: Optional[Dict[str, Any]] = None
        if raw_resp:
            try:
                parsed_resp = json.loads(raw_resp)
            except ValueError:
                parsed_resp = {"raw": raw_resp}

        if isinstance(parsed_resp, dict) and parsed_resp.get("status") == "error":
            err_msg = parsed_resp.get("message") or "Remote Apps Script returned an error."
            return {
                "uploaded": False,
                "status": "error",
                "message": f"Failed — Google Sheets script error: {err_msg}",
                "items_count": 0,
                "response": parsed_resp,
            }

        return {
            "uploaded": True,
            "status": "ok",
            "message": f"Uploaded {items_count} question item(s) to Google Sheets Dashboard.",
            "items_count": items_count,
            "response": parsed_resp,
        }

    except urllib.error.HTTPError as he:
        return {
            "uploaded": False,
            "status": "error",
            "message": f"Failed — HTTP {he.code} when connecting to Google Sheets (local files saved safely).",
            "items_count": 0,
            "response": None,
        }
    except (urllib.error.URLError, TimeoutError, OSError) as ne:
        reason = getattr(ne, "reason", ne)
        return {
            "uploaded": False,
            "status": "error",
            "message": f"Offline / Connection failed ({reason}) — Local files are saved safely.",
            "items_count": 0,
            "response": None,
        }
    except Exception as exc:
        return {
            "uploaded": False,
            "status": "error",
            "message": f"Failed — Unexpected error during Google Sheets upload: {exc}",
            "items_count": 0,
            "response": None,
        }
