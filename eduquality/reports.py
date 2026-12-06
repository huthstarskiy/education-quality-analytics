"""Каталог отчетов, созданных на основании проведенного эксперимента."""

import csv
from pathlib import Path

from .constants import REPORT_TITLES
from .repository import Page


class ReportCatalog:
    def __init__(self, directory):
        self.directory = Path(directory)

    def path(self, report_id):
        if report_id not in REPORT_TITLES:
            raise ValueError("Отчет не найден")
        return self.directory / f"{report_id}.csv"

    def read(self, report_id):
        path = self.path(report_id)
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            columns = next(reader, [])
            if not columns:
                return [], []
            columns = [column or "Показатель" for column in columns]
            rows = [row for row in reader if row]
        return columns, rows

    def listing(self):
        result = []
        for key, title in REPORT_TITLES.items():
            columns, rows = self.read(key)
            result.append({"id": key, "title": title, "rows": len(rows), "columns": len(columns)})
        return result

    def page(self, report_id, search="", page=1, size=30):
        columns, rows = self.read(report_id)
        phrase = search.strip().casefold()
        if phrase:
            rows = [row for row in rows if any(phrase in str(value).casefold() for value in row)]
        total = len(rows)
        size = min(max(int(size), 1), 10000)
        page = min(max(int(page), 1), max(1, (total + size - 1) // size))
        start = (page - 1) * size
        return columns, Page(rows[start:start + size], total, page, size)

    def records(self, report_id):
        columns, rows = self.read(report_id)
        return [dict(zip(columns, row)) for row in rows]
