
from pathlib import Path
import tempfile
import shutil
import time

import duckdb
import polars as pl


# ==========================================
# 1. KONFIGURASI PATH
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

DATA_PATH = ROOT / "data" / "raw" / "US_Accidents_March23.csv"

PROCESSED_DIR = ROOT / "data" / "processed"

DB_PATH = PROCESSED_DIR / "us_accidents.duckdb"

PARQUET_DIR = PROCESSED_DIR / "parquet"

if not DB_PATH.exists():
    raise FileNotFoundError(
        f"Database hasil cleaning tidak ditemukan: {DB_PATH}"
    )

if PARQUET_DIR.exists():
    raise FileExistsError(
        f"Folder output sudah ada: {PARQUET_DIR}. "
        "Pindahkan atau rename folder tersebut sebelum export ulang."
    )

start_process = time.perf_counter()

print("========================================")
print("US ACCIDENTS - EXPORT PARQUET")
print("========================================")
print(f"Database : {DB_PATH}")
print(f"Output   : {PARQUET_DIR}")


# ==========================================
# 2. MEMBUAT FOLDER SEMENTARA
# ==========================================

TEMP_DIR = Path(
    tempfile.mkdtemp(
        prefix="parquet_tmp_",
        dir=PROCESSED_DIR
    )
)

pl.Config.set_tbl_rows(-1)

con = None

try:

    # ==========================================
    # 3. KONEKSI DUCKDB
    # ==========================================

    con = duckdb.connect(
        str(DB_PATH),
        read_only=True
    )

    con.execute("SET memory_limit = '3GB'")
    con.execute("SET threads = 2")
    con.execute("SET preserve_insertion_order = false")


    # ==========================================
    # 4. MEMERIKSA DATA SUMBER
    # ==========================================

    print("\n[1/5] Memeriksa data hasil cleaning...")

    source_counts = dict(
        con.execute("""
            SELECT
                year,
                COUNT(*) AS total_rows
            FROM accidents_clean
            GROUP BY year
            ORDER BY year
        """).fetchall()
    )

    total_before = sum(source_counts.values())

    if total_before == 0:
        raise ValueError("Tabel accidents_clean kosong.")

    if None in source_counts:
        raise ValueError("Terdapat data dengan year NULL.")

    print(f"Jumlah data sumber : {total_before:,}")
    print(f"Jumlah tahun       : {len(source_counts)}")


    # ==========================================
    # 5. EXPORT PARQUET PARTITIONED BY YEAR
    # ==========================================

    print("\n[2/5] Mengekspor data ke Parquet...")

    output_path = TEMP_DIR.as_posix().replace("'", "''")

    con.execute(f"""
        COPY (
            SELECT *
            FROM accidents_clean
        )
        TO '{output_path}'
        (
            FORMAT PARQUET,
            PARTITION_BY (year),
            COMPRESSION ZSTD,
            ROW_GROUP_SIZE 100000
        )
    """)

    print("Export Parquet berhasil.")


    # ==========================================
    # 6. VALIDASI JUMLAH DATA PARQUET
    # ==========================================

    print("\n[3/5] Memvalidasi file Parquet...")

    parquet_glob = (
        TEMP_DIR.as_posix() + "/year=*/*.parquet"
    )

    parquet_counts = dict(
        con.execute("""
            SELECT
                year,
                COUNT(*) AS total_rows

            FROM read_parquet(
                ?,
                hive_partitioning = true
            )

            GROUP BY year
            ORDER BY year

        """, [parquet_glob]).fetchall()
    )

    total_after = sum(parquet_counts.values())

    validation_rows = []

    all_years = sorted(
        set(source_counts) | set(parquet_counts)
    )

    for year in all_years:

        before = source_counts.get(year, 0)
        after = parquet_counts.get(year, 0)

        validation_rows.append({
            "year": year,
            "duckdb": before,
            "parquet": after,
            "selisih": before - after
        })

    validation = pl.DataFrame(validation_rows)

    print(validation)

    if source_counts != parquet_counts:
        raise ValueError(
            "Jumlah data per tahun tidak sesuai "
            "antara DuckDB dan Parquet."
        )

    print(f"\nData sebelum export : {total_before:,}")
    print(f"Data sesudah export : {total_after:,}")
    print(f"Selisih             : {total_before - total_after:,}")
    print("Status validasi     : LULUS")


    # ==========================================
    # 7. PREVIEW DATA PARQUET
    # ==========================================

    print("\n[4/5] Membaca contoh data Parquet...")

    result = con.execute("""
        SELECT
            accident_id,
            severity,
            year,
            state,
            city,
            weather_condition,
            high_severity

        FROM read_parquet(
            ?,
            hive_partitioning = true
        )

        LIMIT 5

    """, [parquet_glob])

    columns = [col[0] for col in result.description]
    rows = result.fetchall()

    preview = pl.DataFrame(
        rows,
        schema=columns,
        orient="row"
    )

    print(preview)


    # ==========================================
    # 8. MENYIMPAN HASIL EXPORT FINAL
    # ==========================================

    con.close()
    con = None

    TEMP_DIR.rename(PARQUET_DIR)

except Exception:

    # Tutup koneksi sebelum membersihkan file sementara
    if con is not None:
        con.close()
        con = None

    shutil.rmtree(
        TEMP_DIR,
        ignore_errors=True
    )

    raise

finally:

    if con is not None:
        con.close()


# ==========================================
# 9. INFORMASI UKURAN FILE
# ==========================================

print("\n[5/5] Menghitung ukuran file Parquet...")

parquet_files = sorted(
    PARQUET_DIR.rglob("*.parquet")
)

total_size = sum(
    file.stat().st_size
    for file in parquet_files
)

print("\n=== DAFTAR FILE PARQUET ===")

for file in parquet_files:

    size_mb = file.stat().st_size / 1024**2

    print(
        f"{file.relative_to(PARQUET_DIR)}"
        f" | {size_mb:.2f} MiB"
    )

print(f"\nJumlah file Parquet : {len(parquet_files)}")
print(f"Total ukuran        : {total_size / 1024**2:.2f} MiB")


# Perbandingan ukuran dengan CSV mentah
if DATA_PATH.exists():

    raw_size = DATA_PATH.stat().st_size

    reduction = (
        1 - total_size / raw_size
    ) * 100

    print("\n=== PERBANDINGAN UKURAN ===")

    print(f"CSV mentah : {raw_size / 1024**2:.2f} MiB")
    print(f"Parquet    : {total_size / 1024**2:.2f} MiB")
    print(f"Pengurangan ukuran : {reduction:.2f}%")


elapsed = time.perf_counter() - start_process

print("\n========================================")
print("EXPORT PARQUET SELESAI!")
print("========================================")
print(f"Output : {PARQUET_DIR}")
print(f"Waktu  : {elapsed:.2f} detik")
