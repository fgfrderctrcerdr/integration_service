# backend/api/md_files_api.py
"""
Инструкции в виде Markdown:
- /api/instruction-html — отрендеренный HTML (для читаемой модалки на фронте);
- /api/download-instruction-pdf, /api/download-history-instruction-pdf — настоящий
  PDF (с кириллицей через шрифт DejaVu).
"""
import logging
import os
import re
from io import BytesIO
from xml.sax.saxutils import escape

import markdown
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["MD Files"])

# Файлы инструкций по ключу.
_DOCS = {
    "dashboard": ("MD/ИНСТРУКЦИЯ_DASHBOARD.md", "Инструкция: Сопоставление фотографий"),
    "history": ("MD/ИНСТРУКЦИЯ_HISTORY.md", "Инструкция: История сопоставлений"),
    "upload": ("MD/ИНСТРУКЦИЯ_UPLOAD.md", "Инструкция: Загрузка на сервер"),
}

# --- Шрифт с кириллицей для PDF (иначе reportlab рисует квадраты) ---------
_FONT = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_MONO = "Courier"  # моноширинный для `кода`
try:
    _base = "/usr/share/fonts/truetype/dejavu"
    pdfmetrics.registerFont(TTFont("DejaVuSans", f"{_base}/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", f"{_base}/DejaVuSans-Bold.ttf"))
    pdfmetrics.registerFont(TTFont("DejaVuMono", f"{_base}/DejaVuSansMono.ttf"))
    pdfmetrics.registerFontFamily(
        "DejaVuSans", normal="DejaVuSans", bold="DejaVuSans-Bold",
        italic="DejaVuSans", boldItalic="DejaVuSans-Bold",
    )
    # DejaVuMono — моноширинный С КИРИЛЛИЦЕЙ (Courier кириллицу не умеет → квадраты).
    _FONT, _FONT_BOLD, _MONO = "DejaVuSans", "DejaVuSans-Bold", "DejaVuMono"
except Exception as exc:  # шрифта нет — откатываемся на Helvetica (латиница)
    logger.warning("DejaVu font not registered (%r), PDF Cyrillic may break", exc)


def _inline(text: str) -> str:
    """Экранируем спецсимволы, затем включаем **жирный** и `моноширинный`."""
    text = escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", rf'<font face="{_MONO}">\1</font>', text)
    return text


def md_to_pdf(md_path: str, title: str) -> bytes:
    with open(md_path, "r", encoding="utf-8") as f:
        md_content = f.read()

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=title)
    base = getSampleStyleSheet()

    title_style = ParagraphStyle("T", parent=base["Heading1"], fontName=_FONT_BOLD,
                                 fontSize=22, textColor="#1a202c", spaceAfter=22,
                                 alignment=TA_CENTER, leading=26)
    h2 = ParagraphStyle("H2", parent=base["Heading2"], fontName=_FONT_BOLD,
                        fontSize=15, textColor="#2d3748", spaceBefore=16, spaceAfter=8, leading=19)
    h3 = ParagraphStyle("H3", parent=base["Heading3"], fontName=_FONT_BOLD,
                        fontSize=12.5, textColor="#4a5568", spaceBefore=10, spaceAfter=6, leading=16)
    body = ParagraphStyle("B", parent=base["BodyText"], fontName=_FONT,
                          fontSize=10.5, textColor="#2d3748", spaceAfter=6, leading=15)
    bullet = ParagraphStyle("L", parent=body, leftIndent=16, spaceAfter=3)
    quote = ParagraphStyle("Q", parent=body, leftIndent=14, textColor="#555555")

    story = [Paragraph(_inline(title), title_style), Spacer(1, 0.2 * inch)]

    for raw in md_content.split("\n"):
        line = raw.rstrip()
        s = line.strip()
        if not s:
            story.append(Spacer(1, 0.06 * inch))
            continue
        if s.startswith("# "):
            story.append(Paragraph(_inline(s[2:]), title_style))
        elif s.startswith("## "):
            story.append(Paragraph(_inline(s[3:]), h2))
        elif s.startswith("### "):
            story.append(Paragraph(_inline(s[4:]), h3))
        elif s.startswith("#### "):
            story.append(Paragraph(_inline(s[5:]), h3))
        elif s.startswith("---"):
            continue  # горизонтальная линия — пропускаем
        elif s.startswith(("- ", "* ")):
            story.append(Paragraph("• " + _inline(s[2:]), bullet))
        elif re.match(r"^\d+\.\s", s):
            story.append(Paragraph(_inline(s), bullet))
        elif s.startswith("> "):
            story.append(Paragraph(_inline(s[2:]), quote))
        elif s.startswith("|"):
            continue  # строки таблиц в PDF пропускаем (в модалке они рендерятся)
        else:
            story.append(Paragraph(_inline(s), body))

    doc.build(story)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf


@router.get("/instruction-html")
async def instruction_html(doc: str = "dashboard"):
    """Отрендеренный HTML инструкции — фронт вставляет его в модалку."""
    md_path, _ = _DOCS.get(doc, _DOCS["dashboard"])
    if not os.path.exists(md_path):
        raise HTTPException(status_code=404, detail="Файл инструкции не найден")
    with open(md_path, "r", encoding="utf-8") as f:
        text = f.read()
    html = markdown.markdown(text, extensions=["extra", "sane_lists", "nl2br"])
    return Response(content=html, media_type="text/html; charset=utf-8")


def _pdf_response(doc_key: str, filename: str) -> Response:
    md_path, title = _DOCS[doc_key]
    if not os.path.exists(md_path):
        raise HTTPException(status_code=404, detail="Файл инструкции не найден")
    try:
        pdf_bytes = md_to_pdf(md_path, title)
    except Exception as e:
        logger.exception("PDF build failed")
        raise HTTPException(status_code=500, detail=f"Ошибка создания PDF: {e}")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/download-instruction-pdf")
async def download_instruction_pdf():
    return _pdf_response("dashboard", "Instrukciya_Sopostavlenie.pdf")


@router.get("/download-history-instruction-pdf")
async def download_history_instruction_pdf():
    return _pdf_response("history", "Instrukciya_Istoriya.pdf")
