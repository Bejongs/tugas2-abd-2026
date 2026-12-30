
from pathlib import Path

import duckdb
import polars as pl


# 1. Menentukan lokasi dataset
ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "raw" / "US_Accidents_March23.csv"

if not DATA_PATH.exists():
    raise FileNotFoundError(
        f"Dataset tidak ditemukan: {DATA_PATH}"
    )

print("Dataset:", DATA_PATH.name)
print(f"Ukuran: {DATA_PATH.stat().st_size / 1024**3:.2f} GB")


# 2. Membuat koneksi DuckDB
con = duckdb.connect()

con.execute("SET memory_limit = '3GB'")
con.execute("SET threads = 2")

con.read_csv(
    str(DATA_PATH),
    all_varchar=True
).create_view("accidents")

pl.Config.set_tbl_rows(-1)


# 3. Memeriksa jumlah baris dan kolom
total_rows = con.execute("""
    SELECT COUNT(*) FROM accidents
""").fetchone()[0]

columns = con.execute("""
    DESCRIBE accidents
""").fetchall()

print("\n=== INFORMASI DATASET ===")
print(f"Jumlah baris: {total_rows:,}")
print(f"Jumlah kolom: {len(columns)}")


# 4. Memeriksa perkiraan tipe data asli
schema = pl.from_arrow(
    con.execute("""
        DESCRIBE SELECT *
        FROM read_csv_auto(?)
    """, [str(DATA_PATH)]).to_arrow_table()
)

print("\n=== SKEMA DATASET ===")
print(schema.select("column_name", "column_type"))


# 5. Memeriksa missing values
expressions = []

for column in columns:
    name = column[0].replace('"', '""')

    expressions.append(
        f"""
        COUNT(*) FILTER (
            WHERE "{name}" IS NULL
            OR TRIM("{name}") = ''
        )
        """
    )

missing_counts = con.execute(
    f"SELECT {', '.join(expressions)} FROM accidents"
).fetchone()

missing = pl.DataFrame({
    "kolom": [column[0] for column in columns],
    "missing": list(missing_counts)
}).with_columns(
    (pl.col("missing") / total_rows * 100)
    .round(2)
    .alias("persentase")
).sort(
    "missing",
    descending=True
)

print("\n=== MISSING VALUES ===")
print(missing)


# 6. Memeriksa duplikat berdasarkan ID
duplicates = con.execute("""
    SELECT COUNT(ID) - COUNT(DISTINCT ID)
    FROM accidents
""").fetchone()[0]

print("\n=== DUPLIKAT ID ===")
print(f"Jumlah duplikat: {duplicates:,}")


# 7. Distribusi tingkat keparahan
severity = pl.from_arrow(
    con.execute("""
        SELECT
            Severity,
            COUNT(*) AS jumlah,
            ROUND(
                COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (),
                2
            ) AS persentase
        FROM accidents
        GROUP BY Severity
        ORDER BY Severity
    """).to_arrow_table()
)

print("\n=== DISTRIBUSI SEVERITY ===")
print(severity)


# 8. Memeriksa rentang waktu
date_range = pl.from_arrow(
    con.execute("""
        SELECT
            MIN(TRY_CAST(Start_Time AS TIMESTAMP))
                AS tanggal_awal,
            MAX(TRY_CAST(Start_Time AS TIMESTAMP))
                AS tanggal_akhir
        FROM accidents
    """).to_arrow_table()
)

print("\n=== RENTANG WAKTU ===")
print(date_range)


# 9. Menutup koneksi
con.close()

print("\n========================================")
print("DATA PROFILING SELESAI!")
print("========================================")
