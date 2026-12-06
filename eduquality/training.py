"""Самостоятельное обучение моделей на зарегистрированных числовых данных."""

import json
import threading
import time
import uuid

import joblib
import numpy as np
from sklearn.base import clone

from .db import now
from .files import sha256_file
from .models import metrics, predict, select_threshold

TRAINING_LOCK = threading.Lock()


def split_by_year(frame, train_until, validation_year, test_until):
    if validation_year != train_until + 1 or test_until <= validation_year:
        raise ValueError("Валидационный год должен следовать за обучением, тестовые годы — за валидацией")
    train = frame[frame["target_year"] <= train_until].copy()
    validation = frame[frame["target_year"] == validation_year].copy()
    test = frame[(frame["target_year"] > validation_year) & (frame["target_year"] <= test_until)].copy()
    for name, subset, minimum in (("обучающая", train, 1000), ("валидационная", validation, 30), ("тестовая", test, 30)):
        if len(subset) < minimum:
            raise ValueError(f"Недостаточно наблюдений: {name} выборка ({len(subset)}, требуется {minimum})")
        if subset["risk"].nunique() != 2:
            raise ValueError(f"В выборке ({name}) должен присутствовать каждый класс")
    return train, validation, test


class TrainingService:
    def __init__(self, db, dataset_service, model_service):
        self.db = db
        self.datasets = dataset_service
        self.models = model_service

    def fit(self, dataset_id, prototype_id, train_until, validation_year, test_until, owner_id):
        if not TRAINING_LOCK.acquire(blocking=False):
            raise ValueError("Другая модель уже обучается. Повторите операцию после ее завершения")
        try:
            return self._fit_locked(dataset_id, prototype_id, train_until, validation_year, test_until, owner_id)
        finally:
            TRAINING_LOCK.release()

    def _fit_locked(self, dataset_id, prototype_id, train_until, validation_year, test_until, owner_id):
        frame = self.datasets.load(dataset_id)
        prototype_row, prototype = self.models.load(prototype_id)
        splits = split_by_year(frame, train_until, validation_year, test_until)
        train, validation, test = splits
        feature_columns = self.models.features
        estimator = clone(prototype)
        params = estimator.get_params(deep=True)
        if "randomforestclassifier__n_jobs" in params:
            estimator.set_params(randomforestclassifier__n_jobs=1)

        start = time.perf_counter()
        estimator.fit(train[feature_columns].astype(float), train["risk"].astype(int))
        duration = time.perf_counter() - start

        # Порог подбирается на валидации. Полученные тестовые оценки не
        # влияют на параметры уже обученного классификатора.
        scores = estimator.predict_proba(validation[feature_columns].astype(float))[:, 1]
        threshold = select_threshold(validation["risk"].astype(int), scores)

        evaluations = {}
        for name, subset in (("train", train), ("validation", validation), ("test", test)):
            features = subset[feature_columns].astype(float)
            labels, predicted_scores = predict(estimator, features, threshold, "threshold")
            evaluations[name] = metrics(subset["risk"].astype(int), labels, predicted_scores)

        model_id = "run_" + uuid.uuid4().hex
        run_id = uuid.uuid4().hex
        filename = f"{model_id}.joblib"
        destination = self.models.trained_directory / filename
        temporary = destination.with_suffix(".tmp")
        joblib.dump(estimator, temporary, compress=3)
        temporary.replace(destination)
        try:
            recovered = joblib.load(destination)
            verification = validation[feature_columns].head(20).astype(float)
            if not np.allclose(recovered.predict_proba(verification), estimator.predict_proba(verification), atol=1e-12, rtol=0):
                raise ValueError("Повторная загрузка модели дала отличающиеся результаты")
            with self.db.write() as connection:
                connection.execute(
                    """INSERT INTO trained_models(id, name, variant, filename, sha256, threshold,
                           decision_method, params_json, dataset_id, created_at, owner_id)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (model_id, prototype_row["name"], f"Обучение до {train_until} г.", filename,
                     sha256_file(destination), threshold, "threshold",
                     json.dumps(estimator.steps[-1][1].get_params(deep=False), default=str, ensure_ascii=False),
                     dataset_id, now(), owner_id),
                )
                connection.execute(
                    """INSERT INTO training_runs(id, model_id, dataset_id, train_until, validation_year,
                           test_until, train_count, validation_count, test_count, metrics_json, duration,
                           created_at, owner_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (run_id, model_id, dataset_id, train_until, validation_year, test_until,
                     len(train), len(validation), len(test), json.dumps(evaluations, ensure_ascii=False),
                     duration, now(), owner_id),
                )
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        self.db.audit(owner_id, "Обучение модели", f"{prototype_row['name']}, {len(train)} наблюдений")
        return model_id
