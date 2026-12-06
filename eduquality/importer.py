"""Первичное заполнение базы на основе файлов завершенного эксперимента."""

import json

from .constants import ANNUAL_FIELDS
from .db import now
from .files import data_file, frame_records, read_data, sha256_file

ORGANIZATION_COLUMNS = ("id", "year", "name", "region", "institution", "parent_id")
ANNUAL_COLUMNS = ("id", "year", *ANNUAL_FIELDS, "is_private", "is_branch")
COMPARISON_COLUMNS = ("id", "year", "peer_median", "peer_count", "score_gap")
RAW_COLUMNS = (
    "id", "year", "indicator_name", "indicator_unit", "area",
    "specialty_code", "specialty_section", "indicator_value",
)


def unique_keys(frame, filename):
    if frame[["id", "year"]].isna().any().any():
        raise ValueError(f"В {filename} отсутствует идентификатор или год")
    if frame.duplicated(["id", "year"]).any():
        raise ValueError(f"В {filename} повторяются сочетания организации и года")


def insert_frame(connection, table, frame, columns):
    # Имена таблиц и полей задаются только константами программы.
    fields = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    connection.executemany(
        f"INSERT INTO {table} ({fields}) VALUES ({placeholders})",
        frame_records(frame, columns),
    )


def initialize_experiment(db, experiment, settings):
    fingerprint = sha256_file(experiment / "experiment_settings.json")
    existing = db.metadata("experiment_fingerprint")
    if existing:
        if existing != fingerprint:
            raise RuntimeError("Версия файлов эксперимента отличается от инициализированной базы")
        return False

    organizations = read_data(experiment, "organizations.csv")
    annual = read_data(experiment, "annual_indicators.csv")
    comparisons = read_data(experiment, "comparison_indicators.csv")
    raw = read_data(
        experiment, "university_indicators.csv",
        dtype={"indicator_value": str, "specialty_code": str}, keep_default_na=False,
    )
    raw = raw.replace("", None)
    model_data = read_data(experiment, "model_data.csv")

    for frame, filename in (
        (organizations, "organizations.csv"),
        (annual, "annual_indicators.csv"),
        (comparisons, "comparison_indicators.csv"),
    ):
        unique_keys(frame, filename)

    # Заполнение выполняется одной транзакцией: частично загруженная база
    # не может попасть в рабочую систему после сбоя при чтении файла.
    with db.write() as connection:
        if connection.execute(
            "SELECT value FROM metadata WHERE key='experiment_fingerprint'"
        ).fetchone():
            return False
        insert_frame(connection, "organizations", organizations, ORGANIZATION_COLUMNS)
        insert_frame(connection, "annual", annual, ANNUAL_COLUMNS)
        insert_frame(connection, "comparisons", comparisons, COMPARISON_COLUMNS)
        insert_frame(connection, "raw_indicators", raw, RAW_COLUMNS)

        dataset_path = data_file(experiment, "model_data.csv")
        connection.execute(
            """INSERT INTO datasets(id, name, filename, origin, sha256, row_count,
                   first_year, last_year, created_at, bundled)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
            ("experiment", "Мониторинг вузов 2015–2025", dataset_path.name,
             settings["source_page"], sha256_file(dataset_path), len(model_data),
             int(model_data["target_year"].min()), int(model_data["target_year"].max()), now()),
        )

        for item in settings["models"]:
            filename = item["filename"]
            model_path = experiment / "models" / filename
            model_id = model_path.stem
            connection.execute(
                """INSERT INTO trained_models(id, name, variant, filename, sha256,
                       threshold, decision_method, params_json, dataset_id, created_at,
                       bundled, primary_model) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                (model_id, item["name"], item["version"], filename,
                 sha256_file(model_path), float(item["threshold"]), item["decision_method"],
                 json.dumps(item["parameters"], ensure_ascii=False), "experiment", now(),
                 int(item["primary"])),
            )

        values = {
            "experiment_fingerprint": fingerprint,
            "source": settings["source_page"],
            "source_sha256": settings["source_sha256"],
            "organizations_count": str(organizations["id"].nunique()),
            "annual_count": str(len(annual)),
            "raw_count": str(len(raw)),
            "imported_at": now(),
        }
        connection.executemany(
            "INSERT INTO metadata(key, value) VALUES (?, ?)", values.items()
        )
    return True
