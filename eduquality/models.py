"""Реестр обученных моделей и выполнение прогнозов с сохраненным порогом."""

import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)

from .files import safe_child, sha256_file

METRIC_LABELS = {
    "accuracy": "Доля верных ответов",
    "balanced_accuracy": "Сбалансированная доля верных ответов",
    "precision": "Точность выявления риска",
    "recall": "Полнота выявления риска",
    "f1": "Гармоническая мера качества",
    "roc_auc": "Площадь под характеристической кривой",
}


def metrics(actual, predicted, scores):
    matrix = confusion_matrix(actual, predicted, labels=[0, 1])
    result = {
        "accuracy": float(accuracy_score(actual, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(actual, predicted)),
        "precision": float(precision_score(actual, predicted, zero_division=0)),
        "recall": float(recall_score(actual, predicted, zero_division=0)),
        "f1": float(f1_score(actual, predicted, zero_division=0)),
        "roc_auc": float(roc_auc_score(actual, scores)) if len(np.unique(actual)) == 2 else None,
        "matrix": matrix.tolist(),
        "count": int(len(actual)),
    }
    return result


def predict(model, features, threshold, decision_method):
    classes = list(model.classes_)
    if classes != [0, 1]:
        raise ValueError("Модель должна различать классы 0 и 1")
    scores = model.predict_proba(features)[:, classes.index(1)]
    if decision_method == "predict":
        labels = model.predict(features).astype(int)
    else:
        labels = (scores >= threshold).astype(int)
    return labels, scores


def select_threshold(actual, scores):
    candidates = []
    for candidate in np.linspace(.05, .95, 91):
        labels = (scores >= candidate).astype(int)
        candidates.append((
            f1_score(actual, labels, zero_division=0),
            balanced_accuracy_score(actual, labels), -abs(candidate - .5), float(candidate),
        ))
    return max(candidates)[-1]


@lru_cache(maxsize=12)
def load_verified(path, expected_hash):
    # Формат joblib предназначен для доверенных файлов. Проверяем контрольную
    # сумму до десериализации и не принимаем произвольные файлы от посетителей.
    if sha256_file(path) != expected_hash:
        raise ValueError("Файл модели изменен после регистрации")
    return joblib.load(path)


class ModelService:
    def __init__(self, database, experiment, trained_directory, features):
        self.db = database
        self.experiment = Path(experiment)
        self.trained_directory = Path(trained_directory)
        self.features = list(features)

    def list(self):
        return self.db.query("SELECT * FROM trained_models ORDER BY primary_model DESC, bundled DESC, id")

    def get(self, model_id):
        row = self.db.one("SELECT * FROM trained_models WHERE id=?", (model_id,))
        if not row:
            raise ValueError("Модель не найдена")
        return row

    def primary(self):
        return self.db.one("SELECT * FROM trained_models WHERE primary_model=1 LIMIT 1")

    def path(self, row):
        directory = self.experiment / "models" if row["bundled"] else self.trained_directory
        return safe_child(directory, row["filename"])

    def load(self, model_id):
        row = self.get(model_id)
        path = self.path(row)
        model = load_verified(str(path), row["sha256"])
        names = getattr(model, "feature_names_in_", None)
        if names is None or list(names) != self.features:
            raise ValueError("Порядок признаков модели не соответствует эксперименту")
        if list(model.classes_) != [0, 1]:
            raise ValueError("Сохраненная модель не поддерживает необходимые классы")
        return row, model

    def predict(self, model_id, frame):
        row, model = self.load(model_id)
        absent = set(self.features) - set(frame.columns)
        if absent:
            raise ValueError("В таблице отсутствуют признаки: " + ", ".join(sorted(absent)))
        features = frame[self.features].astype(float)
        return predict(model, features, row["threshold"], row["decision_method"])

    def check_uploaded(self, content):
        import hashlib
        digest = hashlib.sha256(content).hexdigest()
        row = self.db.one("SELECT * FROM trained_models WHERE sha256=? ORDER BY primary_model DESC LIMIT 1", (digest,))
        if not row:
            raise ValueError("Файл не относится к зарегистрированным моделям. Загрузите файл из реестра или обучите модель в системе")
        self.load(row["id"])
        return row

    def runs(self, model_id=None):
        sql = "SELECT r.*, m.name AS model_name, d.name AS dataset_name FROM training_runs r JOIN trained_models m ON m.id=r.model_id JOIN datasets d ON d.id=r.dataset_id"
        parameters = []
        if model_id:
            sql += " WHERE r.model_id=?"
            parameters.append(model_id)
        rows = self.db.query(sql + " ORDER BY r.created_at DESC", parameters)
        for row in rows:
            row["metrics"] = json.loads(row["metrics_json"])
        return rows
