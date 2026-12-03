"""
Package GUI (Front-End) untuk aplikasi desktop Exam Generator.
Seluruh pemrosesan memanggil fungsi dari package `core/`.
"""

from .app import (
    get_user_downloads_dir,
    action_download_template,
    action_generate_exam_feature1,
    action_scan_automatic,
    action_scan_manual,
    action_export_analysis_feature2,
    ExamGeneratorApp,
)

__all__ = [
    "get_user_downloads_dir",
    "action_download_template",
    "action_generate_exam_feature1",
    "action_scan_automatic",
    "action_scan_manual",
    "action_export_analysis_feature2",
    "ExamGeneratorApp",
]
