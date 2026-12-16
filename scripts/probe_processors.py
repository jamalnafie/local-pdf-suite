import sys, traceback, json
from pathlib import Path
sys.path.insert(0, r"C:\Users\PC\Desktop\ilovepdf\local-pdf-suite\backend")
from app.processors import convert_to_pdf as c2, convert_from_pdf as c1, edit, optimize, security_tools, advanced, organized
TD = Path(r"C:\Users\PC\Desktop\ilovepdf\local-pdf-suite\test_data")
OUT = Path(r"C:\Users\PC\Desktop\ilovepdf\local-pdf-suite\backend\storage\probe"); OUT.mkdir(parents=True, exist_ok=True)

def probe(name, fn, *a, **kw):
    try:
        r = fn(*a, **kw)
        print("OK  ", name, "->", r)
    except Exception as e:
        print("FAIL", name)
        traceback.print_exc(limit=6)

probe("images", c2.images_to_pdf, [TD/"red.jpg", TD/"green.jpg"], OUT/"img.pdf")
probe("docx", c2.docx_to_pdf, TD/"report.docx", OUT/"doc.pdf")
probe("xlsx", c2.xlsx_to_pdf, TD/"sales.xlsx", OUT/"xls.pdf")
probe("pptx", c2.pptx_to_pdf, TD/"deck.pptx", OUT/"ppt.pdf")
probe("txt", c2.txt_to_pdf, (TD/"notes.txt").read_text(), OUT/"txt.pdf")
probe("html", c2.html_to_pdf, TD/"page.html", OUT/"html.pdf")
probe("optimize", optimize.optimize_pdf, TD/"large.pdf", OUT/"opt.pdf", "high")
probe("protect", security_tools.protect_pdf, TD/"multi.pdf", OUT/"prot.pdf", "pw123")
probe("redact", edit.redact, TD/"multi.pdf", OUT/"red.pdf", [{"page":0,"x":90,"y":910,"w":420,"h":40}])
probe("wm", edit.add_watermark, TD/"multi.pdf", OUT/"wm.pdf", text="WATERMARK-MARK", rotation=45.0)
probe("pn", edit.add_page_numbers, TD/"multi.pdf", OUT/"pn.pdf", position="bottom-center")
probe("crop", advanced.crop_pdf, TD/"multi.pdf", OUT/"cr.pdf", {"left":10,"top":10,"right":10,"bottom":10})
probe("pdfa", advanced.pdfa_conversion, TD/"multi.pdf", OUT/"pa.pdf")
probe("compare", advanced.compare_pdfs, TD/"multi.pdf", TD/"single.pdf")
probe("pptx-out", c1.pdf_to_pptx, TD/"multi.pdf", OUT/"s.pptx")
probe("xlsx-out", c1.pdf_to_xlsx, TD/"multi.pdf", OUT/"t.xlsx")
