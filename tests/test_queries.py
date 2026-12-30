
from datetime import date

import duckdb
import pytest

from src import queries as q


# ==========================================
# 1. DATASET SINTETIS UNTUK TESTING
# ==========================================

@pytest.fixture
def con():

    connection = duckdb.connect()

    connection.execute("""
        CREATE TABLE accidents AS

        SELECT
            accident_id,
            start_time,

            YEAR(start_time) AS year,
            HOUR(start_time) AS hour,
            ISODOW(start_time) AS day_of_week,

            state,
            city,
            severity,
            weather_condition,
            day_night,

            CAST(duration_min AS DOUBLE)
                AS duration_min,

            CAST(start_lat AS DOUBLE)
                AS start_lat,

            CAST(start_lng AS DOUBLE)
                AS start_lng,

            CAST(visibility_mi AS DOUBLE)
                AS visibility_mi,

            CASE
                WHEN severity >= 3 THEN 1
                ELSE 0
            END AS high_severity

        FROM (

            VALUES

            (
                'A-1',
                TIMESTAMP '2019-12-31 23:00:00',
                'CA', 'Los Angeles', 2,
                'Clear', 'Night',
                30.0, 34.051, -118.241, 10.0
            ),

            (
                'A-2',
                TIMESTAMP '2020-01-01 08:00:00',
                'CA', 'Los Angeles', 3,
                'Rain', 'Day',
                60.0, 34.052, -118.242, 2.0
            ),

            (
                'A-3',
                TIMESTAMP '2020-01-02 08:00:00',
                'TX', 'Austin', 4,
                'Rain', 'Day',
                90.0, 30.267, -97.743, 1.0
            ),

            (
                'A-4',
                TIMESTAMP '2020-02-03 17:00:00',
                'TX', 'Austin', 1,
                'Clear', 'Day',
                NULL, 30.269, -97.741, 10.0
            ),

            (
                'A-5',
                TIMESTAMP '2020-03-01 17:00:00',
                'CA', 'San Francisco', 2,
                'Clear', 'Night',
                20.0, 37.770, -122.420, 8.0
            ),

            (
                'A-6',
                TIMESTAMP '2021-01-04 06:00:00',
                'NY', 'New York', 3,
                'Snow', 'Night',
                40.0, 40.7128, -74.006, NULL
            ),

            (
                'A-7',
                TIMESTAMP '2021-01-05 06:00:00',
                'NY', 'Unknown', 2,
                'Unknown', 'Unknown',
                70.0, NULL, NULL, NULL
            ),

            (
                'A-8',
                TIMESTAMP '2021-02-01 08:00:00',
                'CA', 'Los Angeles', 2,
                'Clear', 'Day',
                10.0, 34.053, -118.243, 12.0
            )

        ) AS v (
            accident_id,
            start_time,
            state,
            city,
            severity,
            weather_condition,
            day_night,
            duration_min,
            start_lat,
            start_lng,
            visibility_mi
        )
    """)

    try:
        yield connection

    finally:
        connection.close()


# ==========================================
# TEST 1 - KPI DASHBOARD
# ==========================================

def test_query_kpis(con):

    result = q.query_kpis(con)

    assert result["total_accidents"] == 8

    assert result["high_severity_accidents"] == 3

    assert result["high_severity_pct"] == pytest.approx(
        37.5
    )

    assert result["avg_duration_min"] == pytest.approx(
        45.71
    )

    assert result["total_states"] == 3

    assert result["top_state"] == "CA"


# ==========================================
# TEST 2 - KOMBINASI FILTER
# ==========================================

def test_multiple_filters(con):

    filters = q.Filters(

        year_min=2020,
        year_max=2020,

        states=("CA", "TX"),

        severities=(3, 4),

        weather_conditions=("Rain",),

        day_nights=("Day",)

    )

    result = q.query_kpis(con, filters)

    assert result["total_accidents"] == 2

    assert result["high_severity_accidents"] == 2

    assert result["high_severity_pct"] == 100

    assert result["avg_duration_min"] == 75


