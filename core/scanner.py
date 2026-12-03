"""
Modul Scanner Lembar Jawaban Ujian (OMR).
Membaca PDF scan berisi banyak lembar jawaban untuk satu set (A atau B).
Menggunakan ambang adaptif per lembar (tidak menggunakan angka tetap).
Prinsip: Ragu = tandai 'perlu_review' dan simpan crop gambar (tidak menebak diam-diam).
Backend murni tanpa GUI atau print langsung, mendukung progress_callback.
"""

from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image

from .models import QuestionAnswerResult, SheetScanResult, ScannerBatchResult
from .scanner_align import align_form_page, CANONICAL_WIDTH, CANONICAL_HEIGHT
from .form_profile import build_default_form_profile, detect_form_variant, FormProfile


# Cache profil form default untuk 3 opsi dan 4 opsi
_DEFAULT_PROFILES: Dict[int, FormProfile] = {
    3: build_default_form_profile(num_options=3),
    4: build_default_form_profile(num_options=4),
}


def suppress_red_ink(warped_bgr: np.ndarray) -> np.ndarray:
    """
    Menghasilkan citra grayscale yang mengabaikan warna merah (cetakan form dan coretan merah).
    Tinta merah memiliki nilai kanal R tinggi (terang seperti kertas), sedangkan tinta hitam,
    biru, atau pensil memiliki nilai kanal R rendah (gelap).
    """
    return warped_bgr[:, :, 2].copy()


def _normalize_course_code(code: str) -> str:
    """Menormalisasi kode kursus (hapus '-', spasi, dan huruf set A/B/R di akhir)."""
    cleaned = str(code or "").strip().upper().replace("-", "").replace(" ", "")
    if len(cleaned) > 10 and cleaned[-1] in ("A", "B", "R"):
        cleaned = cleaned[:-1]
    return cleaned


def read_exam_code(
    img_bgr_or_gray: np.ndarray,
    exam_boxes: Optional[Dict[str, Dict[str, int]]] = None,
) -> Tuple[str, List[str]]:
    """
    Membaca kode exam (A/B/R) di pojok kiri bawah dengan ambang adaptif per kotak
    dan mendeteksi bekas hapusan tipis (piksel abu-abu netral).

    Returns:
        Tuple[str, List[str]]: Huruf kode exam yang dipilih dan daftar pesan peringatan.
    """
    warnings: List[str] = []
    boxes = exam_boxes or _DEFAULT_PROFILES[4].exam_code_boxes

    if img_bgr_or_gray.ndim == 3:
        b_ch, g_ch, r_ch = [ch.astype(int) for ch in cv2.split(img_bgr_or_gray)]
    else:
        r_ch = img_bgr_or_gray.astype(int)
        g_ch = r_ch
        b_ch = r_ch

    active_counts: Dict[str, int] = {}
    faint_counts: Dict[str, int] = {}

    for label, b in boxes.items():
        bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
        cr = r_ch[by : by + bh, bx : bx + bw]
        cg = g_ch[by : by + bh, bx : bx + bw]
        cb = b_ch[by : by + bh, bx : bx + bw]

        # Ambang adaptif berdasarkan latar kertas lokal di dalam kotak
        box_bg = int(np.percentile(cr, 85))
        active_counts[label] = int(np.sum((box_bg - cr) > 30))

        # Deteksi bekas tanda tipis/terhapus (piksel abu-abu netral yang tersebar 2D, bukan garis tepi cetakan)
        ys, xs = np.where(((box_bg - cr) >= 15) & (np.abs(cr - cg) <= 2) & (np.abs(cr - cb) <= 2))
        if len(xs) >= 6 and float(np.std(xs)) > 1.2 and float(np.std(ys)) > 1.2:
            faint_counts[label] = len(xs)
        else:
            faint_counts[label] = 0

    sorted_codes = sorted(active_counts.keys(), key=lambda k: active_counts[k], reverse=True)
    best_code = sorted_codes[0]
    best_dp = active_counts[best_code]

    detected_code = best_code if best_dp >= 25 else "?"

    for code, f_count in faint_counts.items():
        if code != detected_code and f_count > 0 and active_counts[code] < 25:
            warnings.append(
                f"Peringatan: Terdeteksi bekas tanda tipis/terhapus di kotak kode exam {code} "
                f"(kode aktif terdeteksi: {detected_code})."
            )

    return detected_code, warnings


