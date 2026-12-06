"""Рабочие формы применения моделей, обучения и регистрации наборов данных."""

import json

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, send_file, url_for

from .auth import allowed, requires
from .charts import forecast_chart, model_metrics_chart, confusion_chart
from .datasets import MAX_UPLOAD, fetch_csv
from .models import METRIC_LABELS
from .repository import Page
from .web_helpers import get_page, get_search, get_year, integer, services

ml = Blueprint("ml", __name__)


def model_identifier(parameters=None):
    parameters = request.args if parameters is None else parameters
    model_id = parameters.get("model") or services()["models"].primary()["id"]
    services()["models"].get(model_id)
    return model_id


@ml.get("/forecast")
@requires()
def forecast():
    s = services()
    year = get_year()
    model_id = model_identifier()
    scope = request.args.get("scope", "university")
    search = get_search()
    rows, summary = s["forecast"].calculate(year, model_id, scope, search)
    page_number = min(get_page(), max(1, (len(rows) + 29) // 30))
    page = Page(rows[(page_number - 1) * 30:page_number * 30], len(rows), page_number, 30)
    return render_template("forecast.html", page=page, summary=summary, year=year, scope=scope,
                           q=search, model_id=model_id, models=s["models"].list(), years=s["repo"].years(),
                           chart=forecast_chart(rows, summary["threshold"]))


@ml.post("/forecast/save")
@requires("analyst")
def save_forecast():
    year = get_year(request.form)
    model_id = model_identifier(request.form)
    scope = request.form.get("scope", "university")
    identifier = services()["forecast"].save(year, model_id, scope, get_search(request.form), g.user["id"])
    flash("Прогноз сохранен в базе данных", "success")
    return redirect(url_for("ml.saved_forecast", run_id=identifier))


@ml.get("/forecast/history")
@requires()
def forecast_history():
    owner = None if allowed("admin") else g.user["id"]
    return render_template("forecast_history.html", rows=services()["forecast"].history(owner))


@ml.get("/forecast/history/<run_id>")
@requires()
def saved_forecast(run_id):
    owner = None if allowed("admin") else g.user["id"]
    run, rows = services()["forecast"].get_saved(run_id, owner)
    model = services()["models"].get(run["model_id"])
    return render_template("saved_forecast.html", run=run, rows=rows, model=model,
                           chart=forecast_chart(rows, model["threshold"]))


@ml.get("/models")
@requires()
def models():
    s = services()
    rows = s["models"].list()
    metrics = s["reports"].records("test_results")
    return render_template("models.html", models=rows, metrics=metrics, chart=model_metrics_chart(metrics),
                           settings=s["settings"])


@ml.get("/models/<model_id>")
@requires()
def model_detail(model_id):
    s = services()
    row = s["models"].get(model_id)
    params = json.loads(row["params_json"])
    runs = s["models"].runs(model_id)
    historical = []
    test_metrics = None
    matrix = None
    if row["bundled"]:
        report_id = "initial_results" if row["variant"] == "Исходная модель" else "tuned_results"
        historical = [record for record in s["reports"].records(report_id) if record.get("Модель") == row["name"]]
        manifest_entry = next(item for item in s["settings"]["models"] if item["filename"] == row["filename"])
        if manifest_entry["selected"]:
            test_metrics = next(record for record in s["reports"].records("test_results") if record["Модель"] == row["name"])
        if row["primary_model"]:
            outcomes = s["reports"].records("test_outcomes")
            matrix = [[0, 0], [0, 0]]
            for record in outcomes:
                matrix[int(record["risk"])][int(record["predicted_risk"])] += 1
    elif runs:
        matrix = runs[0]["metrics"]["test"]["matrix"]
    return render_template("model_detail.html", model=row, params=params, historical=historical,
                           test_metrics=test_metrics, runs=runs, metric_labels=METRIC_LABELS,
                           matrix_chart=confusion_chart(matrix) if matrix else None)


@ml.get("/models/<model_id>/download")
@requires("analyst")
def model_download(model_id):
    row, _ = services()["models"].load(model_id)
    return send_file(services()["models"].path(row), as_attachment=True,
                     download_name=row["filename"], mimetype="application/octet-stream")


@ml.post("/models/check")
@requires("analyst")
def model_check():
    upload = request.files.get("model_file")
    if not upload or not upload.filename:
        raise ValueError("Выберите сохраненный файл модели")
    content = upload.stream.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise ValueError("Размер файла модели превышает 10 Мбайт")
    row = services()["models"].check_uploaded(content)
    flash("Файл совпадает с зарегистрированной моделью и доступен для прогнозирования", "success")
    return redirect(url_for("ml.model_detail", model_id=row["id"]))


@ml.route("/lab", methods=["GET", "POST"])
@requires("analyst")
def lab():
    s = services()
    if request.method == "POST":
        dataset_id = request.form.get("dataset", "experiment")
        prototype_id = model_identifier(request.form)
        train_until = integer(request.form.get("train_until"), "Последний год обучения", 2022, 1900, 2100)
        validation_year = integer(request.form.get("validation_year"), "Валидационный год", 2023, 1900, 2100)
        test_until = integer(request.form.get("test_until"), "Последний тестовый год", 2025, 1900, 2100)
        model_id = s["training"].fit(dataset_id, prototype_id, train_until, validation_year, test_until, g.user["id"])
        flash("Обучение завершено. Модель и результаты проверки сохранены", "success")
        return redirect(url_for("ml.model_detail", model_id=model_id))
    return render_template("lab.html", datasets=s["datasets"].list(), models=s["models"].list(),
                           runs=s["models"].runs(), selected=request.args.get("dataset", "experiment"))


@ml.get("/datasets")
@requires()
def datasets():
    s = services()
    dataset_id = request.args.get("dataset", "experiment")
    row = s["datasets"].get(dataset_id)
    preview, missing, classes = s["datasets"].preview(dataset_id)
    preview = preview.astype(object).where(preview.notna(), None)
    return render_template("datasets.html", datasets=s["datasets"].list(), selected=row,
                           columns=list(preview.columns), rows=preview.values.tolist(), missing=missing,
                           classes=classes, source_url=current_app.config["SOURCE_CSV_URL"],
                           features=s["settings"]["feature_columns"])


@ml.post("/datasets/import")
@requires("analyst")
def import_dataset():
    s = services()
    name = request.form.get("name", "")
    method = request.form.get("method", "file")
    if method == "url":
        source = request.form.get("url", "").strip()
        content = fetch_csv(source)
        origin = source
    elif method == "file":
        upload = request.files.get("datafile")
        if not upload or not upload.filename:
            raise ValueError("Выберите файл с данными")
        content = upload.stream.read(MAX_UPLOAD + 1)
        origin = "Локальный файл: " + upload.filename[:150]
    else:
        raise ValueError("Некорректный способ загрузки")
    identifier = s["datasets"].register(content, name, origin, g.user["id"])
    flash("Набор проверен и добавлен в реестр", "success")
    return redirect(url_for("ml.datasets", dataset=identifier))


@ml.get("/datasets/<dataset_id>/download")
@requires()
def download_dataset(dataset_id):
    row = services()["datasets"].get(dataset_id)
    path = services()["datasets"].path(row)
    return send_file(path, as_attachment=True, download_name=path.name)


def evaluation_parameters(parameters):
    model_id = model_identifier(parameters)
    dataset_id = parameters.get("dataset", "experiment")
    first_year = integer(parameters.get("first_year"), "Начальный год", 2024, 1900, 2100)
    last_year = integer(parameters.get("last_year"), "Конечный год", 2025, 1900, 2100)
    return model_id, dataset_id, first_year, last_year


@ml.get("/evaluation")
@requires()
def evaluation():
    s = services()
    model_id, dataset_id, first_year, last_year = evaluation_parameters(request.args)
    result = s["evaluation"].calculate(model_id, dataset_id, first_year, last_year)
    errors = [row for row in result["rows"] if row["actual"] != row["predicted"]]
    owner = None if allowed("admin") else g.user["id"]
    return render_template("evaluation.html", result=result, models=s["models"].list(), datasets=s["datasets"].list(),
                           metric_labels=METRIC_LABELS, chart=confusion_chart(result["metrics"]["matrix"]),
                           errors=errors[:50], history=s["evaluation"].history(owner))


@ml.post("/evaluation/save")
@requires("analyst")
def save_evaluation():
    identifier = services()["evaluation"].save(*evaluation_parameters(request.form), g.user["id"])
    flash("Результаты проверки сохранены", "success")
    return redirect(url_for("ml.saved_evaluation", run_id=identifier))


@ml.get("/evaluation/<run_id>")
@requires()
def saved_evaluation(run_id):
    s = services()
    owner = None if allowed("admin") else g.user["id"]
    result = s["evaluation"].get(run_id, owner)
    errors = [row for row in result["rows"] if row["actual"] != row["predicted"]]
    return render_template("evaluation.html", result=result, models=s["models"].list(), datasets=s["datasets"].list(),
                           metric_labels=METRIC_LABELS, chart=confusion_chart(result["metrics"]["matrix"]),
                           errors=errors[:50], history=s["evaluation"].history(owner))
