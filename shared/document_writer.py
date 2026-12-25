"""Word helpers for discussion and thesis documents. Requires python-docx."""
from pathlib import Path
from io import BytesIO
from tempfile import NamedTemporaryFile
from docx import Document
from docx.shared import Pt, Mm

def new_document(title):
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Mm(210), Mm(297)
    page.left_margin = page.right_margin = Mm(20)
    page.top_margin = page.bottom_margin = Mm(18)
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(title, 0)
    return doc

def append_quarter(doc, period):
    period = period.strip()
    if not period or any(p.style.name == "Heading 1" and p.text.strip().casefold() == period.casefold() for p in doc.paragraphs):
        raise ValueError("Missing or duplicate quarter")
    doc.add_heading(period, 1).paragraph_format.page_break_before = True

def save_checked(doc, path, original=None):
    """Supply original bytes from the latest read when updating a file."""
    path = Path(path)
    if path.suffix.lower() != ".docx" or path.is_symlink():
        raise ValueError("Expected an ordinary Word file")
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = BytesIO()
    doc.save(buf)
    Document(BytesIO(buf.getvalue()))
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(buf.getvalue())
    staged = Path(tmp.name)
    try:
        if original is None:
            import os
            os.link(staged, path)
        else:
            if path.read_bytes() != original:
                raise ValueError("Document changed. Reopen before merging edits.")
            staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)
