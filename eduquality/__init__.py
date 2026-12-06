"""Сборка веб-приложения мониторинга образовательной деятельности."""

from functools import lru_cache
import math
import re
from pathlib import Path

from flask import Flask, Response, render_template, request, url_for
from plotly.offline import get_plotlyjs
from werkzeug.exceptions import HTTPException

from .analytics import Analytics
from .auth import allowed, auth, csrf_token, initialize_accounts, load_user_and_protect
from .constants import ANNUAL_FIELDS, INDICATORS, ROLES, format_value
from .datasets import DatasetService
from .db import Database
from .evaluation import EvaluationService
from .forecast import ForecastService
from .importer import initialize_experiment
from .ml_routes import ml
from .models import ModelService
from .monitoring_routes import monitoring
from .report_routes import reports as reports_blueprint
from .reports import ReportCatalog
from .repository import MonitoringRepository
from .settings import configure, read_settings
from .support_routes import support
from .training import TrainingService


@lru_cache(maxsize=1)
def plotly_script():
    # Библиотека предоставляется локально, поэтому браузеру не нужен CDN.
    return get_plotlyjs()


def page_url(number):
    values = request.args.to_dict()
    values["page"] = number
    return url_for(request.endpoint, **(request.view_args or {}), **values)


def report_value(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".") if math.isfinite(value) else "—"
    if isinstance(value, str) and re.fullmatch(r"-?\d+\.\d+", value):
        return f"{float(value):.4f}".rstrip("0").rstrip(".")
    return value


def create_app(overrides=None):
    config = configure(overrides)
    application = Flask(__name__, instance_path=str(Path(config["INSTANCE_DIR"]).resolve()))
    application.config.update(config)
    experiment = Path(application.config["EXPERIMENT_DIR"]).resolve()
    settings = read_settings(experiment)
    database = Database(application.config["DATABASE"])
    database.initialize()
    initialize_experiment(database, experiment, settings)
    initialize_accounts(database, application.config)

    repository = MonitoringRepository(database, settings["university_id"])
    dataset_service = DatasetService(database, experiment, config["DATASETS_DIR"], settings["feature_columns"])
    model_service = ModelService(database, experiment, config["TRAINED_DIR"], settings["feature_columns"])
    application.extensions["eduquality_db"] = database
    application.extensions["eduquality_services"] = {
        "repo": repository, "settings": settings, "analytics": Analytics(repository),
        "datasets": dataset_service, "models": model_service,
        "training": TrainingService(database, dataset_service, model_service),
        "evaluation": EvaluationService(database, dataset_service, model_service, settings),
        "forecast": ForecastService(repository, model_service),
        "reports": ReportCatalog(experiment / "reports"),
    }

    for blueprint in (auth, monitoring, ml, reports_blueprint, support):
        application.register_blueprint(blueprint)
    application.before_request(load_user_and_protect)
    application.jinja_env.globals.update(csrf_token=csrf_token, allowed=allowed, indicators=INDICATORS,
                                        annual_fields=ANNUAL_FIELDS, roles=ROLES, page_url=page_url)
    application.jinja_env.filters["number"] = format_value
    application.jinja_env.filters["report_value"] = report_value

    @application.context_processor
    def common_context():
        return {"current_year": repository.latest_year(), "demo_mode": application.config["DEMO_MODE"]}

    @application.get("/assets/plotly.js")
    def chart_library():
        return Response(plotly_script(), mimetype="application/javascript", headers={"Cache-Control": "public, max-age=604800"})

    @application.get("/health")
    def health():
        return {"status": "ok" if database.scalar("SELECT 1") == 1 else "error"}

    @application.after_request
    def add_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if not request.path.startswith(("/static/", "/assets/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @application.errorhandler(ValueError)
    def invalid_data(error):
        return render_template("error.html", code=400, message=str(error)), 400

    @application.errorhandler(HTTPException)
    def http_error(error):
        messages = {400: error.description, 403: "Недостаточно прав для этой операции", 404: "Страница не найдена",
                    413: "Размер переданного файла слишком велик", 500: "Не удалось завершить операцию"}
        return render_template("error.html", code=error.code, message=messages.get(error.code, "Запрос не выполнен")), error.code

    return application
