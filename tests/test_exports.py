"""Проверка содержимого отчетов и форматов выгрузки."""

import csv
import io

from openpyxl import load_workbook

from eduquality.exports import safe_spreadsheet_value, write_pdf
from tests.common import ApplicationTest


class ExportTest(ApplicationTest):
    def test_excel_real_values(self):
        client = self.login()
        response = client.get("/export/overview/xlsx?org=1943&year=2025")
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(io.BytesIO(response.data), data_only=True)
        sheet = workbook["Отчет"]
        self.assertEqual(sheet.max_row, 15)
        self.assertAlmostEqual(sheet["C2"].value, 55.92)
        self.assertIn("Источник", workbook.sheetnames)

    def test_csv_forecast_contains_unavailable_status(self):
        response = self.login().get("/export/forecast/csv?year=2025")
        self.assertEqual(response.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(response.data.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(len(rows), 6)
        rostov = next(row for row in rows if row["Организация"] == "Ростов-на-Дону")
        self.assertEqual(rostov["Расчетная оценка риска, %"], "")
        self.assertIn("Отсутствует пригодное значение", rostov["Результат"])

    def test_pdf_forecast(self):
        response = self.login().get("/export/forecast/pdf")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(b"%PDF-"))
        self.assertGreater(len(response.data), 10000)

    def test_formula_like_text_is_not_executed(self):
        self.assertEqual(safe_spreadsheet_value("=1+2"), "'=1+2")
        self.assertEqual(safe_spreadsheet_value("-4.44"), -4.44)

    def test_pdf_limit_is_explicit(self):
        with self.assertRaises(ValueError):
            write_pdf("Отчет", ["Значение"], [[0]] * 2501)
