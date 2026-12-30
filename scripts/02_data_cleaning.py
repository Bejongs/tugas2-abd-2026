
from pathlib import Path
import time

import duckdb
import polars as pl


# ==========================================
# 1. KONFIGURASI PATH
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

DATA_PATH = ROOT / "data" / "raw" / "US_Accidents_March23.csv"

OUTPUT_DIR = ROOT / "data" / "processed"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = OUTPUT_DIR / "us_accidents.duckdb"

if not DATA_PATH.exists():
    raise FileNotFoundError(
        f"Dataset tidak ditemukan: {DATA_PATH}"
    )

start_process = time.perf_counter()

print("========================================")
print("US ACCIDENTS - DATA CLEANING")
print("========================================")
print(f"Dataset : {DATA_PATH.name}")
print(f"Output  : {DB_PATH}")


# ==========================================
# 2. KONEKSI DUCKDB
# ==========================================

con = duckdb.connect(str(DB_PATH))

con.execute("SET memory_limit = '3GB'")
con.execute("SET threads = 2")
con.execute("SET preserve_insertion_order = false")

pl.Config.set_tbl_rows(-1)


# Helper untuk mengubah hasil query
# berukuran kecil menjadi Polars DataFrame
def query_to_polars(sql):
    result = con.execute(sql)
    columns = [col[0] for col in result.description]
    rows = result.fetchall()

    return pl.DataFrame(
        rows,
        schema=columns,
        orient="row"
    )