# ==========================================
# TEST 3 - HASIL FILTER KOSONG
# ==========================================

def test_empty_filter_result(con):

    filters = q.Filters(
        states=("ZZ",)
    )

    result = q.query_kpis(con, filters)

    assert result["total_accidents"] == 0

    assert result["high_severity_accidents"] == 0

    assert result["high_severity_pct"] == 0

    assert result["avg_duration_min"] is None

    assert result["top_state"] is None

    assert q.query_severity(
        con, filters
    ).is_empty()

    assert q.query_monthly(
        con, filters
    ).is_empty()


# ==========================================
# TEST 4 - PARAMETERIZED QUERY
# ==========================================

def test_parameterized_query(con):

    filters = q.Filters(
        states=("CA' OR 1=1 --",)
    )

    result = q.query_kpis(con, filters)

    assert result["total_accidents"] == 0

    # Pastikan data asli tetap tersedia
    original = q.query_kpis(con)

    assert original["total_accidents"] == 8


# ==========================================
# TEST 5 - VALIDASI RENTANG TAHUN
# ==========================================

def test_invalid_year_range(con):

    filters = q.Filters(

        year_min=2022,
        year_max=2020

    )

    with pytest.raises(ValueError):

        q.query_kpis(con, filters)


# ==========================================
# TEST 6 - OPSI FILTER DASHBOARD
# ==========================================

def test_filter_options(con):

    options = q.get_filter_options(con)

    assert options["years"] == [
        2019, 2020, 2021
    ]

    assert options["states"] == [
        "CA", "NY", "TX"
    ]

    assert options["severities"] == [
        1, 2, 3, 4
    ]

    assert options["weather_conditions"] == [
        "Clear", "Rain", "Snow", "Unknown"
    ]

    assert options["day_nights"] == [
        "Day", "Night", "Unknown"
    ]


# ==========================================
# TEST 7 - TREN TAHUNAN
# ==========================================

def test_query_yearly(con):

    result = q.query_yearly(con)

    assert result["year"].to_list() == [
        2019, 2020, 2021
    ]

    assert result["total_accidents"].to_list() == [
        1, 4, 3
    ]

    assert result["total_accidents"].sum() == 8


# ==========================================
# TEST 8 - TREN BULANAN DAN MOVING AVERAGE
# ==========================================

def test_query_monthly(con):

    result = q.query_monthly(con)

    assert result.height == 6

    assert result["total_accidents"].sum() == 8

    assert result["month"].is_sorted()

    assert result["month"][0] == date(
        2019, 12, 1
    )

    assert "moving_avg_3m" in result.columns

    assert result["moving_avg_3m"][2] == pytest.approx(
        1.33
    )


# ==========================================
# TEST 9 - DISTRIBUSI JAM DAN HARI
# ==========================================

def test_hourly_and_weekday(con):

    hourly = q.query_hourly(con)

    assert hourly["hour"].to_list() == [
        6, 8, 17, 23
    ]

    assert hourly["total_accidents"].to_list() == [
        2, 3, 2, 1
    ]

    weekday = q.query_weekday(con)

    assert weekday["total_accidents"].sum() == 8

    assert weekday["day_of_week"].is_sorted()

    days = {
        row["day_name"]: row["total_accidents"]
        for row in weekday.to_dicts()
    }

    assert days["Monday"] == 3


# ==========================================
# TEST 10 - DISTRIBUSI SEVERITY
# ==========================================

def test_query_severity(con):

    result = q.query_severity(con)

    assert result["severity"].to_list() == [
        1, 2, 3, 4
    ]

    assert result["total_accidents"].to_list() == [
        1, 4, 2, 1
    ]

    assert result["total_accidents"].sum() == 8

    assert result["percentage"].sum() == pytest.approx(
        100.0
    )


