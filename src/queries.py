
from dataclasses import dataclass
from pathlib import Path

import duckdb
import polars as pl


# ==========================================
# 1. KONFIGURASI DATASET
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

HF_PARQUET_PATH = (
    "hf://datasets/Bejongs/us-accidents-cleaned/"
    "data/year=*/*.parquet"
)

LOCAL_PARQUET_PATH = (
    ROOT / "data" / "processed" / "parquet"
    / "year=*" / "*.parquet"
).as_posix()


# ==========================================
# 2. KONFIGURASI FILTER DASHBOARD
# ==========================================

@dataclass(frozen=True)
class Filters:

    year_min: int | None = None
    year_max: int | None = None

    states: tuple[str, ...] = ()
    severities: tuple[int, ...] = ()
    weather_conditions: tuple[str, ...] = ()
    day_nights: tuple[str, ...] = ()


# ==========================================
# 3. KONEKSI DATASET
# ==========================================

def connect_dataset(
    source: str = HF_PARQUET_PATH
) -> duckdb.DuckDBPyConnection:

    con = duckdb.connect()

    try:

        con.execute("SET memory_limit = '3GB'")
        con.execute("SET threads = 2")
        con.execute("SET preserve_insertion_order = false")

        source = str(source).replace("\\", "/")

        # Extension untuk akses Hugging Face
        if source.startswith("hf://"):

            con.execute("INSTALL httpfs")
            con.execute("LOAD httpfs")

        # Membuat view tanpa memuat seluruh data
        safe_path = source.replace("'", "''")

        con.execute(f"""
            CREATE VIEW accidents AS

            SELECT *
            FROM read_parquet(
                '{safe_path}',
                hive_partitioning = true
            )
        """)

        return con

    except Exception:

        con.close()
        raise


# ==========================================
# 4. HELPER DUCKDB KE POLARS
# ==========================================

def _execute_to_polars(con, sql, params=None):

    result = con.execute(
        sql,
        params if params is not None else []
    )

    columns = [
        col[0]
        for col in result.description
    ]

    rows = result.fetchall()

    return pl.DataFrame(
        rows,
        schema=columns,
        orient="row"
    )


# ==========================================
# 5. PARAMETERIZED SQL FILTER
# ==========================================

def _build_where(filters=None):

    if filters is None:
        filters = Filters()

    conditions = ["1 = 1"]
    params = []

    if (
        filters.year_min is not None
        and filters.year_max is not None
        and filters.year_min > filters.year_max
    ):
        raise ValueError(
            "Tahun awal tidak boleh melebihi tahun akhir."
        )

    if filters.year_min is not None:

        conditions.append("year >= ?")
        params.append(filters.year_min)

    if filters.year_max is not None:

        conditions.append("year <= ?")
        params.append(filters.year_max)

    filter_columns = {
        "state": filters.states,
        "severity": filters.severities,
        "weather_condition": filters.weather_conditions,
        "day_night": filters.day_nights
    }

    for column, values in filter_columns.items():

        if values:

            placeholders = ", ".join(
                ["?"] * len(values)
            )

            conditions.append(
                f"{column} IN ({placeholders})"
            )

            params.extend(values)

    where_clause = (
        "WHERE " + " AND ".join(conditions)
    )

    return where_clause, params


def _run_query(
    con,
    sql,
    filters=None,
    extra_params=()
):

    where_clause, params = _build_where(filters)

    final_sql = sql.format(
        where=where_clause
    )

    params.extend(extra_params)

    return _execute_to_polars(
        con,
        final_sql,
        params
    )


def _check_limit(limit, max_limit=100):

    if not isinstance(limit, int):
        raise ValueError("Limit harus berupa integer.")

    if not 1 <= limit <= max_limit:
        raise ValueError(
            f"Limit harus antara 1 dan {max_limit}."
        )


# ==========================================
# 6. MENGAMBIL OPSI FILTER
# ==========================================

def get_filter_options(con):

    cursor = con.execute("""
        SELECT

            LIST(DISTINCT year ORDER BY year)
                AS years,

            LIST(DISTINCT state ORDER BY state)
                AS states,

            LIST(DISTINCT severity ORDER BY severity)
                AS severities,

            LIST(
                DISTINCT weather_condition
                ORDER BY weather_condition
            ) AS weather_conditions,

            LIST(DISTINCT day_night ORDER BY day_night)
                AS day_nights

        FROM accidents
    """)

    columns = [
        col[0]
        for col in cursor.description
    ]

    result = cursor.fetchone()

    return {
        column: value if value is not None else []
        for column, value in zip(columns, result)
    }


