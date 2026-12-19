CREATE DATABASE IF NOT EXISTS dm;

CREATE OR REPLACE VIEW dm.character_detail AS
SELECT
    trim(characters.full_name) AS full_name,
    if(houses.house = '', 'Unknown', houses.house) AS house,
    if(houses.house = '', 'Unknown', houses.founder) AS founder,
    if(houses.house = '', 'Unknown', houses.animal) AS animal,
    if(trim(characters.interpreted_by) = '', 0, 1) AS has_actor,
    nullIf(toUInt16OrNull(extract(trim(characters.birthdate), '[0-9]{4}$')), 0) AS birth_year
FROM potter.characters AS characters
LEFT JOIN potter.houses AS houses
    ON trim(characters.hogwarts_house) = houses.house
WHERE trim(characters.full_name) != ''
SETTINGS join_use_nulls = 0;

CREATE OR REPLACE VIEW dm.house_summary AS
SELECT
    house,
    founder,
    animal,
    count() AS characters_count,
    sum(has_actor) AS characters_with_actor,
    count(birth_year) AS characters_with_birth_year,
    sum(ifNull(birth_year, 0)) AS birth_year_sum,
    (SELECT count() FROM dm.character_detail) AS total_characters
FROM dm.character_detail
GROUP BY house, founder, animal;
