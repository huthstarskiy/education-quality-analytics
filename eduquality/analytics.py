"""Расчет сводных характеристик, динамики и сравнительных показателей."""

import statistics

import numpy as np

from .constants import ANNUAL_FIELDS, INDICATORS
from .repository import short_name


def delta(current, previous):
    if current is None or previous is None:
        return None
    return current - previous


def percentage_change(current, previous):
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous) * 100


def indicator_rows(current, previous=None):
    previous = previous or {}
    result = []
    for key in ANNUAL_FIELDS:
        indicator = INDICATORS[key]
        value = current.get(key) if current else None
        old = previous.get(key)
        result.append({
            "key": key, "label": indicator.label, "unit": indicator.unit,
            "category": indicator.category, "value": value, "previous": old,
            "delta": delta(value, old), "change": percentage_change(value, old),
        })
    return result


def summarize_peer_values(rows, value):
    values = [row["value"] for row in rows if row["value"] is not None]
    if not values:
        return {key: None for key in ("median", "q1", "q3", "minimum", "maximum", "rank", "percentile", "gap")} | {"count": 0}
    values = np.asarray(values, dtype=float)
    median = float(np.median(values))
    result = {
        "count": len(values), "median": median,
        "q1": float(np.quantile(values, .25)), "q3": float(np.quantile(values, .75)),
        "minimum": float(values.min()), "maximum": float(values.max()),
        "rank": None, "percentile": None, "gap": None,
    }
    if value is not None:
        # При равенстве показателей организации получают одну позицию.
        result["rank"] = int(np.sum(values > value)) + 1
        result["percentile"] = float(np.mean(values <= value) * 100)
        result["gap"] = float(value - median)
    return result


class Analytics:
    def __init__(self, repository):
        self.repo = repository

    def overview(self, org_id, year):
        current = self.repo.annual(org_id, year)
        if not current:
            raise ValueError("Организация не представлена в выбранном году")
        previous = self.repo.annual(org_id, year - 1)
        history = [row for row in self.repo.history(org_id) if row["year"] <= year]
        metrics = indicator_rows(current, previous)
        by_key = {metric["key"]: metric for metric in metrics}
        branches = self.repo.university_rows(year)
        available = sum(row["admission_score"] is not None for row in branches)
        return {
            "current": current, "previous": previous, "history": history,
            "metrics": metrics, "by_key": by_key, "branches": branches,
            "available_branches": available, "year": year,
            "organization_name": short_name(current, self.repo.university_id),
        }

    def comparison(self, org_id, year, metric, search="", limit=50):
        if metric not in ANNUAL_FIELDS:
            raise ValueError("Выберите показатель из списка")
        current = self.repo.annual(org_id, year)
        if not current:
            raise ValueError("Организация не представлена в выбранном году")
        if current.get("is_private") is None or current.get("is_branch") is None:
            return {"current": current, "rows": [], "full_rows": [], "summary": summarize_peer_values([], None), "metric": metric}
        peers = self.repo.peer_rows(year, current["is_private"], current["is_branch"], metric)
        summary = summarize_peer_values(peers, current.get(metric))
        ranked = []
        last_value = None
        rank = 0
        for index, row in enumerate(peers, start=1):
            if row["value"] != last_value:
                rank = index
                last_value = row["value"]
            ranked.append(dict(row, rank=rank, selected=row["id"] == org_id))
        phrase = search.strip().casefold()
        visible = [row for row in ranked if not phrase or phrase in row["name"].casefold() or phrase in row["region"].casefold()]
        return {"current": current, "rows": visible[:limit], "full_rows": visible, "summary": summary, "metric": metric}

    def branch_snapshot(self, year):
        rows = self.repo.university_rows(year)
        for row in rows:
            row["available"] = sum(row.get(key) is not None for key in ANNUAL_FIELDS)
            row["status"] = "Данные доступны" if row["available"] else "Нет числовых сведений"
        return rows

    def historical_completeness(self, org_id):
        history = self.repo.history(org_id)
        return [
            {"year": record["year"], "present": sum(record.get(key) is not None for key in ANNUAL_FIELDS), "total": len(ANNUAL_FIELDS)}
            for record in history
        ]
