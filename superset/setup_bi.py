import json
import os
from urllib.parse import quote_plus

from superset import db, security_manager
from superset.app import create_app


SLUG = "potter-houses"
TITLE = "PotterAPI — персонажи и факультеты"
METRICS = [
    ("characters", "Персонажи, чел.", "SUM(characters_count)", ",.0f"),
    ("characters_pct", "Доля справочника, %", "100.0 * SUM(characters_count) / nullIf(MAX(total_characters), 0)", ",.2f"),
    ("avg_birth_year", "Средний год рождения", "intDiv(SUM(birth_year_sum), nullIf(SUM(characters_with_birth_year), 0))", ".0f"),
    ("actors_pct", "Указан актёр, %", "100.0 * SUM(characters_with_actor) / nullIf(SUM(characters_count), 0)", ",.2f"),
]


def main():
    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable, SqlMetric
        from superset.models.core import Database
        from superset.models.dashboard import Dashboard
        from superset.models.slice import Slice

        admin = security_manager.find_user(username=os.environ["SUPERSET_ADMIN_USERNAME"])
        if not admin:
            raise RuntimeError("Сначала выполните инициализацию Superset")
        database = db.session.query(Database).filter_by(database_name="Potter ClickHouse").one_or_none()
        if database is None:
            database = Database(database_name="Potter ClickHouse", expose_in_sqllab=True)
            db.session.add(database)
        database.sqlalchemy_uri = (
            f"clickhousedb://{quote_plus(os.environ['CLICKHOUSE_USER'])}:"
            f"{quote_plus(os.environ['CLICKHOUSE_PASSWORD'])}@clickhouse:8123/dm"
        )
        database.allow_dml = False
        db.session.flush()
        dataset = db.session.query(SqlaTable).filter_by(
            database_id=database.id, schema="dm", table_name="house_summary"
        ).one_or_none()
        if dataset is None:
            dataset = SqlaTable(database=database, schema="dm", table_name="house_summary", owners=[admin])
            db.session.add(dataset)
            db.session.flush()
        dataset.fetch_metadata()
        dataset.description = (
            "Одна строка — факультет текущего справочника PotterAPI. "
            "Доля справочника считается от всех персонажей независимо от фильтра. "
            "Средний год рождения учитывает только распознанные годы и пересчитывается как отношение сумм; дробная часть отбрасывается."
        )
        for metric in list(dataset.metrics):
            if metric.metric_name in ("parents_pct", "avg_children"):
                db.session.delete(metric)
        for name, label, expression, number_format in METRICS:
            metric = next((item for item in dataset.metrics if item.metric_name == name), None)
            if metric is None:
                metric = SqlMetric(metric_name=name, table=dataset)
                db.session.add(metric)
            metric.verbose_name = label
            metric.expression = expression
            metric.d3format = number_format

        specs = [
            (label, "big_number_total", {"metric": name, "y_axis_format": number_format})
            for name, label, expression, number_format in METRICS
        ]
        specs.extend([
            ("Персонажи по факультетам, чел.", "echarts_timeseries_bar", {
                "x_axis": "house", "metrics": ["characters"], "groupby": [],
                "x_axis_title": "Факультет", "y_axis_title": "Персонажи, чел.",
                "y_axis_format": ",.0f", "order_desc": True,
            }),
            ("Сравнение факультетов", "table", {
                "query_mode": "aggregate", "groupby": ["house", "founder", "animal"],
                "metrics": [metric[0] for metric in METRICS], "page_length": 10,
            }),
        ])
        previous_titles = {
            "Доля справочника, %": "С указанными детьми, %",
            "Средний год рождения": "Упоминаний детей на персонажа",
        }
        charts = []
        for title, kind, options in specs:
            chart = db.session.query(Slice).filter_by(
                slice_name=title, datasource_id=dataset.id, datasource_type="table"
            ).one_or_none()
            if chart is None and title in previous_titles:
                chart = db.session.query(Slice).filter_by(
                    slice_name=previous_titles[title], datasource_id=dataset.id, datasource_type="table"
                ).one_or_none()
            if chart is None:
                chart = Slice(slice_name=title, datasource_id=dataset.id, datasource_type="table", owners=[admin])
                db.session.add(chart)
            chart.slice_name = title
            chart.viz_type = kind
            chart.query_context = None
            chart.description = dataset.description
            chart.params = json.dumps({
                "datasource": f"{dataset.id}__table", "viz_type": kind,
                "time_range": "No filter", "adhoc_filters": [], "row_limit": 1000,
                **options,
            }, ensure_ascii=False)
            db.session.flush()
            charts.append(chart)

        positions = {
            "DASHBOARD_VERSION_KEY": "v2",
            "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
            "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": ["ROW-1", "ROW-2"], "parents": ["ROOT_ID"]},
            "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": TITLE}},
        }
        for row_number, row_charts in enumerate((charts[:4], charts[4:]), start=1):
            row_id = f"ROW-{row_number}"
            positions[row_id] = {
                "id": row_id, "type": "ROW", "children": [f"CHART-{chart.id}" for chart in row_charts],
                "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
            for chart in row_charts:
                chart_id = f"CHART-{chart.id}"
                positions[chart_id] = {
                    "id": chart_id, "type": "CHART", "children": [],
                    "parents": ["ROOT_ID", "GRID_ID", row_id],
                    "meta": {"chartId": chart.id, "sliceName": chart.slice_name, "uuid": str(chart.uuid),
                             "width": 3 if row_number == 1 else 6, "height": 24 if row_number == 1 else 55},
                }
        filters = [{
            "id": "NATIVE_FILTER-house", "name": "Факультеты", "filterType": "filter_select",
            "targets": [{"datasetId": dataset.id, "column": {"name": "house"}}],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []}, "cascadeParentIds": [],
            "controlValues": {"multiSelect": True, "enableEmptyFilter": False,
                              "defaultToFirstItem": False, "searchAllOptions": False},
            "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
            "type": "NATIVE_FILTER",
        }]
        dashboard = db.session.query(Dashboard).filter_by(slug=SLUG).one_or_none()
        if dashboard is None:
            dashboard = Dashboard(slug=SLUG, owners=[admin])
            db.session.add(dashboard)
        dashboard.dashboard_title = TITLE
        dashboard.published = True
        dashboard.slices = charts
        dashboard.position_json = json.dumps(positions, ensure_ascii=False)
        dashboard.json_metadata = json.dumps({
            "native_filter_configuration": filters, "color_scheme": "supersetColors",
            "refresh_frequency": 0,
        }, ensure_ascii=False)
        db.session.commit()
        print(f"Готово: /superset/dashboard/{SLUG}/; dataset={dataset.id}; графиков={len(charts)}")


if __name__ == "__main__":
    main()
