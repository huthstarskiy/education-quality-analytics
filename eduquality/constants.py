"""Наименования и единицы измерения показателей предметной области."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Indicator:
    label: str
    unit: str
    decimals: int = 2
    category: str = "Образовательная деятельность"


INDICATORS = {
    "admission_score": Indicator("Средний балл поступивших", "балл"),
    "student_count": Indicator("Численность студентов", "чел.", 0),
    "faculty_count": Indicator("Численность преподавателей", "чел.", 0, "Кадры"),
    "degree_share": Indicator("Преподаватели с ученой степенью", "%", 2, "Кадры"),
    "fulltime_staff_share": Indicator("Доля штатных преподавателей", "%", 2, "Кадры"),
    "fulltime_student_share": Indicator("Доля очной формы обучения", "%"),
    "master_share": Indicator("Доля обучающихся в магистратуре", "%"),
    "foreign_student_share": Indicator("Доля иностранных студентов", "%"),
    "computers_per_student": Indicator("Компьютеров на студента", "ед.", 2, "Ресурсы"),
    "study_area_per_student": Indicator("Учебная площадь на студента", "м²", 2, "Ресурсы"),
    "books_per_student": Indicator("Учебных изданий на студента", "ед.", 2, "Ресурсы"),
    "practice_partners": Indicator("Предприятия — базы практики", "ед.", 0),
    "education_income_share": Indicator("Доля образовательных доходов", "%", 2, "Финансы"),
    "income_per_student": Indicator("Доходы на студента", "тыс. руб.", 2, "Финансы"),
    "peer_median": Indicator("Медианный балл сопоставимых организаций", "балл"),
    "score_gap": Indicator("Отклонение от медианного балла", "балл"),
    "is_private": Indicator("Частная организация", "", 0),
    "is_branch": Indicator("Филиал", "", 0),
}

ANNUAL_FIELDS = tuple(key for key in INDICATORS if key not in {
    "peer_median", "score_gap", "is_private", "is_branch"
})

ROLES = {
    "viewer": "Наблюдатель",
    "analyst": "Аналитик",
    "admin": "Администратор"
}

ROLE_LEVEL = {"viewer": 0, "analyst": 1, "admin": 2}

BRANCH_NAMES = {
    1943: "Москва",
    12012789: "Воронеж",
    12012790: "Рязань",
    12012791: "Краснодар",
    12012792: "Ростов-на-Дону",
    12012793: "Сергиев Посад",
    12012794: "Тула",
    12012795: "Пенза",
    12012796: "Нижний Новгород"
}

REPORT_TITLES = {
    "data_quality": "Полнота исходных данных",
    "indicator_catalog": "Состав числовых показателей",
    "university_summary": "Сведения о подразделениях университета",
    "annual_coverage": "Охват мониторинга по годам",
    "coverage_matrix": "Полнота наблюдений по подразделениям",
    "year_summary": "Распределение целевой переменной",
    "split_summary": "Разделение выборки",
    "cross_validation": "Результаты последовательной проверки",
    "cross_validation_summary": "Средние результаты проверки",
    "initial_results": "Исходные модели",
    "parameter_search": "Подбор параметров",
    "threshold_results": "Подбор порога принятия решения",
    "tuned_results": "Модели после подбора параметров",
    "model_comparison": "Сравнение до и после подбора",
    "model_selection": "Выбор основной модели",
    "test_results": "Результаты тестирования моделей",
    "test_outcomes": "Подробные результаты тестирования",
    "error_summary": "Анализ ошибок по годам",
    "university_test": "Контрольные прогнозы университета",
    "university_forecast": "Прогноз университета на 2026 год",
    "model_verification": "Проверка сохраненных моделей",
}


def format_value(value, key=None):
    if value is None:
        return "—"
    indicator = INDICATORS.get(key)
    digits = indicator.decimals if indicator else 2
    return f"{float(value):,.{digits}f}".replace(",", " ").replace(".", ",")
