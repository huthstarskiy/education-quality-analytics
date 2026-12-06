"""Единые правила чтения параметров веб-форм и построения страниц."""

from flask import current_app, request

from .constants import ANNUAL_FIELDS


def services():
    return current_app.extensions["eduquality_services"]


def integer(value, label, default=None, minimum=None, maximum=None):
    if value is None or value == "":
        value = default
    try:
        result = int(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Некорректное значение: {label}") from exc
    if minimum is not None and result < minimum:
        raise ValueError(f"{label}: минимальное значение {minimum}")
    if maximum is not None and result > maximum:
        raise ValueError(f"{label}: максимальное значение {maximum}")
    return result


def get_year(parameters=None):
    parameters = request.args if parameters is None else parameters
    repo = services()["repo"]
    year = integer(parameters.get("year"), "Год", repo.latest_year())
    if year not in repo.years():
        raise ValueError("Год отсутствует в мониторинге")
    return year


def get_org(parameters=None, allow_empty=False):
    parameters = request.args if parameters is None else parameters
    repo = services()["repo"]
    raw = parameters.get("org")
    if allow_empty and not raw:
        return None
    org_id = integer(raw, "Организация", repo.university_id, 1)
    if not repo.organization(org_id):
        raise ValueError("Образовательная организация не найдена")
    return org_id


def get_metric(parameters=None):
    parameters = request.args if parameters is None else parameters
    key = parameters.get("metric", "admission_score")
    if key not in ANNUAL_FIELDS:
        raise ValueError("Неизвестный показатель")
    return key


def get_page():
    return integer(request.args.get("page"), "Страница", 1, 1)


def get_search(parameters=None):
    parameters = request.args if parameters is None else parameters
    return parameters.get("q", "").strip()[:160]


def organization_options(year, selected=None):
    repo = services()["repo"]
    rows = repo.university_rows(year)
    if selected and selected not in [row["id"] for row in rows]:
        org = repo.organization(selected, year)
        if org:
            rows.append(dict(org, short_name=org["name"]))
    return rows
