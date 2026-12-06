"""Параметры приложения, не зависящие от места развертывания."""

import json
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiment"


def read_settings(experiment=EXPERIMENT):
    with (Path(experiment) / "experiment_settings.json").open(encoding="utf-8") as handle:
        settings = json.load(handle)
    required = {"feature_columns", "indicator_map", "models", "university_id"}
    if not required.issubset(settings):
        raise ValueError("В описании эксперимента отсутствуют обязательные поля")
    if len(set(settings["feature_columns"])) != len(settings["feature_columns"]):
        raise ValueError("В списке признаков имеются повторения")
    return settings


def truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def instance_secret(instance_dir):
    supplied = os.environ.get("EDUQUALITY_SECRET_KEY")
    if supplied:
        return supplied
    path = Path(instance_dir) / "secret.key"
    if not path.exists():
        # Ключ должен оставаться неизменным при повторном запуске системы.
        try:
            with path.open("x", encoding="ascii") as handle:
                handle.write(secrets.token_hex(32))
            path.chmod(0o600)
        except FileExistsError:
            pass
    return path.read_text(encoding="ascii").strip()


def configure(overrides=None):
    instance_dir = Path(os.environ.get("EDUQUALITY_INSTANCE", ROOT / "instance"))
    if overrides and "INSTANCE_DIR" in overrides:
        instance_dir = Path(overrides["INSTANCE_DIR"])
    instance_dir.mkdir(parents=True, exist_ok=True)
    config = {
        "INSTANCE_DIR": instance_dir,
        "DATABASE": instance_dir / "eduquality.sqlite3",
        "DATASETS_DIR": instance_dir / "datasets",
        "TRAINED_DIR": instance_dir / "models",
        "EXPERIMENT_DIR": EXPERIMENT,
        "SECRET_KEY": instance_secret(instance_dir),
        "MAX_CONTENT_LENGTH": 12 * 1024 * 1024,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": truthy(os.getenv("EDUQUALITY_HTTPS", "0")),
        "DEMO_MODE": truthy(os.getenv("EDUQUALITY_DEMO", "1")),
        "ADMIN_PASSWORD": os.getenv("EDUQUALITY_ADMIN_PASSWORD"),
        "SOURCE_CSV_URL": (
            "https://raw.githubusercontent.com/huthstarskiy/"
            "education-quality-analytics/main/experiment/data/model_data.csv.gz"
        ),
    }
    if overrides:
        config.update(overrides)
    for key in ("DATASETS_DIR", "TRAINED_DIR"):
        Path(config[key]).mkdir(parents=True, exist_ok=True)
    return config
