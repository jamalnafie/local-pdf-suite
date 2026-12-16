"""Generate synthetic test fixtures into test_data/ (idempotent)."""
from __future__ import annotations
import io, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import pymupdf
from PIL import Image, ImageDraw, ImageFont

TD = Path(__file__).resolve().parents[1] / "test_data"
TD.mkdir(parents=True, exist_ok=True)


def pdf_with_text(path, pages, label="PageForge test PDF"):
    doc = pymupdf.open()
    for i in range(1, pages + 1):
        pg = doc.new_page(width=595, height=842)
        pg.insert_text((72, 100), f"{label} — page {i} of {pages}", fontsize=20)
        pg.insert_text((72, 700), "The quick brown fox jumps over the lazy dog.", fontsize=14)
    doc.save(str(path), garbage=3, deflate=True)
    doc.close()


def text_image_pdf(path):
    doc = pymupdf.open()
    pg = doc.new_page(width=595, height=842)
    pg.insert_text((72, 100), "Text and image document", fontsize=22)
    im = Image.new("RGB", (200, 200), (30, 120, 200))
    d = ImageDraw.Draw(im)
    d.ellipse([40, 40, 160, 160], fill=(250, 200, 0))
    buf = io.BytesIO(); im.save(buf, "PNG")
    pg.insert_image(pymupdf.Rect(100, 200, 300, 400), stream=buf.getvalue())
    doc.save(str(path), garbage=3, deflate=True)
    doc.close()


def scanned_pdf(path):
    """Image-only pages with big rendered text (OCR target)."""
    try:
        font = ImageFont.truetype("arial.ttf", 48)
    except Exception:
        font = ImageFont.load_default()
    doc = pymupdf.open()
    for word in ("HELLO", "WORLD"):
        im = Image.new("L", (800, 400), 255)
        d = ImageDraw.Draw(im)
        d.text((100, 150), word, font=font, fill=0)
        buf = io.BytesIO(); im.save(buf, "PNG")
        pg = doc.new_page(width=595, height=300)
        pg.insert_image(pymupdf.Rect(0, 0, 595, 300), stream=buf.getvalue())
    doc.save(str(path), garbage=3, deflate=True)
    doc.close()


def protected_pdf(path, password="secret"):
    import pikepdf
    tmp = TD / "_plain_for_encrypt.pdf"
    pdf_with_text(tmp, 2, "Encrypted document")
    pdf = pikepdf.open(str(tmp))
    pdf.save(str(path), encryption=pikepdf.Encryption(
        owner=password, user=password, R=6))
    pdf.close()
    tmp.unlink()


def large_pdf(path, pages=200):
    pdf_with_text(path, pages, "Large document sample")


def corrupted_pdf(path):
    src = TD / "multi.pdf"
    data = src.read_bytes()
    cut = data[: max(500, len(data) // 3)]
    Path(path).write_bytes(cut)


def images():
    im = Image.new("RGB", (640, 480), (240, 60, 60))
    d = ImageDraw.Draw(im)
    d.rectangle([100, 100, 540, 380], outline="white", width=6)
    for ext in ("jpg", "png", "webp"):
        im.save(TD / f"red.{ext}")
    im.save(TD / "red.tiff")
    im2 = Image.new("RGB", (500, 700), (20, 160, 90))
    im2.save(TD / "green.jpg")


def office_docs():
    import docx
    d = docx.Document()
    d.add_heading("Quarterly Report", level=1)
    d.add_paragraph("Revenue grew 14% versus last quarter.")
    d.add_paragraph("Alpha item. Beta item. Gamma item.")
    t = d.add_table(rows=2, cols=3)
    t.rows[0].cells[0].text = "Region"
    t.rows[0].cells[1].text = "Q1"
    t.rows[0].cells[2].text = "Q2"
    t.rows[1].cells[0].text = "EMEA"
    t.rows[1].cells[1].text = "120"
    t.rows[1].cells[2].text = "137"
    d.save(str(TD / "report.docx"))

    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.append(["Region", "Product", "Units"])
    ws.append(["EMEA", "Widget", 12])
    ws.append(["APAC", "Gadget", 31])
    wb.save(str(TD / "sales.xlsx"))

    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "Launch Plan"
    s.shapes.title.text_frame.paragraphs[0].runs[0].text = "Launch Plan"
    body = s.shapes.add_textbox(Inches(1), Inches(3), Inches(8),
                                Inches(2)).text_frame
    body.text = "Phase one: ship the local engine."
    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "Budget"
    prs.save(str(TD / "deck.pptx"))


def text_html():
    (TD / "notes.txt").write_text(
        "Meeting notes\n- ship v1\n- QA pass\n- release checklist\n", "utf-8")
    (TD / "page.html").write_text(
        "<html><head><title>Sample</title></head><body>"
        "<h1>Hello PageForge</h1><p>This HTML page is rendered locally.</p>"
        "<ul><li>one</li><li>two</li></ul></body></html>", "utf-8")


def main():
    pdf_with_text(TD / "single.pdf", 1)
    pdf_with_text(TD / "multi.pdf", 10)
    text_image_pdf(TD / "textimg.pdf")
    scanned_pdf(TD / "scanned.pdf")
    protected_pdf(TD / "protected.pdf")
    large_pdf(TD / "large.pdf")
    corrupted_pdf(TD / "corrupted.pdf")
    images()
    office_docs()
    text_html()
    print("fixtures in", TD)


if __name__ == "__main__":
    main()
