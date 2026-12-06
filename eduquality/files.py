"""Чтение файлов эксперимента и контроль целостности артефактов."""

import hashlib
from pathlib import Path

import pandas as pd


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def data_file(experiment, filename):
    path = Path(experiment) / "data" / filename
    if path.exists():
        return path
    compressed = path.with_suffix(path.suffix + ".gz")
    if compressed.exists():
        return compressed
    raise FileNotFoundError(f"Не найден исходный файл {filename}")


def read_data(experiment, filename, **kwargs):
    return pd.read_csv(data_file(experiment, filename), encoding="utf-8-sig", **kwargs)


def safe_child(directory, filename):
    root = Path(directory).resolve()
    path = (root / filename).resolve()
    if root not in path.parents:
        raise ValueError("Недопустимый путь к файлу")
    return path


def frame_records(frame, columns):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"В таблице отсутствуют поля: {', '.join(sorted(missing))}")
    selected = frame[list(columns)].astype(object)
    selected = selected.where(pd.notna(selected), None)
    return selected.itertuples(index=False, name=None)
