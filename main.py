"""
Titik masuk utama (Entry Point) aplikasi desktop Exam Generator.
Jalankan file ini untuk membuka tampilan antarmuka grafis (GUI):
    .venv\\Scripts\\python.exe main.py
"""

from gui.app import ExamGeneratorApp


def main() -> None:
    app = ExamGeneratorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
