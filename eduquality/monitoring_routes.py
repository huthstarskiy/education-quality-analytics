"""Страницы мониторинга, справочники и сравнительный анализ."""

from flask import Blueprint, render_template, request

from .auth import requires
from .charts import completeness_chart, distribution_chart, trend_chart, forecast_chart
from .constants import ANNUAL_FIELDS, INDICATORS
from .repository import Page
from .web_helpers import get_metric, get_org, get_page, get_search, get_year, organization_options, services

monitoring = Blueprint("monitoring", __name__)


@monitoring.get("/")
@requires()
def dashboard():
    s = services()
    year = get_year()
    org_id = get_org()
    metric = get_metric()
    snapshot = s["analytics"].overview(org_id, year)
    model = s["models"].primary()
    forecasts, forecast_summary = s["forecast"].calculate(year, model["id"])
    risk_map = {row["id"]: row for row in forecasts}
    for row in snapshot["branches"]:
        row["prediction"] = risk_map.get(row["id"])
    return render_template(
        "dashboard.html", snapshot=snapshot, year=year, org=org_id, metric=metric,
        years=s["repo"].years(), organizations=organization_options(year, org_id),
        chart=trend_chart(snapshot["history"], metric), forecast_summary=forecast_summary,
        risk_chart=forecast_chart(forecasts, model["threshold"], 10),
        model=model, count=s["repo"].summary_counts(),
    )


@monitoring.get("/branches")
@requires()
def branches():
    s = services()
    year = get_year()
    rows = s["analytics"].branch_snapshot(year)
    history = s["repo"].branches()
    return render_template("branches.html", year=year, years=s["repo"].years(), rows=rows, history=history)


@monitoring.get("/branch/<int:org_id>")
@requires()
def branch_detail(org_id):
    s = services()
    if org_id not in s["repo"].university_ids():
        raise ValueError("Подразделение не относится к университету")
    org = s["repo"].organization(org_id)
    history = s["repo"].history(org_id)
    chart = trend_chart(history, get_metric())
    coverage = s["analytics"].historical_completeness(org_id)
    return render_template("branch_detail.html", organization=org, history=history,
                           chart=chart, coverage_chart=completeness_chart(coverage), metric=get_metric())


@monitoring.get("/indicators")
@requires()
def indicators():
    s = services()
    org_id = get_org(allow_empty=True)
    year_raw = request.args.get("year")
    year = get_year() if year_raw else None
    search = get_search()
    general = request.args.get("general") == "1"
    page = s["repo"].raw_page(org_id, year, search, general, get_page())
    return render_template("indicators.html", page=page, org=org_id, year=year, q=search,
                           general=general, years=s["repo"].years(), branches=s["repo"].branches(),
                           catalog_count=len(s["repo"].catalog()))


@monitoring.get("/compare")
@requires()
def comparison():
    s = services()
    year, org_id, metric = get_year(), get_org(), get_metric()
    search = get_search()
    result = s["analytics"].comparison(org_id, year, metric, search)
    # Распределение всегда строится для всей сопоставимой группы, а не для результатов поиска.
    full_group = s["analytics"].comparison(org_id, year, metric)
    chart = distribution_chart(full_group["full_rows"], result["current"].get(metric), metric)
    rows = result["full_rows"]
    page = min(get_page(), max(1, (len(rows) + 29) // 30))
    pagination = Page(rows[(page - 1) * 30:page * 30], len(rows), page, 30)
    return render_template("comparison.html", result=result, chart=chart, year=year,
                           org=org_id, metric=metric, q=search, years=s["repo"].years(),
                           organizations=organization_options(year, org_id), page=pagination)


@monitoring.get("/directory")
@requires()
def directory():
    s = services()
    year = get_year()
    search = get_search()
    scope = request.args.get("scope", "all")
    if scope not in ("university", "all"):
        raise ValueError("Неизвестная область поиска")
    rows = s["repo"].select_organizations(year, scope, search, 2000)
    page = min(get_page(), max(1, (len(rows) + 29) // 30))
    return render_template("directory.html", year=year, years=s["repo"].years(), q=search,
                           scope=scope, page=Page(rows[(page - 1) * 30:page * 30], len(rows), page, 30))


@monitoring.get("/help")
@requires()
def help_page():
    return render_template("help.html", settings=services()["settings"], counts=services()["repo"].summary_counts())