def read_grid_columns(
    gray_img: np.ndarray,
    columns_boxes: List[Dict[str, Dict[str, int]]],
    paper_mean: float,
) -> str:
    """
    Membaca rangkaian karakter/digit dari kisi kolom OMR (Trainee ID, Date, Course Code)
    menggunakan ambang adaptif per lembar dan baseline per kolom.
    """
    if not columns_boxes:
        return ""

    dark_threshold = paper_mean - 35.0
    chars: List[str] = []

    for col_map in columns_boxes:
        scores: Dict[str, float] = {}
        for ch, b in col_map.items():
            bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
            crop = gray_img[by : by + bh, bx : bx + bw]
            dp = int(np.sum(crop < dark_threshold))
            mean_dark = float(max(0.0, paper_mean - float(np.mean(crop))))
            scores[ch] = mean_dark + 1.5 * dp

        if not scores:
            chars.append("?")
            continue

        baseline = float(np.median(list(scores.values())))
        best_ch = max(scores, key=scores.get)
        net_score = scores[best_ch] - baseline

        if net_score >= 45.0:
            chars.append(best_ch)
        else:
            chars.append("?")

    return "".join(chars)


def scan_single_sheet(
    img_bgr: np.ndarray,
    sheet_index: int,
    total_questions: int = 100,
    expected_set: Optional[str] = None,
    review_output_dir: Optional[Path] = None,
    profile: Optional[FormProfile] = None,
    expected_course_code: Optional[str] = None,
) -> SheetScanResult:
    """
    Memproses satu lembar gambar scan:
    - Meluruskan halaman
    - Menggunakan profil form (3 opsi vs 4 opsi dari hasil kalibrasi)
    - Mengabaikan cetakan dan coretan warna merah
    - Membaca Exam Code, Trainee ID, Date, dan Course Code dengan ambang adaptif
    - Mengukur tinta pada setiap opsi jawaban dengan ambang adaptif per lembar
    - Melakukan sanity check (semua jawaban identik atau lembar kosong)
    - Mengklasifikasikan status jawaban dan menyimpan potongan gambar jika perlu_review
    """
    warped, align_warnings = align_form_page(img_bgr)
    gray = suppress_red_ink(warped)

    num_options = detect_form_variant(warped)
    current_profile = profile or _DEFAULT_PROFILES.get(num_options, _DEFAULT_PROFILES[4])

    # Baca Exam Code menggunakan gambar berwarna (untuk membedakan bekas hapusan netral vs cetakan merah)
    detected_set, code_warnings = read_exam_code(warped, current_profile.exam_code_boxes)
    warnings = list(align_warnings) + list(code_warnings)

    if expected_set and detected_set != "?" and detected_set != expected_set:
        warnings.append(
            f"Peringatan Lembar {sheet_index}: Kode exam terdeteksi '{detected_set}', "
            f"berbeda dari set yang dipilih pengguna ('{expected_set}')."
        )

    # Ambang adaptif per lembar (mengukur mean background kertas pada kanal bebas-merah)
    paper_sample = gray[200:300, 200:300]
    paper_mean = float(np.mean(paper_sample))
    dark_threshold = paper_mean - 35.0

    # Baca Trainee ID (6 digit), Date (6 digit), dan Course Code (3 huruf + 7 digit)
    trainee_id = read_grid_columns(gray, current_profile.trainee_id_boxes, paper_mean)
    date_str = read_grid_columns(gray, current_profile.date_boxes, paper_mean)
    cc_raw = read_grid_columns(gray, current_profile.course_code_boxes, paper_mean)
    course_code = f"{cc_raw[:3]}-{cc_raw[3:]}" if len(cc_raw) == 10 else cc_raw

    if expected_course_code and course_code and "?" not in course_code:
        if _normalize_course_code(course_code) != _normalize_course_code(expected_course_code):
            warnings.append(
                f"Peringatan Lembar {sheet_index}: Course Code terdeteksi '{course_code}', "
                f"berbeda dari Course Code ujian ('{expected_course_code}')."
            )

    answers: Dict[int, QuestionAnswerResult] = {}
    sheet_needs_review = False

    # Hitung baseline adaptif per huruf opsi (A/B/C/D) dari seluruh 100 kotak pada lembar ini
    # agar perbedaan ketebalan cetakan huruf merah [A], [B], [C], [D] terkompensasi per lembar.
    all_raw_scores: Dict[int, Dict[str, float]] = {}
    scores_by_letter: Dict[str, List[float]] = {}

    for q_idx in range(1, 101):
        q_key = str(q_idx)
        if q_key not in current_profile.answer_grid:
            break
        q_opts = current_profile.answer_grid[q_key]
        all_raw_scores[q_idx] = {}
        for opt_letter, b in q_opts.items():
            bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
            crop = gray[by : by + bh, bx : bx + bw]
            dp = int(np.sum(crop < dark_threshold))
            mean_darkness = float(max(0.0, paper_mean - float(np.mean(crop))))
            raw_sc = mean_darkness + 1.5 * dp
            all_raw_scores[q_idx][opt_letter] = raw_sc
            scores_by_letter.setdefault(opt_letter, []).append(raw_sc)

    letter_baselines: Dict[str, float] = {
        ltr: float(np.percentile(vals, 35)) if vals else 0.0
        for ltr, vals in scores_by_letter.items()
    }

    for q in range(1, total_questions + 1):
        q_str = str(q)
        if q_str not in current_profile.answer_grid:
            break

        opts_map = current_profile.answer_grid[q_str]
        raw_map = all_raw_scores.get(q, {})
        opt_scores: Dict[str, float] = {
            opt_letter: float(max(0.0, raw_map.get(opt_letter, 0.0) - letter_baselines.get(opt_letter, 0.0)))
            for opt_letter in opts_map.keys()
        }

        # Evaluasi opsi menggunakan skor bersih (di atas baseline huruf kosong lembar tersebut)
        sorted_opts = sorted(opt_scores.keys(), key=lambda k: opt_scores[k], reverse=True)
        top1 = sorted_opts[0]
        top2 = sorted_opts[1] if len(sorted_opts) > 1 else None

        score1 = opt_scores[top1]
        score2 = opt_scores[top2] if top2 else 0.0

        # Kategori status jawaban:
        selected_option: Optional[str] = None
        status: str = "jelas"
        needs_review: bool = False

        if score1 < 5.0:
            status = "kosong"
            selected_option = None
        elif 5.0 <= score1 < 8.0:
            status = "samar"
            needs_review = True
            selected_option = top1
        elif top2 and score2 >= 15.0 and score2 >= 0.65 * score1:
            status = "ganda"
            needs_review = True
            selected_option = None
        else:
            status = "jelas"
            selected_option = top1

        crop_path_str = None
        if needs_review:
            sheet_needs_review = True
            if review_output_dir:
                review_output_dir.mkdir(parents=True, exist_ok=True)
                # Potong seluruh area nomor soal (semua opsi A-C/D)
                all_xs = [b["x"] for b in opts_map.values()]
                all_ys = [b["y"] for b in opts_map.values()]
                min_x = max(0, min(all_xs) - 15)
                max_x = min(CANONICAL_WIDTH, max(all_xs) + 30)
                min_y = max(0, min(all_ys) - 5)
                max_y = min(CANONICAL_HEIGHT, max(all_ys) + 20)
                q_crop = warped[min_y:max_y, min_x:max_x]
                crop_file = review_output_dir / f"sheet_{sheet_index}_q{q}.png"
                cv2.imwrite(str(crop_file), q_crop)
                crop_path_str = str(crop_file)

        answers[q] = QuestionAnswerResult(
            question_number=q,
            selected_option=selected_option,
            status=status,
            needs_review=needs_review,
            scores=opt_scores,
            crop_image_path=crop_path_str,
        )

    # Sanity checks per lembar:
    valid_answers = [ans.selected_option for ans in answers.values() if ans.selected_option is not None]
    total_evaluated = len(answers)

    # 1. Sanity check: sebagian besar kotak kosong / tidak berubah
    if total_evaluated >= 5 and len(valid_answers) <= total_evaluated * 0.1:
        sheet_needs_review = True
        warnings.append(
            f"Peringatan Lembar {sheet_index}: Sebagian besar kotak jawaban kosong atau tidak terisi "
            f"({len(valid_answers)}/{total_evaluated} terisi). Perlu review manual."
        )

    # 2. Sanity check: semua jawaban yang terisi seragam/identik
    if len(valid_answers) >= 5:
        from collections import Counter
        counts = Counter(valid_answers)
        most_common_opt, most_common_count = counts.most_common(1)[0]
        if most_common_count >= len(valid_answers) * 0.95:
            sheet_needs_review = True
            warnings.append(
                f"Peringatan Lembar {sheet_index}: Jawaban peserta sangat seragam "
                f"('{most_common_opt}' sebanyak {most_common_count}/{len(valid_answers)}). Perlu review manual."
            )

    return SheetScanResult(
        sheet_index=sheet_index,
        detected_set=detected_set,
        trainee_id=trainee_id,
        date_str=date_str,
        course_code=course_code,
        answers=answers,
        warnings=warnings,
        needs_review=sheet_needs_review,
    )


