"""Проверка загруженных моделей на фактических наблюдениях за выбранные годы."""

import json
import uuid

from .db import now
from .models import metrics


def yearly_summary(rows):
    result = []
    years = sorted(set(row["target_year"] for row in rows))
    for year in years:
        group = [row for row in rows if row["target_year"] == year]
        missed = sum(row["actual"] == 1 and row["predicted"] == 0 for row in group)
        alarms = sum(row["actual"] == 0 and row["predicted"] == 1 for row in group)
        risks = sum(row["actual"] for row in group)
        result.append({
            "year": year, "count": len(group), "actual_risks": risks,
            "missed": missed, "false_alarms": alarms,
            "accuracy": 1 - (missed + alarms) / len(group),
            "recall": (risks - missed) / risks if risks else None,
        })
    return result


class EvaluationService:
    def __init__(self, database, datasets, models, settings):
        self.db = database
        self.datasets = datasets
        self.models = models
        self.settings = settings

    def calculate(self, model_id, dataset_id, first_year, last_year):
        if first_year > last_year:
            raise ValueError("Начальный год проверки не должен превышать конечный")
        model = self.models.get(model_id)
        dataset = self.datasets.get(dataset_id)
        frame = self.datasets.load(dataset_id)
        frame = frame[frame["target_year"].between(first_year, last_year)].copy()
        if len(frame) < 30:
            raise ValueError("В выбранном периоде требуется не менее 30 фактических наблюдений")
        if frame["risk"].nunique() != 2:
            raise ValueError("Для оценки качества должны быть представлены оба класса")
        predictions, probabilities = self.models.predict(model_id, frame)
        quality = metrics(frame["risk"], predictions, probabilities)
        result = []
        for record, classification, probability in zip(frame.to_dict("records"), predictions, probabilities):
            result.append({
                "org_id": int(record["id"]), "target_year": int(record["target_year"]),
                "peer_median": float(record["peer_median"]), "future_score": float(record["future_score"]),
                "actual": int(record["risk"]), "predicted": int(classification),
                "risk_score": float(probability),
            })
        training_year = self.settings["training_period"][1]
        if not model["bundled"]:
            runs = self.models.runs(model_id)
            if runs:
                training_year = runs[0]["train_until"]
        note = "Период включает годы обучения модели: оценки не являются независимой проверкой."
        if first_year > training_year:
            note = "Выбранные годы следуют за последним годом обучения модели."
        if dataset_id != model["dataset_id"]:
            note += " Для другого набора данных необходимо учитывать возможное пересечение наблюдений."
        return {"model": model, "dataset": dataset, "metrics": quality, "rows": result,
                "years": yearly_summary(result), "note": note, "first_year": first_year, "last_year": last_year}

    def save(self, model_id, dataset_id, first_year, last_year, owner_id):
        result = self.calculate(model_id, dataset_id, first_year, last_year)
        identifier = uuid.uuid4().hex
        with self.db.write() as connection:
            connection.execute(
                "INSERT INTO evaluation_runs(id,model_id,dataset_id,first_year,last_year,metrics_json,created_at,owner_id) VALUES (?,?,?,?,?,?,?,?)",
                (identifier, model_id, dataset_id, first_year, last_year,
                 json.dumps({"metrics": result["metrics"], "note": result["note"]}, ensure_ascii=False), now(), owner_id),
            )
            connection.executemany(
                "INSERT INTO evaluation_outcomes(run_id,org_id,target_year,peer_median,future_score,actual,predicted,risk_score) VALUES (?,?,?,?,?,?,?,?)",
                [(identifier, row["org_id"], row["target_year"], row["peer_median"], row["future_score"], row["actual"], row["predicted"], row["risk_score"]) for row in result["rows"]],
            )
        self.db.audit(owner_id, "Проверка модели", f"{model_id}, {first_year}–{last_year}")
        return identifier

    def get(self, identifier, owner_id=None):
        run = self.db.one("SELECT * FROM evaluation_runs WHERE id=?", (identifier,))
        if not run or (owner_id is not None and run["owner_id"] != owner_id):
            raise ValueError("Сохраненная проверка не найдена")
        rows = self.db.query("SELECT org_id,target_year,peer_median,future_score,actual,predicted,risk_score FROM evaluation_outcomes WHERE run_id=? ORDER BY target_year,org_id", (identifier,))
        data = json.loads(run["metrics_json"])
        return {"model": self.models.get(run["model_id"]), "dataset": self.datasets.get(run["dataset_id"]),
                "metrics": data["metrics"], "rows": rows, "years": yearly_summary(rows), "note": data["note"],
                "first_year": run["first_year"], "last_year": run["last_year"], "run_id": identifier}

    def history(self, owner_id=None):
        sql = "SELECT r.*, m.name AS model_name, d.name AS dataset_name FROM evaluation_runs r JOIN trained_models m ON m.id=r.model_id JOIN datasets d ON d.id=r.dataset_id"
        arguments = []
        if owner_id is not None:
            sql += " WHERE r.owner_id=?"
            arguments.append(owner_id)
        rows = self.db.query(sql + " ORDER BY r.created_at DESC LIMIT 100", arguments)
        for row in rows:
            row["metrics"] = json.loads(row["metrics_json"])["metrics"]
        return rows
