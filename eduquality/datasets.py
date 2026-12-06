"""Проверка, регистрация и загрузка наборов данных для обучения."""

import gzip
import io
import uuid
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd
import requests

from .constants import ANNUAL_FIELDS, INDICATORS
from .db import now
from .files import data_file, safe_child, sha256_file

MAX_UPLOAD = 10 * 1024 * 1024
MAX_UNPACKED = 40 * 1024 * 1024
MAX_ROWS = 30000


def read_csv_bytes(content):
    if not content or len(content) > MAX_UPLOAD:
        raise ValueError("Файл пуст или превышает допустимый размер 10 Мбайт")
    if content.startswith(b"\x1f\x8b"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(content)) as archive:
                content = archive.read(MAX_UNPACKED + 1)
        except (OSError, EOFError) as exc:
            raise ValueError("Не удалось прочитать сжатую таблицу") from exc
    if len(content) > MAX_UNPACKED:
        raise ValueError("Распакованная таблица превышает 40 Мбайт")
    try:
        # Поддерживаются файлы с запятой и точкой с запятой в роли разделителя.
        return pd.read_csv(io.BytesIO(content), encoding="utf-8-sig", sep=None,
                           engine="python", nrows=MAX_ROWS + 1)
    except (UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ValueError("Требуется корректная таблица CSV в кодировке UTF-8") from exc


def validate_dataset(frame, features):
    if not 1000 <= len(frame) <= MAX_ROWS:
        raise ValueError(f"Для обучения требуется от 1000 до {MAX_ROWS} наблюдений")
    columns = ["id", "year", "target_year", *features, "future_score", "risk"]
    absent = set(columns) - set(frame.columns)
    if absent:
        raise ValueError("Отсутствуют обязательные столбцы: " + ", ".join(sorted(absent)))
    if len(frame.columns) != len(set(frame.columns)):
        raise ValueError("Названия столбцов должны быть уникальными")
    frame = frame[columns].copy()
    # Не подменяем ошибочные текстовые значения пропусками.
    for column in columns:
        original = frame[column]
        converted = pd.to_numeric(original, errors="coerce")
        if (original.notna() & converted.isna()).any():
            raise ValueError(f"Столбец {column} содержит нечисловые значения")
        if np.isinf(converted.to_numpy(dtype=float, na_value=np.nan)).any():
            raise ValueError(f"В столбце {column} имеются бесконечные значения")
        frame[column] = converted
    required = ["id", "year", "target_year", "admission_score", "peer_median", "score_gap",
                "student_count", "is_private", "is_branch", "future_score", "risk"]
    if frame[required].isna().any().any():
        raise ValueError("В ключевых признаках или целевой переменной имеются пропуски")
    for column in ("id", "year", "target_year"):
        if not (frame[column] % 1 == 0).all():
            raise ValueError(f"Столбец {column} должен содержать целые числа")
        frame[column] = frame[column].astype(int)
    if not frame["year"].between(1900, 2100).all() or not (frame["target_year"] == frame["year"] + 1).all():
        raise ValueError("Целевой год должен непосредственно следовать за годом признаков")
    if (frame["id"] <= 0).any() or frame.duplicated(["id", "year"]).any():
        raise ValueError("Идентификаторы должны быть положительными, наблюдения — уникальными")
    for column in ("admission_score", "peer_median", "future_score"):
        if not ((frame[column] > 0) & (frame[column] <= 100)).all():
            raise ValueError(f"Недопустимое значение среднего балла: {column}")
    for column in ("risk", "is_private", "is_branch"):
        if not frame[column].isin([0, 1]).all():
            raise ValueError(f"Столбец {column} должен содержать только значения 0 и 1")
        frame[column] = frame[column].astype(int)
    for column in ANNUAL_FIELDS:
        values = frame[column].dropna()
        if (values < 0).any():
            raise ValueError(f"Отрицательные значения недопустимы: {column}")
        if INDICATORS[column].unit == "%" and (values > 100).any():
            raise ValueError(f"Доля превышает 100%: {column}")
    if (frame["student_count"] <= 0).any():
        raise ValueError("Численность студентов должна быть положительной")
    if not np.allclose(frame["score_gap"], frame["admission_score"] - frame["peer_median"], atol=1e-6):
        raise ValueError("Отклонение от медианы не соответствует значениям баллов")
    if not (frame["risk"] == (frame["future_score"] < frame["peer_median"]).astype(int)).all():
        raise ValueError("Целевая переменная не соответствует фактическому баллу следующего года")
    if frame["risk"].nunique() != 2:
        raise ValueError("Набор должен содержать наблюдения двух классов")
    return frame.sort_values(["target_year", "id"]).reset_index(drop=True)


def fetch_csv(url):
    parsed = urlparse(url)
    # Разрешаем только прямые ссылки на открытые файлы GitHub, без перенаправлений.
    if parsed.scheme != "https" or parsed.hostname != "raw.githubusercontent.com" or parsed.port is not None or parsed.username or parsed.password:
        raise ValueError("Разрешены прямые ссылки https://raw.githubusercontent.com на открытые таблицы")
    if not parsed.path.lower().endswith((".csv", ".csv.gz")) or parsed.query or parsed.fragment:
        raise ValueError("Ссылка должна вести непосредственно на файл CSV или CSV.GZ")
    try:
        with requests.get(url, timeout=(5, 25), stream=True, allow_redirects=False) as response:
            if response.status_code != 200:
                raise ValueError(f"Сервер источника вернул код {response.status_code}")
            content = bytearray()
            for block in response.iter_content(chunk_size=65536):
                content.extend(block)
                if len(content) > MAX_UPLOAD:
                    raise ValueError("Размер загружаемой таблицы превышает 10 Мбайт")
            return bytes(content)
    except requests.RequestException as exc:
        raise ValueError("Не удалось загрузить таблицу. Проверьте ссылку и доступ к сети") from exc


class DatasetService:
    def __init__(self, database, experiment, directory, features):
        self.db = database
        self.experiment = Path(experiment)
        self.directory = Path(directory)
        self.features = list(features)

    def list(self):
        return self.db.query("SELECT * FROM datasets ORDER BY bundled DESC, created_at DESC")

    def get(self, dataset_id):
        row = self.db.one("SELECT * FROM datasets WHERE id=?", (dataset_id,))
        if not row:
            raise ValueError("Набор данных не найден")
        return row

    def path(self, row):
        if row["bundled"]:
            return data_file(self.experiment, "model_data.csv")
        return safe_child(self.directory, row["filename"])

    def load(self, dataset_id):
        row = self.get(dataset_id)
        path = self.path(row)
        if sha256_file(path) != row["sha256"]:
            raise ValueError("Контрольная сумма набора данных не совпадает")
        frame = pd.read_csv(path, encoding="utf-8-sig")
        return validate_dataset(frame, self.features)

    def register(self, content, name, origin, owner_id):
        name = name.strip()
        if not 2 <= len(name) <= 120:
            raise ValueError("Введите название набора данных (от 2 до 120 символов)")
        frame = validate_dataset(read_csv_bytes(content), self.features)
        identifier = uuid.uuid4().hex
        filename = f"{identifier}.csv.gz"
        path = self.directory / filename
        frame.to_csv(path, index=False, encoding="utf-8-sig", compression="gzip")
        try:
            self.db.execute(
                """INSERT INTO datasets(id, name, filename, origin, sha256, row_count,
                       first_year, last_year, created_at, owner_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (identifier, name, filename, origin[:500], sha256_file(path), len(frame),
                 int(frame["target_year"].min()), int(frame["target_year"].max()), now(), owner_id),
            )
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.db.audit(owner_id, "Регистрация набора данных", name)
        return identifier

    def preview(self, dataset_id, limit=15):
        frame = self.load(dataset_id)
        return frame.head(limit), frame.isna().sum().to_dict(), frame["risk"].value_counts().to_dict()
