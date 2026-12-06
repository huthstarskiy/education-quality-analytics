"""Графики для браузера. Все ряды формируются только из данных приложения."""

import json

import plotly.graph_objects as go

from .constants import INDICATORS

INK = "#263540"
GRID = "#e0e7eb"
ACCENT = "#087e74"
BENCHMARK = "#8c6b36"
RISK = "#b64f4d"
SAFE = "#247f6a"


def configure_figure(figure, height=350, x_title=None, y_title=None):
    figure.update_layout(
        height=height, paper_bgcolor="white", plot_bgcolor="white",
        font={"family": "Segoe UI, DejaVu Sans, sans-serif", "size": 12, "color": INK},
        margin={"l": 65, "r": 20, "t": 35, "b": 52},
        legend={"orientation": "h", "y": 1.10, "x": 0, "font": {"size": 11}},
        hoverlabel={"bgcolor": "white", "font_color": INK},
        xaxis={"title": x_title, "gridcolor": GRID, "linecolor": GRID, "zeroline": False},
        yaxis={"title": y_title, "gridcolor": GRID, "linecolor": GRID, "zeroline": False},
        separators=", ",
    )
    return figure


def json_chart(figure):
    return json.loads(figure.to_json())


def trend_chart(history, metric):
    indicator = INDICATORS[metric]
    years = [row["year"] for row in history]
    values = [row.get(metric) for row in history]
    figure = go.Figure()
    figure.add_trace(go.Scatter(
        x=years, y=values, mode="lines+markers", name="Организация", connectgaps=False,
        line={"color": ACCENT, "width": 2.5}, marker={"size": 7},
        hovertemplate=f"%{{x}} г.<br>%{{y:,.2f}} {indicator.unit}<extra></extra>",
    ))
    if metric == "admission_score":
        figure.add_trace(go.Scatter(
            x=years, y=[row.get("peer_median") for row in history], mode="lines+markers",
            name="Медиана сопоставимой группы", connectgaps=False,
            line={"color": BENCHMARK, "dash": "dash", "width": 2}, marker={"size": 6},
            hovertemplate="%{x} г.<br>%{y:,.2f} балла<extra></extra>",
        ))
    configure_figure(figure, 345, "Год мониторинга", indicator.unit)
    figure.update_xaxes(dtick=1, tickformat="d")
    return json_chart(figure)


def forecast_chart(rows, threshold, max_items=20):
    values = sorted((row for row in rows if row["risk_score"] is not None), key=lambda row: row["risk_score"], reverse=True)[:max_items]
    values.reverse()
    # Полные наименования остаются во всплывающей подсказке, короткие — на оси.
    labels = [row["name"].split(" ·", 1)[0][:42] for row in values]
    figure = go.Figure(go.Bar(
        x=[row["risk_score"] * 100 for row in values],
        y=labels, orientation="h", customdata=[row["name"] for row in values],
        marker_color=[RISK if row["predicted_risk"] else SAFE for row in values],
        text=[f"{row['risk_score'] * 100:.2f}%" for row in values], textposition="outside", cliponaxis=False,
        hovertemplate="%{customdata}<br>Оценка риска: %{x:.2f}%<extra></extra>",
    ))
    figure.add_vline(x=threshold * 100, line_dash="dash", line_color=INK)
    figure.add_annotation(x=threshold*100, y=1.06, xref="x", yref="paper", text=f"Порог {threshold * 100:.0f}%",
                          showarrow=False, xanchor="left", font={"size": 10, "color": INK})
    configure_figure(figure, max(270, min(660, 45 * len(values) + 70)), "Оценка риска, %")
    figure.update_layout(margin={"l": 118, "r": 38, "t": 33, "b": 42}, showlegend=False)
    figure.update_yaxes(tickfont={"size": 11})
    figure.update_xaxes(range=[0, 110])
    return json_chart(figure)


def distribution_chart(rows, current_value, metric):
    indicator = INDICATORS[metric]
    figure = go.Figure(go.Histogram(
        x=[row["value"] for row in rows], marker={"color": ACCENT, "line": {"color": "white", "width": 1}},
        nbinsx=20, hovertemplate="%{x}<br>Организаций: %{y}<extra></extra>",
    ))
    if current_value is not None:
        figure.add_vline(x=current_value, line_color=RISK, line_width=2,
                         annotation_text="Выбранная организация", annotation_position="top right")
    configure_figure(figure, 320, f"{indicator.label}, {indicator.unit}", "Число организаций")
    figure.update_layout(showlegend=False)
    return json_chart(figure)


def completeness_chart(history):
    figure = go.Figure(go.Bar(x=[row["year"] for row in history],
                              y=[row["present"] for row in history], marker_color=ACCENT,
                              hovertemplate="%{x} г.<br>Доступно %{y} показателей<extra></extra>"))
    configure_figure(figure, 240, "Год мониторинга", "Доступно показателей")
    figure.update_xaxes(dtick=1, tickformat="d")
    figure.update_yaxes(range=[0, 15], dtick=2)
    return json_chart(figure)


def model_metrics_chart(rows):
    figure = go.Figure()
    names = [row["Модель"] for row in rows]
    for metric, color in (("Доля верных ответов", ACCENT), ("Гармоническая мера качества", BENCHMARK)):
        figure.add_trace(go.Bar(name=metric, x=[float(row[metric]) for row in rows], y=names,
                                orientation="h", marker_color=color, hovertemplate="%{y}<br>%{x:.4f}<extra></extra>"))
    configure_figure(figure, 320, "Значение меры качества")
    figure.update_layout(barmode="group", margin={"l": 220, "r": 15, "t": 40, "b": 40})
    figure.update_xaxes(range=[0, 1])
    figure.update_yaxes(autorange="reversed")
    return json_chart(figure)


def confusion_chart(matrix):
    figure = go.Figure(go.Heatmap(z=matrix, x=["Достигнут", "Не достигнут"], y=["Достигнут", "Не достигнут"],
                                  colorscale=[[0, "#eaf3f2"], [1, ACCENT]], showscale=False,
                                  text=matrix, texttemplate="%{text}", hovertemplate="Факт: %{y}<br>Прогноз: %{x}<br>%{z}<extra></extra>"))
    configure_figure(figure, 280, "Предсказанный класс", "Фактический класс")
    figure.update_yaxes(autorange="reversed")
    return json_chart(figure)
