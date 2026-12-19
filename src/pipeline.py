import os
import logging

import pandas as pd
import requests
import clickhouse_connect
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def extract():
    api_url = os.environ["POTTER_API_BASE_URL"].rstrip("/")
    page_size = int(os.environ["API_PAGE_SIZE"])
    timeout = int(os.environ["API_TIMEOUT"])
    endpoints = ["books", "characters", "spells", "houses"]

    raw = {}

    if page_size < 1 or timeout < 1:
        raise ValueError("API_PAGE_SIZE и API_TIMEOUT должны быть положительными")
    retries = Retry(
        total=3, backoff_factor=2, allowed_methods=["GET"],
        status_forcelist=[429, 500, 502, 503, 504], respect_retry_after_header=True,
    )
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retries))
        session.mount("http://", HTTPAdapter(max_retries=retries))
        for endpoint in endpoints:
            raw[endpoint] = []
            page = 1
            previous_page = None

            while True:
                logging.info("GET %s/%s: page=%s", api_url, endpoint, page)
                response = session.get(
                    f"{api_url}/{endpoint}",
                    params={"max": page_size, "page": page},
                    timeout=timeout,
                )

                if response.status_code == 404 and page > 1:
                    if response.json() == {"error": "Invalid Params"}:
                        break

                response.raise_for_status()
                rows = response.json()
                if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                    raise ValueError(f"{endpoint}: API вернул не список объектов")
                if rows and rows == previous_page:
                    raise ValueError(f"{endpoint}: API повторяет страницу {page - 1}")
                raw[endpoint].extend(rows)
                logging.info("%s: HTTP %s, page=%s, rows=%s", endpoint, response.status_code, page, len(rows))

                if len(rows) < page_size:
                    break
                previous_page = rows
                page += 1
            logging.info("%s: всего получено %s строк", endpoint, len(raw[endpoint]))

    return raw


def check_input(raw):
    keys = {"books": "number", "characters": "fullName", "spells": "spell", "houses": "house"}
    for name, key in keys.items():
        frame = pd.DataFrame(raw[name])
        if frame.empty or frame[key].isna().any() or frame[key].astype(str).str.strip().eq("").any():
            raise ValueError(f"{name}: пустые данные или обязательный ключ")
        if frame[key].duplicated().any():
            raise ValueError(f"{name}: повтор ключа {key}")
    books = pd.DataFrame(raw["books"])
    if books["title"].isna().any() or books["title"].str.strip().eq("").any():
        raise ValueError("books: отсутствует название")
    for column in ("number", "pages"):
        values = pd.to_numeric(books[column], errors="coerce")
        if not (values.between(1, 65535) & values.mod(1).eq(0)).all():
            raise ValueError(f"books: некорректное значение {column}")
    logging.info("PASS: уникальность ключей, обязательные поля, диапазоны number/pages")


def clean_children(children):
    result = []
    for child in children:
        name = child.strip()
        if name and name not in result:
            result.append(name)
    return result


def transform(raw):
    books = pd.DataFrame(raw["books"])
    books = books.drop(columns="index").rename(columns={
        "originalTitle": "original_title",
        "releaseDate": "release_date",
        "cover": "cover_url",
    })
    books = books.drop_duplicates(subset="number")
    books["number"] = books["number"].astype(int)
    books["pages"] = books["pages"].astype(int)

    characters = pd.DataFrame(raw["characters"])
    characters = characters.drop(columns="index").rename(columns={
        "fullName": "full_name",
        "hogwartsHouse": "hogwarts_house",
        "interpretedBy": "interpreted_by",
    })
    characters = characters.drop_duplicates(subset="full_name")
    characters["children"] = characters["children"].apply(clean_children)

    spells = pd.DataFrame(raw["spells"]).drop(columns="index")
    spells = spells.drop_duplicates(subset="spell")

    houses = pd.DataFrame(raw["houses"]).drop(columns="index")
    houses = houses.drop_duplicates(subset="house")

    tables = {
        "books": books,
        "characters": characters,
        "spells": spells,
        "houses": houses,
    }
    return tables


def load(tables):
    try:
        client = clickhouse_connect.get_client(
            host=os.getenv("CLICKHOUSE_HOST", "127.0.0.1"),
            port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
            username=os.environ["CLICKHOUSE_USER"],
            password=os.environ["CLICKHOUSE_PASSWORD"],
        )
    except Exception:
        logging.exception("Не удалось подключиться к ClickHouse. Проверьте Docker и .env")
        raise

    try:
        for name, frame in tables.items():
            client.command(f"TRUNCATE TABLE potter.{name}")
            client.insert_df(f"potter.{name}", frame)
            logging.info("%s: загружено %s строк", name, len(frame))
    except Exception:
        client.close()
        logging.exception("Ошибка загрузки в ClickHouse")
        raise
    else:
        client.close()
