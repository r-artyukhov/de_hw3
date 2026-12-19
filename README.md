# Домашнее задание 3 по курсу DE (ИИ25)

ДЗ3 продолжает проект из [ДЗ2](https://github.com/r-artyukhov/de_hw2).

## Архитектура

- Источник данных: API, подробное описание в пункте "Описание источника данных"
- Целевая БД: ClickHouse.
- Реализация ETL на базе Airflow
- Дашборд: Apache Superset.

![Архитектура проекта ДЗ3](image/architecture_airflow.jpg)

## Описание источника данных

- Тип источника: API.
- Данные: справочная информация по Гарри Поттеру.
- URL: `https://potterapi.onrender.com/en`.
- API публичный, ключ не нужен.

| Endpoint API | Данные | Таблица в БД |
|---|---|---|
| `/books` | Книги | `potter.books` |
| `/characters` | Персонажи | `potter.characters` |
| `/spells` | Заклинания | `potter.spells` |
| `/houses` | Факультеты | `potter.houses` |

Витрины используют персонажей и факультеты. Книги и заклинания продолжают
загружаться, как в ДЗ2, но в показатели дашборда не входят.

## Пример запроса и ответа

Базовый URL задаётся параметром `POTTER_API_BASE_URL` в `.env`.
Пример запроса первой страницы с одной записью:

```http
GET https://potterapi.onrender.com/en/books?max=1&page=1
```

Пример ответа с сокращённым набором полей:

```json
[
  {
    "number": 1,
    "title": "Harry Potter and the Sorcerer's Stone",
    "pages": 223,
    "index": 0
  }
]
```

- `page` — номер страницы; загрузчик начинает с `1`.
- `max` — размер страницы, задаётся через `API_PAGE_SIZE`.
- Выгрузка заканчивается на неполной или пустой странице либо ответе
  `404 {"error":"Invalid Params"}` после успешно прочитанных страниц.

## Схема данных

Таблицы создаются из [init/init.sql](init/init.sql).

### Книги: `potter.books`

| Поле API | Тип JSON | Поле таблицы | Тип ClickHouse |
|---|---|---|---|
| `number` | integer | `number` | `UInt16` |
| `title` | string | `title` | `String` |
| `originalTitle` | string | `original_title` | `String` |
| `releaseDate` | string | `release_date` | `String` |
| `description` | string | `description` | `String` |
| `pages` | integer | `pages` | `UInt16` |
| `cover` | string | `cover_url` | `String` |

### Персонажи: `potter.characters`

| Поле API | Тип JSON | Поле таблицы | Тип ClickHouse |
|---|---|---|---|
| `fullName` | string | `full_name` | `String` |
| `nickname` | string | `nickname` | `String` |
| `hogwartsHouse` | string | `hogwarts_house` | `String` |
| `interpretedBy` | string | `interpreted_by` | `String` |
| `children` | array of strings | `children` | `Array(String)` |
| `image` | string | `image` | `String` |
| `birthdate` | string | `birthdate` | `String` |

### Заклинания: `potter.spells`

| Поле API | Тип JSON | Поле таблицы | Тип ClickHouse |
|---|---|---|---|
| `spell` | string | `spell` | `String` |
| `use` | string | `use` | `String` |

### Факультеты: `potter.houses`

| Поле API | Тип JSON | Поле таблицы | Тип ClickHouse |
|---|---|---|---|
| `house` | string | `house` | `String` |
| `emoji` | string | `emoji` | `String` |
| `founder` | string | `founder` | `String` |
| `colors` | array of strings | `colors` | `Array(String)` |
| `animal` | string | `animal` | `String` |

## Запуск с нуля

Нужен запущенный Docker и Docker Compose v2.
Команды выполняются из корня проекта, где находится `docker-compose.yml`.
Локальный Python и виртуальное окружение для запуска не нужны.

1. Создайте `.env` из [.env.example](.env.example), если его ещё нет.

2. Соберите образы и запустите сервисы:

   ```sh
   docker compose up -d --build --wait
   ```
3. Запустите DAG. Формат запуска не принципиален, например, визуально через веб-интерфейс

4. После успешного выполнения DAG создайте подключение, набор данных и дашборд Superset:

   ```sh
   docker compose exec superset python /app/potter/setup_bi.py
   ```

### Параметры `.env`

Docker Compose читает `.env` и передаёт настройки контейнерам.
Python-код отдельно этот файл не загружает.

| Параметр | Зачем нужен                                                                                                                                                              |
|---|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `CLICKHOUSE_USER` | Пользователь ClickHouse.                                                                                                                                                 |
| `CLICKHOUSE_PASSWORD` | Пароль пользователя ClickHouse.                                                                                                                                          |
| `POTTER_API_BASE_URL` | Адрес API с языком: `https://potterapi.onrender.com/en`.                                                                                                                 |
| `API_PAGE_SIZE` | Число записей на странице API, параметр `max`. В примере — `10`.                                                                                                         |
| `API_TIMEOUT` | Таймаут подключения и чтения ответа API в секундах. В примере — `30`                                            |
| `AIRFLOW_DB_PASSWORD` | Пароль технического пользователя `airflow` в PostgreSQL `airflow-db`, где хранятся метаданные Airflow.                                             |
| `AIRFLOW_ADMIN_USER` | Логин администратора Airflow, создаваемого при инициализации.                                                                                            |
| `AIRFLOW_ADMIN_PASSWORD` | Пароль администратора Airflow при создании пользователя; нужен для входа в веб-интерфейс.                                                                                |
| `AIRFLOW_WEBSERVER_SECRET` | Секретный ключ Airflow для подписи веб-сессий.                                             |
| `AIRFLOW_PORT` | Порт Airflow: `18080` в примере.                                                                                             |
| `SUPERSET_PORT` | Порт Superset: `13000` в примере.                                                                                      |
| `SUPERSET_DB_PASSWORD` | Пароль технического пользователя `superset` в PostgreSQL `superset-db`.                      |
| `SUPERSET_ADMIN_USERNAME` | Логин администратора Superset.                                                                       |
| `SUPERSET_ADMIN_PASSWORD` | Пароль администратора Superset.                                          |
| `SUPERSET_SECRET_KEY` | Секретный ключ Superset для подписи сессий. |

### Адреса сервисов

| Сервис | Адрес | Учётные данные из `.env` |
|---|---|---|
| Airflow | [localhost:18080](http://localhost:18080) | `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` |
| Superset | [localhost:13000](http://localhost:13000) | `SUPERSET_ADMIN_USERNAME` / `SUPERSET_ADMIN_PASSWORD` |
| Дашборд | [PotterAPI — персонажи и факультеты](http://localhost:13000/superset/dashboard/potter-houses/) | `SUPERSET_ADMIN_USERNAME` / `SUPERSET_ADMIN_PASSWORD` |
| ClickHouse | [localhost:8123](http://localhost:8123) — HTTP API, не дашборд | `CLICKHOUSE_USER` / `CLICKHOUSE_PASSWORD` |

## Airflow

| Задача | Что делает |
|---|---|
| `extract` | Получает все страницы четырёх разделов API и сохраняет RAW JSON. |
| `check_input` | Проверяет непустые данные, ключи, название книги и диапазоны `number`/`pages`. |
| `transform_and_load` | Переименовывает поля, удаляет `index`, подготавливает данные и полностью перезагружает таблицы `potter.*`. |
| `check_result` | Сверяет число строк, уникальность ключей и значения таблиц с подготовленными входными данными. |
| `build_mart` | Создаёт или обновляет две SQL-витрины из `sql/marts.sql`. |
| `check_mart` | Проверяет ключи, обязательные поля, JOIN, годы рождения и агрегаты независимым расчётом из ODS. |

Запуск ручной, расписания нет.

### Слои данных

| Слой | Содержимое и гранулярность | Ключ и обновление |
|---|---|---|
| RAW | `/opt/airflow/batches/run_<id>.json`: объект с четырьмя массивами записей API | Внутренний числовой ID запуска Airflow; отдельный файл на каждый запуск |
| ODS | `potter.books`, `potter.characters`, `potter.spells`, `potter.houses`; одна строка — одна сущность | `number`, `full_name`, `spell`, `house`; полная перезагрузка `TRUNCATE + INSERT` |
| DM: детальная витрина | `dm.character_detail`; одна строка — персонаж с атрибутами факультета | `full_name`; обычное SQL-представление над ODS |
| DM: агрегат | `dm.house_summary`; одна строка — факультет с персонажами | `house`; обычное SQL-представление над детальной витриной |

RAW и логи хранятся в Docker volumes `airflow_batches` и `airflow_logs`,

## Витрины данных

Витрины помогают сравнить факультеты по количеству и доле персонажей, среднему году рождения
и заполненности сведений об актёрах. 

Преобразования находятся в [sql/marts.sql](sql/marts.sql).
`dm.character_detail` объединяет `potter.characters` и `potter.houses`,
а `dm.house_summary` группирует результат по факультету, основателю и животному-символу.

## Дашборд Apache Superset

Дашборд содержит четыре основных показателя, столбчатую диаграмму количества
персонажей по факультетам и сравнительную таблицу.

| Показатель | Расчёт в Superset |
|---|---|
| Персонажи, чел. | `SUM(characters_count)` |
| Доля справочника, % | `100.0 * SUM(characters_count) / nullIf(MAX(total_characters), 0)` |
| Средний год рождения | `intDiv(SUM(birth_year_sum), nullIf(SUM(characters_with_birth_year), 0))` |
| Указан актёр, % | `100.0 * SUM(characters_with_actor) / nullIf(SUM(characters_count), 0)` |


## Скриншоты работы

Запуск сервиса
![service_start.jpg](image/service_start.jpg)

Выполнение задач airflow
![airflow_task.jpg](image/airflow_task.jpg)

Создание дашборда
![create_dashboard.jpg](image/create_dashboard.jpg)

Дашборд
![dashboard.jpg](image/dashboard.jpg)
