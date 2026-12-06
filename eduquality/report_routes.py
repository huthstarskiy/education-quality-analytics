"""Просмотр отчетов и подготовка экспортируемых таблиц."""

from io import BytesIO

from flask import Blueprint, g, render_template, request, send_file

from .auth import allowed, requires
from .constants import ANNUAL_FIELDS, INDICATORS, REPORT_TITLES
from .exports import MIME_TYPES, make_export
from .ml_routes import model_identifier
from .models import METRIC_LABELS
from .web_helpers import get_metric, get_org, get_page, get_search, get_year, services

reports = Blueprint("reports", __name__)


def forecast_export(rows):
    columns = ["Организация", "Средний балл", "Медианный балл", "Расчетная оценка риска, %", "Результат"]
    records = []
    for row in rows:
        value = row["risk_score"]
        reason = row["reason"]
        decision = reason if reason else ("Выявлен риск" if row["predicted_risk"] == 1 else "Риск не выявлен")
        records.append([row["name"], row["admission_score"], row["peer_median"], value * 100 if value is not None else None, decision])
    return columns, records


@reports.get("/reports")
@requires()
def catalog():
    service = services()["reports"]
    selected = request.args.get("report", "test_results")
    if selected not in REPORT_TITLES:
        raise ValueError("Отчет не найден")
    columns, page = service.page(selected, get_search(), get_page())
    return render_template("reports.html", reports=service.listing(), selected=selected, title=REPORT_TITLES[selected],
                           columns=columns, page=page, q=get_search())


def report_bundle(kind):
    s = services()
    if kind in REPORT_TITLES:
        columns, rows = s["reports"].read(kind)
        phrase = get_search().casefold()
        if phrase:
            rows = [row for row in rows if any(phrase in str(value).casefold() for value in row)]
        return REPORT_TITLES[kind], columns, rows, "Результаты эксперимента на данных мониторинга."

    if kind == "overview":
        year, org = get_year(), get_org()
        snapshot = s["analytics"].overview(org, year)
        rows = [[item["label"], item["unit"], item["value"], item["previous"], item["delta"], item["change"]] for item in snapshot["metrics"]]
        return f"Сводный отчет: {snapshot['organization_name']}, {year}", ["Показатель", "Единица", "Текущий год", "Предыдущий год", "Изменение", "Изменение, %"], rows, "Отсутствующие значения не заменены нулями."

    if kind == "branches":
        year = get_year()
        snapshots = s["analytics"].branch_snapshot(year)
        rows = [[row["short_name"], row["region"], row["admission_score"], row["student_count"], row["degree_share"], row["available"]] for row in snapshots]
        return f"Подразделения университета, {year}", ["Подразделение", "Регион", "Средний балл", "Студентов, чел.", "Преподаватели с ученой степенью, %", "Доступно показателей"], rows, "Год мониторинга указан в заголовке."

    if kind == "comparison":
        year, org, metric = get_year(), get_org(), get_metric()
        comparison = s["analytics"].comparison(org, year, metric, get_search())
        rows = [[row["rank"], row["name"], row["region"], row["value"]] for row in comparison["full_rows"]]
        return f"Сравнение: {INDICATORS[metric].label}, {year}", ["Позиция", "Организация", "Регион", INDICATORS[metric].unit], rows, "Сопоставимая группа формируется по типу организации и году."

    if kind == "raw":
        org = get_org(allow_empty=True)
        year = get_year() if request.args.get("year") else None
        page = s["repo"].raw_page(org, year, get_search(), request.args.get("general") == "1", page=1, size=10000)
        rows = [[row["short_name"], row["year"], row["indicator_name"], row["indicator_unit"], row["area"], row["specialty_code"], row["indicator_value"]] for row in page.rows]
        return "Первичные показатели университета", ["Организация", "Год", "Показатель", "Единица", "Область", "Код направления", "Значение"], rows, "Значения представлены в исходном виде."

    if kind == "directory":
        rows = s["repo"].select_organizations(get_year(), request.args.get("scope", "all"), get_search(), 2000)
        return "Справочник образовательных организаций", ["Идентификатор", "Организация", "Регион", "Год", "Средний балл"], [[row["id"], row["name"], row["region"], row["year"], row["admission_score"]] for row in rows], "Данные официального мониторинга."

    if kind == "forecast":
        year, model_id = get_year(), model_identifier()
        rows, summary = s["forecast"].calculate(year, model_id, request.args.get("scope", "university"), get_search())
        columns, data = forecast_export(rows)
        return f"Прогноз риска на {summary['target_year']} год", columns, data, f"Порог модели: {summary['threshold']:.2f}. Расчетная оценка не является гарантией результата."

    if kind == "saved_forecast":
        run_id = request.args.get("run", "")
        owner = None if allowed("admin") else g.user["id"]
        run, rows = s["forecast"].get_saved(run_id, owner)
        columns, data = forecast_export(rows)
        return f"Сохраненный прогноз на {run['target_year']} год", columns, data, f"Дата расчета: {run['created_at']}."

    if kind == "training":
        model_id = request.args.get("model", "")
        runs = s["models"].runs(model_id)
        if not runs:
            raise ValueError("Результаты обучения не найдены")
        run = runs[0]
        columns = ["Выборка", "Количество наблюдений", *METRIC_LABELS.values()]
        rows = [[name, run["metrics"][key]["count"], *[run["metrics"][key][metric] for metric in METRIC_LABELS]] for key, name in (("train", "Обучающая"), ("validation", "Валидационная"), ("test", "Тестовая"))]
        return f"Результаты обучения: {run['model_name']}", columns, rows, f"Обучение до {run['train_until']} года, тестирование до {run['test_until']} года."

    if kind == "evaluation":
        from .ml_routes import evaluation_parameters
        run_id = request.args.get("run")
        if run_id:
            owner = None if allowed("admin") else g.user["id"]
            result = s["evaluation"].get(run_id, owner)
        else:
            result = s["evaluation"].calculate(*evaluation_parameters(request.args))
        columns = ["Организация", "Целевой год", "Медиана", "Фактический балл", "Фактический класс", "Прогнозируемый класс", "Оценка риска, %"]
        rows = [[row["org_id"], row["target_year"], row["peer_median"], row["future_score"], row["actual"], row["predicted"], row["risk_score"] * 100] for row in result["rows"]]
        return f"Проверка модели: {result['model']['name']}", columns, rows, result["note"]

    raise ValueError("Неизвестный тип отчета")


@reports.get("/export/<kind>/<format_name>")
@requires()
def export(kind, format_name):
    title, columns, rows, note = report_bundle(kind)
    data = make_export(format_name, title, columns, rows, note)
    services()["repo"].db.audit(g.user["id"], "Экспорт отчета", f"{kind} / {format_name}")
    return send_file(BytesIO(data), as_attachment=True, download_name=f"eduquality_{kind}.{format_name}", mimetype=MIME_TYPES[format_name])
