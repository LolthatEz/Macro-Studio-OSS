import shutil
import os


def resolve_tesseract_cmd():
    direct = shutil.which("tesseract")
    if direct:
        return direct
    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
    ]
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return ""


def run_startup_checks(gw_module, pytesseract_module, tesseract_cmd=""):
    issues = []
    if gw_module is None:
        issues.append("Optional dependency missing: install pygetwindow for window focus/anchor features.")
    if pytesseract_module is None:
        issues.append("Optional dependency missing: install pytesseract and Tesseract for OCR features.")
    else:
        cmd = tesseract_cmd or resolve_tesseract_cmd()
        if not cmd:
            issues.append("Tesseract executable not found in PATH. OCR steps will not work.")
    return issues
