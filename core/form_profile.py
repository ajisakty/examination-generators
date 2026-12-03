"""
Modul profil form dan tata letak kisi lembar jawaban (3 opsi vs 4 opsi).
Mendefinisikan koordinat kanonikal kotak jawaban 1-100 dan area metadata form.
Mendukung export/import profil ke/dari format JSON dan deteksi otomatis varian form.
"""

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np


@dataclass
class BoxCoord:
    """Koordinat bounding box (x, y, w, h) pada kanvas kanonikal (1200 x 1700)."""
    x: int
    y: int
    w: int
    h: int


@dataclass
class FormProfile:
    """Profil lengkap posisi kotak-kotak pada form lembar jawaban."""
    num_options: int                     # 3 atau 4 opsi
    canvas_width: int = 1200
    canvas_height: int = 1700
    # Map: str(question_number: 1..100) -> {"A": BoxCoord, "B": BoxCoord, ...}
    answer_grid: Dict[str, Dict[str, Dict[str, int]]] = field(default_factory=dict)
    # Kotak Exam Code ("A", "B", "R")
    exam_code_boxes: Dict[str, Dict[str, int]] = field(default_factory=dict)
    # Kisi Trainee ID (6 digit x 10 baris 0-9)
    trainee_id_boxes: List[Dict[str, Dict[str, int]]] = field(default_factory=list)
    # Kisi Date (6 digit)
    date_boxes: List[Dict[str, Dict[str, int]]] = field(default_factory=list)
    # Kisi Course Code
    course_code_boxes: List[Dict[str, Dict[str, int]]] = field(default_factory=list)

    def to_json(self, file_path: str | Path) -> None:
        p = Path(file_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def from_json(cls, file_path: str | Path) -> "FormProfile":
        p = Path(file_path)
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)


def build_default_form_profile(num_options: int = 4) -> FormProfile:
    """
    Menghasilkan FormProfile default berdasarkan pengukuran kanonikal lembar resmi GMF/U-013 R2
    pada kanvas standar (1200 x 1700).

    Layout Form:
    - Jawaban (100 Nomor = 4 Blok x 25 Baris):
      - Baris Y: 802..1515 px (25 baris)
      - 4 Opsi (A-D): Blok 1 [341..425], Blok 2 [539..626], Blok 3 [736..823], Blok 4 [933..1020]
      - 3 Opsi (A-C): Blok 1 [320..431], Blok 2 [516..628], Blok 3 [715..823], Blok 4 [909..1019]
    - Exam Code (A, B, R): Pojok kiri bawah di bawah EXAMINATION CODE (x=127, y=1330..1442)
    - Course Code: 3 kolom huruf A-Z (x=117..174) + 7 kolom digit 0-9 (x=232..402)
    - Date: 6 kolom digit 0-9 (x=462..602, y=451..717)
    - Trainee ID: 6 kolom digit 0-9 (x=911..1051, y=451..717)
    """
    profile = FormProfile(num_options=num_options)
    options = ["A", "B", "C", "D"] if num_options == 4 else ["A", "B", "C"]

    # 4 Blok Kolom Jawaban
    if num_options == 4:
        block_cols = [
            [341, 368, 396, 425],
            [539, 567, 596, 626],
            [736, 764, 794, 823],
            [933, 961, 991, 1020],
        ]
    else:
        block_cols = [
            [320, 375, 431],
            [516, 571, 628],
            [715, 768, 823],
            [909, 964, 1019],
        ]

    # Kotak Examination Code (A, B, R) di pojok kiri bawah
    exam_boxes = {
        "A": {"x": 127, "y": 1330, "w": 26, "h": 26},
        "B": {"x": 127, "y": 1386, "w": 26, "h": 26},
        "R": {"x": 127, "y": 1442, "w": 26, "h": 26},
    }

    row_y = [
        802, 831, 861, 891, 920,
        949, 979, 1009, 1042, 1068,
        1098, 1131, 1158, 1188, 1220,
        1247, 1278, 1310, 1335, 1370,
        1397, 1423, 1457, 1484, 1515,
    ]
    box_w = 16
    box_h = 16

    # Susun 100 nomor jawaban
    q_num = 1
    for block_idx in range(4):
        cols = block_cols[block_idx]
        for row_idx in range(25):
            cy = row_y[row_idx]
            opts_map = {}
            for opt_idx, opt_letter in enumerate(options):
                cx = cols[opt_idx]
                opts_map[opt_letter] = {
                    "x": cx - box_w // 2,
                    "y": cy - box_h // 2,
                    "w": box_w,
                    "h": box_h,
                }
            profile.answer_grid[str(q_num)] = opts_map
            q_num += 1

    profile.exam_code_boxes = exam_boxes

    # Koordinat baris digit 0-9 dan huruf A-Z untuk metadata
    digit_row_y = [451, 481, 510, 540, 569, 599, 628, 658, 688, 717]
    letter_row_y = [round(451 + i * 29.56) for i in range(26)]
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    meta_box_w = 16
    meta_box_h = 16

    def _build_digit_columns(col_x_list: List[int]) -> List[Dict[str, Dict[str, int]]]:
        columns = []
        for cx in col_x_list:
            col_map: Dict[str, Dict[str, int]] = {}
            for d_idx, cy in enumerate(digit_row_y):
                col_map[str(d_idx)] = {
                    "x": cx - meta_box_w // 2,
                    "y": cy - meta_box_h // 2,
                    "w": meta_box_w,
                    "h": meta_box_h,
                }
            columns.append(col_map)
        return columns

    # Kisi Trainee ID (6 kolom digit 0-9 di kanan atas)
    id_col_x = [911, 939, 967, 995, 1023, 1051]
    profile.trainee_id_boxes = _build_digit_columns(id_col_x)

    # Kisi Date (6 kolom digit 0-9 di tengah atas)
    date_col_x = [462, 489, 517, 546, 574, 602]
    profile.date_boxes = _build_digit_columns(date_col_x)

    # Kisi Course Code (3 kolom huruf A-Z + 7 kolom digit 0-9 di kiri atas)
    cc_letter_col_x = [117, 146, 174]
    cc_digit_col_x = [232, 260, 288, 317, 345, 373, 402]
    course_code_cols: List[Dict[str, Dict[str, int]]] = []

    for cx in cc_letter_col_x:
        col_map: Dict[str, Dict[str, int]] = {}
        for l_idx, cy in enumerate(letter_row_y):
            col_map[letters[l_idx]] = {
                "x": cx - meta_box_w // 2,
                "y": cy - meta_box_h // 2,
                "w": meta_box_w,
                "h": meta_box_h,
            }
        course_code_cols.append(col_map)

    course_code_cols.extend(_build_digit_columns(cc_digit_col_x))
    profile.course_code_boxes = course_code_cols

    return profile


