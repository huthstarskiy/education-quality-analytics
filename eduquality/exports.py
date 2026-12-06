"""Формирование отчетов в CSV, Excel и PDF из переданных результатов расчетов."""

import csv
import io
import math
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

MIME_TYPES = {
    "csv": "text/csv; charset=utf-8", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def normalized_value(value):
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    if isinstance(value, str):
        return value.replace("\x00", "")
    return value


def safe_spreadsheet_value(value):
    value = normalized_value(value)
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    # Числовые ячейки остаются числовыми, длинные идентификаторы — строковыми.
    if re.fullmatch(r"-?(?:0|[1-9]\d*)(?:\.\d+)?", stripped) and len(stripped) <= 15:
        return float(stripped) if "." in stripped else int(stripped)
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(columns, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([safe_spreadsheet_value(column) for column in columns])
    for row in rows:
        writer.writerow([safe_spreadsheet_value(value) for value in row])
    return stream.getvalue().encode("utf-8-sig")


def write_excel(title, columns, rows, note=""):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Отчет"
    sheet.append(columns)
    header_fill = PatternFill("solid", fgColor="263D4C")
    for cell in sheet[1]:
        cell.font = Font(name="Calibri", color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 32
    for row in rows:
        sheet.append([safe_spreadsheet_value(value) for value in row])
    for index, column in enumerate(columns, start=1):
        sample = [len(str(row[index - 1] or "")) for row in rows[:200] if len(row) >= index]
        width = min(64, max(12, len(str(column)) + 2, min(max(sample, default=0) + 2, 45)))
        sheet.column_dimensions[get_column_letter(index)].width = width
        for cell in list(sheet.columns)[index - 1][1:]:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if isinstance(cell.value, float):
                cell.number_format = "#,##0.00"
    sheet.freeze_panes = "A2"
    if columns:
        sheet.auto_filter.ref = sheet.dimensions
    meta = workbook.create_sheet("Источник")
    meta.append(["Отчет", title])
    meta.append(["Источник", "Мониторинг Минобрнауки России; https://tochno.st/datasets/performance"])
    meta.append(["Дата формирования", datetime.now().strftime("%d.%m.%Y %H:%M")])
    meta.append(["Примечание", note])
    meta.column_dimensions["A"].width = 28
    meta.column_dimensions["B"].width = 105
    for row in meta.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    stream = io.BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _pdf_font():
    if "EduQualitySans" in pdfmetrics.getRegisteredFontNames():
        return "EduQualitySans"
    font = Path(__file__).parent / "static" / "fonts" / "DejaVuSans.ttf"
    pdfmetrics.registerFont(TTFont("EduQualitySans", str(font)))
    return "EduQualitySans"


def _paragraph(value, style, max_length=1800):
    if value is None:
        value = "—"
    elif isinstance(value, float):
        value = f"{value:.4f}".rstrip("0").rstrip(".")
    else:
        value = str(value)
    if len(value) > max_length:
        value = value[:max_length] + "… (полное значение в CSV или Excel)"
    return Paragraph(escape(value).replace("\n", "<br/>"), style)


def _column_groups(columns, maximum=8):
    if len(columns) <= maximum:
        return [list(range(len(columns)))]
    # У широких таблиц повторяем первый столбец для идентификации записей.
    return [[0] + list(range(start, min(start + maximum - 1, len(columns))))
            for start in range(1, len(columns), maximum - 1)]


def write_pdf(title, columns, rows, note=""):
    if len(rows) > 2500:
        raise ValueError("Для PDF доступно до 2500 строк. Для полного отчета выберите Excel или CSV")
    font = _pdf_font()
    stream = io.BytesIO()
    document = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=28, rightMargin=28,
                                 topMargin=30, bottomMargin=32, title=title)
    title_style = ParagraphStyle("title", fontName=font, fontSize=15, leading=20, textColor=colors.HexColor("#263540"))
    note_style = ParagraphStyle("note", fontName=font, fontSize=9, leading=13, textColor=colors.HexColor("#405664"))
    body_style = ParagraphStyle("body", fontName=font, fontSize=7.5, leading=10, wordWrap="CJK")
    header_style = ParagraphStyle("header", parent=body_style, textColor=colors.white)
    story = [_paragraph(title, title_style), Spacer(1, 8), _paragraph("Источник: мониторинг Минобрнауки России, обработка «Если быть точным». " + note, note_style), Spacer(1, 12)]
    for indexes in _column_groups(columns):
        if not indexes:
            continue
        weights = []
        for index in indexes:
            lengths = [len(str(row[index] or "")) for row in rows[:50] if len(row) > index]
            weights.append(min(45, max(11, len(columns[index]), min(max(lengths, default=0), 40))))
        widths = [document.width * weight / sum(weights) for weight in weights]
        matrix = [[_paragraph(columns[index], header_style) for index in indexes]]
        matrix += [[_paragraph(normalized_value(row[index]) if len(row) > index else None, body_style) for index in indexes] for row in rows]
        table = LongTable(matrix, colWidths=widths, repeatRows=1, splitByRow=1, splitInRow=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263D4C")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F7")]),
            ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E1E6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.extend([table, Spacer(1, 12)])

    def page_footer(canvas, doc):
        canvas.setFont(font, 8)
        canvas.setFillColor(colors.HexColor("#405664"))
        canvas.drawString(28, 17, "EduQuality Analytics")
        canvas.drawRightString(landscape(A4)[0] - 28, 17, str(doc.page))

    document.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    return stream.getvalue()


def make_export(format_name, title, columns, rows, note=""):
    if format_name == "csv":
        return write_csv(columns, rows)
    if format_name == "xlsx":
        return write_excel(title, columns, rows, note)
    if format_name == "pdf":
        return write_pdf(title, columns, rows, note)
    raise ValueError("Неизвестный формат экспорта")