# ==========================================
# 7. QUERY KPI DASHBOARD
# ==========================================

def query_kpis(con, filters=None):

    result = _run_query(
        con,
        """
        WITH filtered AS (

            SELECT
                state,
                high_severity,
                duration_min

            FROM accidents

            {where}

        ),

        summary AS (

            SELECT

                COUNT(*) AS total_accidents,

                COALESCE(
                    SUM(high_severity), 0
                ) AS high_severity_accidents,

                COALESCE(
                    ROUND(AVG(high_severity) * 100, 2),
                    0
                ) AS high_severity_pct,

                ROUND(
                    AVG(duration_min),
                    2
                ) AS avg_duration_min,

                COUNT(DISTINCT state)
                    AS total_states

            FROM filtered

        ),

        top_state AS (

            SELECT state
            FROM filtered
            GROUP BY state
            ORDER BY COUNT(*) DESC, state
            LIMIT 1

        )

        SELECT

            summary.*,

            (
                SELECT state FROM top_state
            ) AS top_state

        FROM summary
        """,
        filters
    )

    return result.row(0, named=True)


# ==========================================
# 8. TREN KECELAKAAN PER TAHUN
# ==========================================

def query_yearly(con, filters=None):

    return _run_query(
        con,
        """
        SELECT
            year,
            COUNT(*) AS total_accidents,
            SUM(high_severity)
                AS high_severity_accidents

        FROM accidents

        {where}

        GROUP BY year
        ORDER BY year
        """,
        filters
    )


# ==========================================
# 9. TREN KECELAKAAN PER BULAN
# ==========================================

def query_monthly(con, filters=None):

    result = _run_query(
        con,
        """
        SELECT

            CAST(
                DATE_TRUNC('month', start_time)
                AS DATE
            ) AS month,

            COUNT(*) AS total_accidents,

            SUM(high_severity)
                AS high_severity_accidents

        FROM accidents

        {where}

        GROUP BY 1
        ORDER BY 1
        """,
        filters
    )

    # Moving average tiga periode bulanan
    return result.with_columns(

        pl.col("total_accidents")
        .cast(pl.Float64)
        .rolling_mean(window_size=3)
        .round(2)
        .alias("moving_avg_3m")

    )


# ==========================================
# 10. DISTRIBUSI KECELAKAAN PER JAM
# ==========================================

def query_hourly(con, filters=None):

    return _run_query(
        con,
        """
        SELECT
            hour,
            COUNT(*) AS total_accidents,
            SUM(high_severity)
                AS high_severity_accidents

        FROM accidents

        {where}

        GROUP BY hour
        ORDER BY hour
        """,
        filters
    )


# ==========================================
# 11. DISTRIBUSI KECELAKAAN PER HARI
# ==========================================

def query_weekday(con, filters=None):

    return _run_query(
        con,
        """
        SELECT
            day_of_week,

            CASE day_of_week
                WHEN 1 THEN 'Monday'
                WHEN 2 THEN 'Tuesday'
                WHEN 3 THEN 'Wednesday'
                WHEN 4 THEN 'Thursday'
                WHEN 5 THEN 'Friday'
                WHEN 6 THEN 'Saturday'
                WHEN 7 THEN 'Sunday'
            END AS day_name,

            COUNT(*) AS total_accidents

        FROM accidents

        {where}

        GROUP BY day_of_week
        ORDER BY day_of_week
        """,
        filters
    )


# ==========================================
# 12. DISTRIBUSI SEVERITY
# ==========================================

def query_severity(con, filters=None):

    return _run_query(
        con,
        """
        SELECT

            severity,

            COUNT(*) AS total_accidents,

            ROUND(
                COUNT(*) * 100.0
                / SUM(COUNT(*)) OVER (),
                2
            ) AS percentage

        FROM accidents

        {where}

        GROUP BY severity
        ORDER BY severity
        """,
        filters
    )


# ==========================================
# 13. TOP NEGARA BAGIAN
# ==========================================

def query_top_states(
    con,
    filters=None,
    limit=10
):

    _check_limit(limit)

    return _run_query(
        con,
        """
        SELECT

            state,

            COUNT(*) AS total_accidents,

            SUM(high_severity)
                AS high_severity_accidents,

            ROUND(
                AVG(high_severity) * 100,
                2
            ) AS high_severity_pct

        FROM accidents

        {where}

        GROUP BY state

        ORDER BY total_accidents DESC, state

        LIMIT ?
        """,
        filters,
        extra_params=(limit,)
    )


# ==========================================
# 14. TOP KOTA
# ==========================================