def detect_form_variant(img_bgr: np.ndarray) -> int:
    """
    Mendeteksi varian form secara otomatis (3 opsi vs 4 opsi).
    
    Prinsip:
    Mengukur intensitas warna merah cetakan pada area jawaban (y: 480..1300, x: 100..1100).
    Form 4 opsi memiliki 400 bulatan merah (total piksel merah > 37,000).
    Form 3 opsi memiliki 300 bulatan merah (total piksel merah <= 37,000).
    
    Returns:
        3 atau 4 (jumlah opsi jawaban).
    """
    sub = img_bgr[480:1300, 100:1100]
    b, g, r = cv2.split(sub)
    diff = r.astype(int) - b.astype(int)
    red_count = int(np.sum(diff > 20))

    # Threshold antara nilai 3-opsi (~32,000) dan 4-opsi (~36,000+)
    # Diukur dari fixture: 3-opsi ≈ 32,445 dan 4-opsi ≈ 36,847 (diff > 20)
    if red_count > 34500:
        return 4
    return 3


def render_profile_overlay(img_bgr: np.ndarray, profile: FormProfile) -> np.ndarray:
    """
    Menggambar visualisasi kotak-kotak profil di atas gambar scan yang sudah diluruskan
    untuk verifikasi visual kecocokan posisi kotak form.
    """
    overlay = img_bgr.copy()

    # Warna garis overlay (BGR): Hijau untuk jawaban, Biru untuk metadata
    grid_color = (0, 255, 0)
    meta_color = (255, 0, 0)

    # Gambar kotak jawaban 1 - 100
    for q_str, opts in profile.answer_grid.items():
        for opt_str, b in opts.items():
            cv2.rectangle(
                overlay,
                (b["x"], b["y"]),
                (b["x"] + b["w"], b["y"] + b["h"]),
                grid_color,
                1,
            )

    # Gambar kotak exam code
    for code, b in profile.exam_code_boxes.items():
        cv2.rectangle(
            overlay,
            (b["x"], b["y"]),
            (b["x"] + b["w"], b["y"] + b["h"]),
            meta_color,
            2,
        )

    # Gambar kotak Trainee ID (ungu), Date (oranye), dan Course Code (cyan)
    for col_map in profile.trainee_id_boxes:
        for b in col_map.values():
            cv2.rectangle(overlay, (b["x"], b["y"]), (b["x"] + b["w"], b["y"] + b["h"]), (255, 0, 255), 1)

    for col_map in profile.date_boxes:
        for b in col_map.values():
            cv2.rectangle(overlay, (b["x"], b["y"]), (b["x"] + b["w"], b["y"] + b["h"]), (0, 165, 255), 1)

    for col_map in profile.course_code_boxes:
        for b in col_map.values():
            cv2.rectangle(overlay, (b["x"], b["y"]), (b["x"] + b["w"], b["y"] + b["h"]), (255, 200, 0), 1)

    return overlay
