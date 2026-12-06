"""Прогнозирование риска на фактических показателях и история расчетов."""

import uuid

import pandas as pd

from .db import now


def missing_reason(row):
    if row.get("admission_score") is None:
        return "Отсутствует пригодное значение среднего балла"
    if row.get("student_count") is None or row["student_count"] <= 0:
        return "Отсутствуют сведения о численности студентов"
    if row.get("is_private") is None or row.get("is_branch") is None:
        return "Не определен тип образовательной организации"
    if row.get("peer_median") is None or (row.get("peer_count") or 0) < 20:
        return "Недостаточно сопоставимых организаций"
    return None


class ForecastService:
    def __init__(self, repository, model_service):
        self.repo = repository
        self.models = model_service
        self.db = repository.db

    def calculate(self, year, model_id, scope="university", query=""):
        if scope not in ("university", "all"):
            raise ValueError("Неизвестная область прогнозирования")
        rows = self.repo.select_organizations(year, scope, query, limit=2000)
        model = self.models.get(model_id)
        results = []
        applicable = []
        positions = []
        for row in rows:
            reason = missing_reason(row)
            results.append({
                "id": row["id"], "name": row["short_name"], "region": row["region"],
                "admission_score": row["admission_score"], "peer_median": row["peer_median"],
                "risk_score": None, "predicted_risk": None, "reason": reason,
            })
            if reason is None:
                positions.append(len(results) - 1)
                applicable.append(row)
        if applicable:
            frame = pd.DataFrame(applicable)
            predictions, probabilities = self.models.predict(model_id, frame)
            for position, classification, probability in zip(positions, predictions, probabilities):
                results[position]["predicted_risk"] = int(classification)
                results[position]["risk_score"] = float(probability)
        # Отсутствие сведений не считается отсутствием риска.
        summary = {
            "total": len(results), "available": len(applicable),
            "risk": sum(row["predicted_risk"] == 1 for row in results),
            "unavailable": len(results) - len(applicable),
            "threshold": model["threshold"], "year": year, "target_year": year + 1,
        }
        return results, summary

    def save(self, year, model_id, scope, query, owner_id):
        rows, summary = self.calculate(year, model_id, scope, query)
        if not rows:
            raise ValueError("Нет организаций для сохранения прогноза")
        identifier = uuid.uuid4().hex
        with self.db.write() as connection:
            connection.execute(
                "INSERT INTO forecast_runs(id, model_id, source_year, target_year, scope, owner_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (identifier, model_id, year, summary["target_year"], f"{scope}: {query}"[:300], owner_id, now()),
            )
            connection.executemany(
                """INSERT INTO forecast_results(run_id, org_id, name, admission_score,
                       peer_median, risk_score, predicted_risk, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [(identifier, row["id"], row["name"], row["admission_score"], row["peer_median"],
                  row["risk_score"], row["predicted_risk"], row["reason"]) for row in rows],
            )
        self.db.audit(owner_id, "Сохранение прогноза", f"{year + 1}, {len(rows)} организаций")
        return identifier

    def history(self, owner_id=None):
        sql = """SELECT f.*, m.name AS model_name, COUNT(r.org_id) AS count,
                        SUM(CASE WHEN r.predicted_risk=1 THEN 1 ELSE 0 END) AS risk_count
                 FROM forecast_runs f JOIN trained_models m ON m.id=f.model_id
                 JOIN forecast_results r ON r.run_id=f.id"""
        parameters = []
        if owner_id is not None:
            sql += " WHERE f.owner_id=?"
            parameters.append(owner_id)
        return self.db.query(sql + " GROUP BY f.id ORDER BY f.created_at DESC LIMIT 100", parameters)

    def get_saved(self, run_id, owner_id=None):
        run = self.db.one("SELECT * FROM forecast_runs WHERE id=?", (run_id,))
        if not run or (owner_id is not None and run["owner_id"] != owner_id):
            raise ValueError("Сохраненный прогноз не найден")
        rows = self.db.query("SELECT org_id AS id, name, admission_score, peer_median, risk_score, predicted_risk, reason FROM forecast_results WHERE run_id=? ORDER BY org_id", (run_id,))
        return run, rows