def query_top_cities(
    con,
    filters=None,
    limit=10
):

    _check_limit(limit)

    return _run_query(
        con,
        """
        SELECT

            state,
            city,

            COUNT(*) AS total_accidents,

            SUM(high_severity)
                AS high_severity_accidents

        FROM accidents

        {where}

        AND city <> 'Unknown'

        GROUP BY state, city

        ORDER BY total_accidents DESC, state, city

        LIMIT ?
        """,
        filters,
        extra_params=(limit,)
    )


# ==========================================
# 15. ANALISIS CUACA DAN SEVERITY
# ==========================================

def query_weather(
    con,
    filters=None,
    limit=10
):

    _check_limit(limit)

    return _run_query(
        con,
        """
        WITH breakdown AS (

            SELECT
                weather_condition,
                severity,
                COUNT(*) AS total_accidents

            FROM accidents

            {where}

            GROUP BY weather_condition, severity

        ),

        top_weather AS (

            SELECT weather_condition

            FROM breakdown

            GROUP BY weather_condition

            ORDER BY
                SUM(total_accidents) DESC,
                weather_condition

            LIMIT ?

        )

        SELECT *

        FROM breakdown

        WHERE weather_condition IN (
            SELECT weather_condition
            FROM top_weather
        )

        ORDER BY weather_condition, severity
        """,
        filters,
        extra_params=(limit,)
    )


# ==========================================
# 16. ANALISIS SIANG DAN MALAM
# ==========================================

def query_day_night(con, filters=None):

    return _run_query(
        con,
        """
        SELECT

            day_night,

            COUNT(*) AS total_accidents,

            SUM(high_severity)
                AS high_severity_accidents,

            ROUND(
                AVG(high_severity) * 100,
                2
            ) AS high_severity_pct

        FROM accidents

        {where}

        GROUP BY day_night

        ORDER BY total_accidents DESC
        """,
        filters
    )


# ==========================================
# 17. PETA KEPADATAN KECELAKAAN
# ==========================================

def query_map_density(
    con,
    filters=None,
    limit=2000,
    min_events=5
):

    _check_limit(limit, max_limit=5000)

    if min_events < 1:
        raise ValueError(
            "min_events minimal 1."
        )

    return _run_query(
        con,
        """
        SELECT

            ROUND(start_lat, 1) AS lat,
            ROUND(start_lng, 1) AS lon,

            COUNT(*) AS total_accidents,

            SUM(high_severity)
                AS high_severity_accidents

        FROM accidents

        {where}

        AND start_lat IS NOT NULL
        AND start_lng IS NOT NULL

        GROUP BY 1, 2

        HAVING COUNT(*) >= ?

        ORDER BY total_accidents DESC, lat, lon

        LIMIT ?
        """,
        filters,
        extra_params=(min_events, limit)
    )


# ==========================================
# 18. JARAK PANDANG DAN SEVERITY
# ==========================================

def query_visibility(con, filters=None):

    return _run_query(
        con,
        """
        SELECT

            severity,

            COUNT(*) AS total_accidents,

            ROUND(MIN(visibility_mi), 2)
                AS minimum,

            ROUND(
                APPROX_QUANTILE(visibility_mi, 0.25),
                2
            ) AS q1,

            ROUND(
                APPROX_QUANTILE(visibility_mi, 0.50),
                2
            ) AS median,

            ROUND(
                APPROX_QUANTILE(visibility_mi, 0.75),
                2
            ) AS q3,

            ROUND(MAX(visibility_mi), 2)
                AS maximum

        FROM accidents

        {where}

        AND visibility_mi IS NOT NULL

        GROUP BY severity
        ORDER BY severity
        """,
        filters
    )


# ==========================================
# 19. TEST KONEKSI MANUAL
# ==========================================

if __name__ == "__main__":

    con = connect_dataset()

    try:

        print("\n=== KPI DATASET ===")
        print(query_kpis(con))

        print("\n=== OPSI FILTER ===")
        options = get_filter_options(con)

        print("Tahun:", options["years"])
        print("Severity:", options["severities"])
        print("Jumlah state:", len(options["states"]))

        print("\n=== TOP 10 NEGARA BAGIAN ===")
        print(query_top_states(con))

        print("\n=== TREN TAHUNAN ===")
        print(query_yearly(con))

        print("\n=== QUERY DENGAN FILTER ===")

        filters = Filters(
            year_min=2020,
            year_max=2022,
            states=("CA", "TX")
        )

        print(query_kpis(con, filters))

        print("\nQUERY ENGINE BERHASIL!")

    finally:
        con.close()
