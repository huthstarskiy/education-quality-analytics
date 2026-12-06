"""Запросы к данным мониторинга; фильтрация выполняется параметрами SQLite."""

from dataclasses import dataclass
from math import ceil

from .constants import ANNUAL_FIELDS, BRANCH_NAMES, INDICATORS


@dataclass
class Page:
    rows: list
    total: int
    number: int
    size: int

    @property
    def pages(self):
        return max(1, ceil(self.total / self.size))

    @property
    def first(self):
        return (self.number - 1) * self.size + 1 if self.total else 0

    @property
    def last(self):
        return min(self.number * self.size, self.total)


def short_name(record, university_id=1943):
    identifier = record["id"]
    if identifier == university_id:
        return "Москва · головная организация"
    if identifier in BRANCH_NAMES:
        return BRANCH_NAMES[identifier]
    return record.get("name") or f"Организация {identifier}"


class MonitoringRepository:
    def __init__(self, database, university_id=1943):
        self.db = database
        self.university_id = int(university_id)

    def years(self):
        rows = self.db.query("SELECT DISTINCT year FROM organizations ORDER BY year DESC")
        return [row["year"] for row in rows]

    def latest_year(self):
        return self.db.scalar("SELECT MAX(year) FROM organizations")

    def university_ids(self):
        return [row["id"] for row in self.db.query(
            "SELECT DISTINCT id FROM organizations WHERE id=? OR parent_id=? ORDER BY id",
            (self.university_id, self.university_id),
        )]

    def organization(self, org_id, year=None):
        if year is None:
            return self.db.one(
                "SELECT * FROM organizations WHERE id=? ORDER BY year DESC LIMIT 1",
                (org_id,),
            )
        return self.db.one("SELECT * FROM organizations WHERE id=? AND year=?", (org_id, year))

    @staticmethod
    def _row_selection():
        return "o.id, o.year, o.name, o.region, o.institution, o.parent_id, " + \
            ", ".join(f"a.{field}" for field in ANNUAL_FIELDS) + \
            ", a.is_private, a.is_branch, c.peer_median, c.peer_count, c.score_gap"

    @staticmethod
    def _joined_tables():
        return """FROM organizations o
                  LEFT JOIN annual a ON a.id=o.id AND a.year=o.year
                  LEFT JOIN comparisons c ON c.id=o.id AND c.year=o.year"""

    def annual(self, org_id, year):
        return self.db.one(
            f"SELECT {self._row_selection()} {self._joined_tables()} WHERE o.id=? AND o.year=?",
            (org_id, year),
        )

    def history(self, org_id):
        return self.db.query(
            f"SELECT {self._row_selection()} {self._joined_tables()} WHERE o.id=? ORDER BY o.year",
            (org_id,),
        )

    def university_rows(self, year):
        rows = self.db.query(
            f"SELECT {self._row_selection()} {self._joined_tables()} "
            "WHERE o.year=? AND (o.id=? OR o.parent_id=?) ORDER BY o.id",
            (year, self.university_id, self.university_id),
        )
        for row in rows:
            row["short_name"] = short_name(row, self.university_id)
        return rows

    def branches(self):
        rows = self.db.query(
            """SELECT o.id, o.name, o.region, MIN(o.year) AS first_year,
                      MAX(o.year) AS last_year, COUNT(DISTINCT o.year) AS years_count,
                      COUNT(a.id) AS numeric_years
               FROM organizations o LEFT JOIN annual a ON a.id=o.id AND a.year=o.year
               WHERE o.id=? OR o.parent_id=? GROUP BY o.id ORDER BY o.id""",
            (self.university_id, self.university_id),
        )
        for row in rows:
            row["short_name"] = short_name(row, self.university_id)
        return rows

    def select_organizations(self, year, scope="university", query="", limit=100):
        clauses = ["o.year=?"]
        values = [year]
        if scope == "university":
            clauses.append("(o.id=? OR o.parent_id=?)")
            values.extend((self.university_id, self.university_id))
        if query.strip():
            clauses.append("(instr(fold(o.name), ?) > 0 OR instr(fold(o.region), ?) > 0 OR CAST(o.id AS TEXT)=?)")
            phrase = query.strip().casefold()
            values.extend((phrase, phrase, phrase))
        values.append(min(max(int(limit), 1), 2000))
        rows = self.db.query(
            f"SELECT {self._row_selection()} {self._joined_tables()} "
            f"WHERE {' AND '.join(clauses)} ORDER BY o.id LIMIT ?",
            values,
        )
        for row in rows:
            row["short_name"] = short_name(row, self.university_id)
        return rows

    def peer_rows(self, year, is_private, is_branch, metric):
        if metric not in ANNUAL_FIELDS:
            raise ValueError("Неизвестный показатель для сравнения")
        return self.db.query(
            f"""SELECT o.id, o.name, o.region, a.{metric} AS value
                FROM annual a JOIN organizations o ON o.id=a.id AND o.year=a.year
                WHERE a.year=? AND a.is_private=? AND a.is_branch=?
                  AND a.admission_score IS NOT NULL AND a.student_count>0
                  AND a.{metric} IS NOT NULL ORDER BY a.{metric} DESC, o.id""",
            (year, is_private, is_branch),
        )

    def raw_page(self, org_id=None, year=None, search="", general=False, page=1, size=30):
        filters = ["1=1"]
        values = []
        if org_id:
            filters.append("r.id=?")
            values.append(org_id)
        if year:
            filters.append("r.year=?")
            values.append(year)
        if general:
            filters.append("r.area IS NULL AND r.specialty_code IS NULL AND r.specialty_section IS NULL")
        if search.strip():
            filters.append("(instr(fold(r.indicator_name), ?) > 0 OR instr(fold(r.indicator_value), ?) > 0)")
            values.extend([search.strip().casefold()] * 2)
        condition = " AND ".join(filters)
        total = self.db.scalar(f"SELECT COUNT(*) FROM raw_indicators r WHERE {condition}", values)
        size = min(max(int(size), 1), 10000)
        page = min(max(int(page), 1), max(1, ceil(total / size)))
        rows = self.db.query(
            """SELECT r.*, o.name, o.region FROM raw_indicators r
                 LEFT JOIN organizations o ON o.id=r.id AND o.year=r.year """
            f"WHERE {condition} ORDER BY r.year DESC, r.id, r.indicator_name, r.record_id LIMIT ? OFFSET ?",
            (*values, size, (page - 1) * size),
        )
        for row in rows:
            row["short_name"] = short_name(row, self.university_id)
        return Page(rows, total, page, size)

    def catalog(self):
        return self.db.query(
            """SELECT indicator_name, COALESCE(indicator_unit, '—') AS unit,
                      COUNT(*) AS count, MIN(year) AS first_year, MAX(year) AS last_year
               FROM raw_indicators GROUP BY indicator_name, indicator_unit ORDER BY indicator_name"""
        )

    def summary_counts(self):
        queries = {
            "organizations": "SELECT COUNT(DISTINCT id) FROM organizations",
            "annual": "SELECT COUNT(*) FROM annual",
            "raw": "SELECT COUNT(*) FROM raw_indicators",
            "models": "SELECT COUNT(*) FROM trained_models",
            "datasets": "SELECT COUNT(*) FROM datasets",
        }
        return {key: self.db.scalar(sql) for key, sql in queries.items()}
