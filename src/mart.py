import logging
import os
import re
from collections import defaultdict
from pathlib import Path

import clickhouse_connect


ROOT = Path(__file__).resolve().parents[1]


def get_client():
    return clickhouse_connect.get_client(
        host=os.getenv("CLICKHOUSE_HOST", "127.0.0.1"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
    )


def build(client):
    for statement in (ROOT / "sql" / "marts.sql").read_text(encoding="utf-8").split(";"):
        if statement.strip():
            client.command(statement)


def check(client):
    characters = client.query_df("SELECT * FROM potter.characters")
    houses = client.query_df("SELECT * FROM potter.houses")
    if characters.empty or houses.empty:
        raise ValueError("ODS пуст: сначала выполните загрузку ДЗ2")
    for frame, key in ((characters, "full_name"), (houses, "house")):
        if frame[key].isna().any() or frame[key].str.strip().eq("").any():
            raise ValueError(f"ODS: пустой ключ {key}")
        if frame[key].str.strip().duplicated().any():
            raise ValueError(f"ODS: повтор ключа {key} после удаления пробелов")
    if not houses["house"].eq(houses["house"].str.strip()).all() or "Unknown" in set(houses["house"]):
        raise ValueError("ODS: названия факультетов должны быть без краевых пробелов и не Unknown")

    detail = client.query_df("SELECT * FROM dm.character_detail ORDER BY full_name")
    summary = client.query_df("SELECT * FROM dm.house_summary ORDER BY house")
    for frame, key in ((detail.drop(columns="birth_year"), "full_name"), (summary, "house")):
        if frame.empty or frame.isna().any().any() or frame[key].eq("").any() or frame[key].duplicated().any():
            raise ValueError(f"DM: нарушен ключ {key} или обязательные поля")
    if len(detail) != len(characters):
        raise ValueError("DM: JOIN изменил количество персонажей")

    house_lookup = houses.set_index("house").to_dict("index")
    actual_years = detail.set_index("full_name")["birth_year"].fillna(0).to_dict()
    expected = defaultdict(lambda: {
        "characters_count": 0, "characters_with_actor": 0,
        "characters_with_birth_year": 0, "birth_year_sum": 0,
        "total_characters": len(characters),
    })
    for character in characters.to_dict("records"):
        house = character["hogwarts_house"].strip()
        if house not in house_lookup:
            house = "Unknown"
        match = re.search(r"([0-9]{4})$", character["birthdate"].strip())
        birth_year = None
        if match:
            birth_year = int(match.group(1)) or None
        if actual_years[character["full_name"].strip()] != (birth_year or 0):
            raise ValueError(f"DM: неверный год рождения {character['full_name']}")
        group = expected[house]
        group["characters_count"] += 1
        group["characters_with_actor"] += int(bool(character["interpreted_by"].strip()))
        if birth_year is not None:
            group["characters_with_birth_year"] += 1
            group["birth_year_sum"] += birth_year

    if set(summary["house"]) != set(expected):
        raise ValueError("DM: состав факультетов не совпадает с ODS")
    for row in summary.to_dict("records"):
        for metric, value in expected[row["house"]].items():
            if row[metric] != value:
                raise ValueError(f"DM: {row['house']}, {metric}: {row[metric]} != {value}")
        reference = house_lookup.get(row["house"], {"founder": "Unknown", "animal": "Unknown"})
        if row["founder"] != reference["founder"] or row["animal"] != reference["animal"]:
            raise ValueError("DM: неверные атрибуты факультета")
    logging.info("PASS: ключи, обязательные поля, JOIN и независимая сверка всех показателей по факультетам")
    logging.info("Витрина: %s строк, %s уникальных факультетов", len(summary), summary["house"].nunique())
    logging.info("Результат витрины:\n%s", summary.to_string(index=False))