try:

    # ==========================================
    # 3. MEMBACA DATASET MENTAH
    # ==========================================

    print("\n[1/6] Membaca dataset mentah...")

    csv_path = DATA_PATH.as_posix().replace("'", "''")

    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW accidents_raw AS
        SELECT *
        FROM read_csv_auto(
            '{csv_path}',
            all_varchar = true
        )
    """)

    # Jumlah data dan duplikat ID sebelum cleaning
    total_before, duplicates_before = con.execute("""
        SELECT
            COUNT(*),
            COUNT(NULLIF(TRIM(ID), ''))
            - COUNT(DISTINCT NULLIF(TRIM(ID), ''))
        FROM accidents_raw
    """).fetchone()

    print(f"Data awal     : {total_before:,}")
    print(f"Duplikat awal : {duplicates_before:,}")


    # ==========================================
    # 4. DATA CLEANING
    # ==========================================

    print("\n[2/6] Melakukan cleaning dan feature engineering...")

    # Deduplication hanya dijalankan jika diperlukan
    deduplicate = ""

    if duplicates_before > 0:
        deduplicate = """
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY accident_id
                ORDER BY start_time DESC,
                         end_time DESC NULLS LAST
            ) = 1
        """

    con.execute(f"""
        CREATE OR REPLACE TABLE accidents_clean AS

        WITH typed AS (

            SELECT

                -- Identitas dan target
                NULLIF(TRIM(ID), '') AS accident_id,

                CASE
                    WHEN TRIM(Severity) IN ('1', '2', '3', '4')
                    THEN CAST(Severity AS INTEGER)
                END AS severity,

                -- Waktu
                TRY_CAST(Start_Time AS TIMESTAMP)
                    AS start_time,

                TRY_CAST(End_Time AS TIMESTAMP)
                    AS end_time,

                -- Lokasi
                UPPER(NULLIF(TRIM(State), ''))
                    AS state,

                COALESCE(NULLIF(TRIM(City), ''), 'Unknown')
                    AS city,

                COALESCE(NULLIF(TRIM(County), ''), 'Unknown')
                    AS county,

                COALESCE(NULLIF(TRIM(Street), ''), 'Unknown')
                    AS street,

                TRY_CAST(Start_Lat AS DOUBLE)
                    AS start_lat,

                TRY_CAST(Start_Lng AS DOUBLE)
                    AS start_lng,

                TRY_CAST("Distance(mi)" AS DOUBLE)
                    AS distance_mi,

                -- Kondisi cuaca
                COALESCE(
                    NULLIF(TRIM(Weather_Condition), ''),
                    'Unknown'
                ) AS weather_condition,

                TRY_CAST("Temperature(F)" AS DOUBLE)
                    AS temperature_f,

                TRY_CAST("Humidity(%)" AS DOUBLE)
                    AS humidity_pct,

                TRY_CAST("Visibility(mi)" AS DOUBLE)
                    AS visibility_mi,

                TRY_CAST("Precipitation(in)" AS DOUBLE)
                    AS precipitation_in,

                TRY_CAST("Pressure(in)" AS DOUBLE)
                    AS pressure_in,

                TRY_CAST("Wind_Speed(mph)" AS DOUBLE)
                    AS wind_speed_mph,

                -- Kondisi jalan
                TRY_CAST(Crossing AS BOOLEAN)
                    AS crossing,

                TRY_CAST(Junction AS BOOLEAN)
                    AS junction,

                TRY_CAST(Traffic_Signal AS BOOLEAN)
                    AS traffic_signal,

                TRY_CAST(Stop AS BOOLEAN)
                    AS stop,

                TRY_CAST(Roundabout AS BOOLEAN)
                    AS roundabout,

                TRY_CAST(Bump AS BOOLEAN)
                    AS bump,

                -- Siang atau malam
                CASE
                    WHEN LOWER(TRIM(Sunrise_Sunset)) = 'day'
                        THEN 'Day'
                    WHEN LOWER(TRIM(Sunrise_Sunset)) = 'night'
                        THEN 'Night'
                    ELSE 'Unknown'
                END AS day_night

            FROM accidents_raw

        ),

        cleaned AS (

            SELECT

                accident_id,
                severity,
                start_time,

                CASE
                    WHEN end_time >= start_time
                    THEN end_time
                    ELSE NULL
                END AS end_time,

                state,
                city,
                county,
                street,

                -- Validasi koordinat
                CASE
                    WHEN start_lat BETWEEN -90 AND 90
                    AND start_lng BETWEEN -180 AND 180
                    THEN start_lat
                    ELSE NULL
                END AS start_lat,

                CASE
                    WHEN start_lat BETWEEN -90 AND 90
                    AND start_lng BETWEEN -180 AND 180
                    THEN start_lng
                    ELSE NULL
                END AS start_lng,

                CASE
                    WHEN ISFINITE(distance_mi)
                    AND distance_mi >= 0
                    THEN distance_mi
                END AS distance_mi,

                weather_condition,

                CASE
                    WHEN ISFINITE(temperature_f)
                    THEN temperature_f
                END AS temperature_f,

                CASE
                    WHEN humidity_pct BETWEEN 0 AND 100
                    THEN humidity_pct
                END AS humidity_pct,

                CASE
                    WHEN ISFINITE(visibility_mi)
                    AND visibility_mi >= 0
                    THEN visibility_mi
                END AS visibility_mi,

                CASE
                    WHEN ISFINITE(precipitation_in)
                    AND precipitation_in >= 0
                    THEN precipitation_in
                END AS precipitation_in,

                CASE
                    WHEN ISFINITE(pressure_in)
                    AND pressure_in > 0
                    THEN pressure_in
                END AS pressure_in,

                CASE
                    WHEN ISFINITE(wind_speed_mph)
                    AND wind_speed_mph >= 0
                    THEN wind_speed_mph
                END AS wind_speed_mph,

                crossing,
                junction,
                traffic_signal,
                stop,
                roundabout,
                bump,
                day_night

            FROM typed

            -- Validasi kolom utama
            WHERE accident_id IS NOT NULL
                AND severity BETWEEN 1 AND 4
                AND start_time IS NOT NULL
                AND state IS NOT NULL

        )

        SELECT

            *,

            -- Feature engineering waktu
            CAST(start_time AS DATE) AS accident_date,

            YEAR(start_time) AS year,

            MONTH(start_time) AS month,

            DAY(start_time) AS day,

            ISODOW(start_time) AS day_of_week,

            HOUR(start_time) AS hour,

            -- Durasi kecelakaan dalam menit
            CASE
                WHEN end_time IS NOT NULL
                THEN ROUND(
                    DATE_DIFF(
                        'second',
                        start_time,
                        end_time
                    ) / 60.0,
                    2
                )
                ELSE NULL
            END AS duration_min,

            -- Target klasifikasi
            CASE
                WHEN severity >= 3 THEN 1
                ELSE 0
            END AS high_severity

        FROM cleaned

        {deduplicate}

    """)

    print("Data cleaning berhasil.")


    # ==========================================
    # 5. VALIDASI DATA HASIL CLEANING
    # ==========================================

    print("\n[3/6] Memvalidasi data hasil cleaning...")

    validation = query_to_polars("""
        SELECT
            COUNT(*) AS total_rows,

            COUNT(*) - COUNT(DISTINCT accident_id)
                AS duplicate_ids,

            COUNT(*) FILTER (
                WHERE severity NOT BETWEEN 1 AND 4
                OR severity IS NULL
            ) AS invalid_severity,

            COUNT(*) FILTER (
                WHERE duration_min < 0
            ) AS negative_duration,

            COUNT(*) FILTER (
                WHERE start_time IS NULL
            ) AS missing_start_time,

            COUNT(*) FILTER (
                WHERE accident_id IS NULL
            ) AS missing_id

        FROM accidents_clean
    """)

    print(validation)

    stats = validation.row(0, named=True)
    total_after = stats["total_rows"]

    if total_after == 0:
        raise ValueError("Tidak ada data hasil cleaning.")

    if any([
        stats["duplicate_ids"] > 0,
        stats["invalid_severity"] > 0,
        stats["negative_duration"] > 0,
        stats["missing_start_time"] > 0,
        stats["missing_id"] > 0
    ]):
        raise ValueError("Validasi data cleaning gagal.")

    removed = total_before - total_after

    print("\n=== RINGKASAN CLEANING ===")
    print(f"Sebelum cleaning : {total_before:,}")
    print(f"Sesudah cleaning : {total_after:,}")
    print(f"Data terhapus    : {removed:,}")

    print(
        f"Data dipertahankan: "
        f"{total_after / total_before * 100:.2f}%"
    )

    print("Status validasi: LULUS")


    # ==========================================
    # 6. MISSING VALUES SETELAH CLEANING
    # ==========================================

    print("\n[4/6] Memeriksa missing values...")

    columns = con.execute("""
        DESCRIBE accidents_clean
    """).fetchall()

    expressions = []

    for col in columns:
        name = col[0].replace('"', '""')

        expressions.append(
            f'COUNT(*) FILTER (WHERE "{name}" IS NULL)'
        )

    missing_counts = con.execute(
        f"""
        SELECT {', '.join(expressions)}
        FROM accidents_clean
        """
    ).fetchone()

    missing = pl.DataFrame({
        "kolom": [col[0] for col in columns],
        "missing": list(missing_counts)
    }).with_columns(
        (pl.col("missing") / total_after * 100)
        .round(2)
        .alias("persentase")
    ).sort(
        "missing",
        descending=True
    )

    print(missing)


    # ==========================================
    # 7. DISTRIBUSI DATA PER TAHUN
    # ==========================================

    print("\n[5/6] Memeriksa distribusi per tahun...")

    yearly = query_to_polars("""
        SELECT
            year,
            COUNT(*) AS total_accidents,
            SUM(high_severity) AS high_severity_accidents

        FROM accidents_clean

        GROUP BY year
        ORDER BY year
    """)

    print(yearly)


    # ==========================================
    # 8. PREVIEW DATA
    # ==========================================

    print("\n[6/6] Menampilkan contoh data bersih...")

    preview = query_to_polars("""
        SELECT
            accident_id,
            severity,
            year,
            state,
            city,
            weather_condition,
            duration_min,
            high_severity

        FROM accidents_clean
        LIMIT 5
    """)

    print(preview)

    con.execute("CHECKPOINT")

finally:
    con.close()


# ==========================================
# 9. INFORMASI OUTPUT
# ==========================================

elapsed = time.perf_counter() - start_process

print("\n========================================")
print("DATA CLEANING SELESAI!")
print("========================================")
print(f"Database : {DB_PATH}")
print(f"Ukuran   : {DB_PATH.stat().st_size / 1024**2:.2f} MiB")
print(f"Waktu    : {elapsed:.2f} detik")