def scan_pdf_batch(
    pdf_path: str | Path,
    total_questions: int = 32,
    expected_set: Optional[str] = None,
    review_output_dir: Optional[str | Path] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None,
    expected_course_code: Optional[str] = None,
) -> ScannerBatchResult:
    """
    Memproses file PDF scan gabungan berisi banyak lembar jawaban.
    
    Args:
        pdf_path: Lokasi file PDF scan.
        total_questions: Jumlah nomor soal yang akan dievaluasi (default 32).
        expected_set: "A" atau "B" (opsional, untuk validasi kesesuaian set).
        review_output_dir: Direktori untuk menyimpan potongan gambar "perlu_review".
        progress_callback: Fungsi callback progres (persen: 0.0 - 1.0, pesan: str).
        
    Returns:
        ScannerBatchResult: Hasil pemindaian batch lengkap.
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"File PDF scan tidak ditemukan: {path}")

    review_dir = Path(review_output_dir) if review_output_dir else None

    doc = pdfium.PdfDocument(path)
    total_sheets = len(doc)
    sheets_result: List[SheetScanResult] = []
    total_reviews = 0

    if progress_callback:
        progress_callback(0.05, f"Membuka file PDF ({total_sheets} halaman)...")

    for p_idx in range(total_sheets):
        if progress_callback:
            pct = 0.05 + 0.9 * (p_idx / total_sheets)
            progress_callback(pct, f"Memindai lembar ke-{p_idx+1} dari {total_sheets}...")

        # Render halaman ke gambar scale 2.0 (~150-200 DPI)
        pil_img = doc[p_idx].render(scale=2.0).to_pil()
        bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

        sheet_res = scan_single_sheet(
            img_bgr=bgr,
            sheet_index=p_idx + 1,
            total_questions=total_questions,
            expected_set=expected_set,
            review_output_dir=review_dir,
            expected_course_code=expected_course_code,
        )

        if sheet_res.needs_review:
            total_reviews += 1

        sheets_result.append(sheet_res)

    if progress_callback:
        progress_callback(1.0, f"Selesai memindai {total_sheets} lembar.")

    return ScannerBatchResult(
        pdf_path=str(path),
        total_sheets=total_sheets,
        sheets=sheets_result,
        review_count=total_reviews,
    )


def split_sheets_by_set(
    sheets: List[SheetScanResult],
) -> Tuple[List[SheetScanResult], List[SheetScanResult], List[SheetScanResult]]:
    """
    Memisahkan daftar lembar hasil scan secara otomatis berdasarkan Exam Code (detected_set)
    untuk mendukung fitur Scan Otomatis:
    - sheets_a: lembar dengan detected_set == 'A'
    - sheets_b: lembar dengan detected_set == 'B'
    - unknown_sheets: lembar dengan detected_set selain 'A' dan 'B' (otomatis ditandai needs_review = True)
    """
    sheets_a: List[SheetScanResult] = []
    sheets_b: List[SheetScanResult] = []
    unknown_sheets: List[SheetScanResult] = []

    for s in sheets:
        code = str(s.detected_set or "").strip().upper()
        if code == "A":
            sheets_a.append(s)
        elif code == "B":
            sheets_b.append(s)
        else:
            s.needs_review = True
            if not any("Kode exam belum teridentifikasi" in w for w in s.warnings):
                s.warnings.append(
                    f"Peringatan Lembar {s.sheet_index}: Kode exam belum teridentifikasi ('{s.detected_set}'). "
                    f"Pilih set A atau B pada tahap review."
                )
            unknown_sheets.append(s)

    return sheets_a, sheets_b, unknown_sheets