# ==========================================
# TEST 11 - TOP STATES DAN TOP CITIES
# ==========================================

def test_top_states_and_cities(con):

    states = q.query_top_states(
        con,
        limit=2
    )

    assert states.height == 2

    assert states["state"][0] == "CA"

    assert states["total_accidents"][0] == 4

    cities = q.query_top_cities(
        con,
        limit=10
    )

    assert cities["city"][0] == "Los Angeles"

    assert cities["total_accidents"][0] == 3

    assert "Unknown" not in cities["city"].to_list()


# ==========================================
# TEST 12 - ANALISIS CUACA
# ==========================================

def test_query_weather(con):

    result = q.query_weather(
        con,
        limit=1
    )

    assert result["weather_condition"].unique().to_list() == [
        "Clear"
    ]

    assert result["total_accidents"].sum() == 4

    filters = q.Filters(
        weather_conditions=("Rain",)
    )

    rain = q.query_weather(
        con,
        filters
    )

    assert rain["total_accidents"].sum() == 2

    assert rain["severity"].to_list() == [
        3, 4
    ]


# ==========================================
# TEST 13 - ANALISIS SIANG DAN MALAM
# ==========================================

def test_query_day_night(con):

    result = q.query_day_night(con)

    counts = {

        row["day_night"]: row["total_accidents"]

        for row in result.to_dicts()

    }

    assert counts["Day"] == 4

    assert counts["Night"] == 3

    assert counts["Unknown"] == 1

    assert result["total_accidents"].sum() == 8


# ==========================================
# TEST 14 - PETA KEPADATAN
# ==========================================

def test_query_map_density(con):

    result = q.query_map_density(

        con,

        limit=10,

        min_events=2

    )

    assert result.height == 2

    assert result["total_accidents"].to_list() == [
        3, 2
    ]

    assert result["lat"][0] == pytest.approx(
        34.1
    )

    assert result["lon"][0] == pytest.approx(
        -118.2
    )

    assert result["lat"].null_count() == 0

    assert result["lon"].null_count() == 0


# ==========================================
# TEST 15 - ANALISIS JARAK PANDANG
# ==========================================

def test_query_visibility(con):

    result = q.query_visibility(con)

    rows = {

        row["severity"]: row

        for row in result.to_dicts()

    }

    severity_2 = rows[2]

    assert severity_2["total_accidents"] == 3

    assert severity_2["minimum"] == 8

    assert severity_2["maximum"] == 12

    assert (
        severity_2["q1"]
        <= severity_2["median"]
        <= severity_2["q3"]
    )


# ==========================================
# TEST 16 - VALIDASI LIMIT
# ==========================================

def test_invalid_limits(con):

    with pytest.raises(ValueError):

        q.query_top_states(
            con,
            limit=0
        )

    with pytest.raises(ValueError):

        q.query_map_density(
            con,
            limit=6000
        )

    with pytest.raises(ValueError):

        q.query_map_density(
            con,
            min_events=0
        )


# ==========================================
# TEST 17 - MEMBACA PARTITIONED PARQUET LOKAL
# ==========================================

def test_connect_local_parquet(con, tmp_path):

    output_dir = tmp_path / "parquet"

    safe_path = output_dir.as_posix().replace(
        "'", "''"
    )

    con.execute(f"""
        COPY accidents

        TO '{safe_path}'

        (
            FORMAT PARQUET,
            PARTITION_BY (year),
            COMPRESSION ZSTD
        )
    """)

    parquet_path = (
        output_dir
        / "year=*"
        / "*.parquet"
    ).as_posix()

    parquet_con = q.connect_dataset(
        parquet_path
    )

    try:

        result = q.query_kpis(
            parquet_con
        )

        assert result["total_accidents"] == 8

        yearly = q.query_yearly(
            parquet_con
        )

        assert yearly["year"].to_list() == [
            2019, 2020, 2021
        ]

        assert yearly["total_accidents"].sum() == 8

    finally:

        parquet_con.close()
