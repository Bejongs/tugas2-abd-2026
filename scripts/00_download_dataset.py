
from pathlib import Path
import csv
import shutil
import subprocess
import sys
import tempfile
import time

import duckdb


# ==========================================
# 1. KONFIGURASI DATASET
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT / "data" / "raw"

DATASET_SLUG = "sobhanmoosavi/us-accidents"

FILE_NAME = "US_Accidents_March23.csv"

DATA_PATH = RAW_DIR / FILE_NAME

EXPECTED_ROWS = 7_728_394

EXPECTED_COLUMNS = 46

MIN_FILE_SIZE = 500_000_000

REQUIRED_COLUMNS = {

    "ID",
    "Severity",
    "Start_Time",
    "End_Time",
    "State",
    "City",
    "Start_Lat",
    "Start_Lng",
    "Weather_Condition"

}


# ==========================================
# 2. VALIDASI DATASET
# ==========================================

def validate_dataset(file_path):

    print("\nMemvalidasi dataset...")

    if not file_path.is_file():

        raise FileNotFoundError(
            f"File tidak ditemukan: {file_path}"
        )

    file_size = file_path.stat().st_size

    if file_size < MIN_FILE_SIZE:

        raise ValueError(
            "Ukuran dataset terlalu kecil. "
            "Kemungkinan file belum lengkap."
        )

    # Memeriksa header tanpa membaca
    # seluruh CSV ke memori

    with open(

        file_path,

        "r",

        encoding="utf-8-sig",

        newline=""

    ) as file:

        reader = csv.reader(file)

        header = next(reader, [])

    total_columns = len(header)

    if total_columns != EXPECTED_COLUMNS:

        raise ValueError(

            f"Jumlah kolom tidak sesuai. "
            f"Ditemukan {total_columns}, "
            f"seharusnya {EXPECTED_COLUMNS}."

        )

    missing_columns = (

        REQUIRED_COLUMNS - set(header)

    )

    if missing_columns:

        raise ValueError(

            f"Kolom penting tidak ditemukan: "
            f"{sorted(missing_columns)}"

        )

    # Memeriksa jumlah baris menggunakan DuckDB
    # tanpa memuat seluruh CSV ke Python

    con = duckdb.connect()

    try:

        con.execute(
            "SET memory_limit = '3GB'"
        )

        con.execute(
            "SET threads = 2"
        )

        total_rows = con.execute("""

            SELECT COUNT(*)

            FROM read_csv_auto(
                ?,
                all_varchar = true
            )

        """, [

            str(file_path)

        ]).fetchone()[0]

    finally:

        con.close()

    if total_rows != EXPECTED_ROWS:

        raise ValueError(

            f"Jumlah baris tidak sesuai. "
            f"Ditemukan {total_rows:,}, "
            f"seharusnya {EXPECTED_ROWS:,}."

        )

    print("\n=== HASIL VALIDASI ===")

    print(f"Nama file    : {file_path.name}")

    print(
        f"Ukuran file  : "
        f"{file_size / 1024**3:.2f} GiB"
    )

    print(f"Jumlah baris : {total_rows:,}")

    print(f"Jumlah kolom : {total_columns}")

    print("Status       : VALID")


# ==========================================
# 3. MENCARI KAGGLE CLI
# ==========================================

def find_kaggle_cli():

    python_dir = Path(
        sys.executable
    ).parent

    candidates = [

        python_dir / "kaggle.exe",

        python_dir / "kaggle"

    ]

    for executable in candidates:

        if executable.is_file():

            return str(executable)

    executable = shutil.which("kaggle")

    if executable:

        return executable

    raise RuntimeError(

        "Kaggle CLI belum terinstal. "
        "Jalankan: python -m pip install kaggle"

    )


# ==========================================
# 4. DOWNLOAD DATASET
# ==========================================

def download_dataset():

    kaggle_cli = find_kaggle_cli()

    print("\nMengunduh dataset dari Kaggle...")

    # Download ke folder sementara sehingga
    # file yang belum lengkap tidak menjadi
    # dataset utama

    with tempfile.TemporaryDirectory(

        prefix="kaggle_download_",

        dir=RAW_DIR

    ) as temp:

        temp_dir = Path(temp)

        command = [

            kaggle_cli,

            "datasets",

            "download",

            "-d",

            DATASET_SLUG,

            "-f",

            FILE_NAME,

            "-p",

            str(temp_dir),

            "--unzip"

        ]

        try:

            subprocess.run(

                command,

                check=True

            )

        except subprocess.CalledProcessError as error:

            raise RuntimeError(

                "Download dataset gagal. "
                "Periksa koneksi internet "
                "dan autentikasi Kaggle."

            ) from error

        # Mencari CSV hasil download

        downloaded_files = list(

            temp_dir.rglob(FILE_NAME)

        )

        if len(downloaded_files) != 1:

            raise FileNotFoundError(

                f"File {FILE_NAME} "
                "tidak ditemukan secara unik "
                "setelah download."

            )

        downloaded_file = downloaded_files[0]

        # Validasi sebelum dipindahkan
        validate_dataset(downloaded_file)

        # Jangan menimpa dataset yang sudah ada

        if DATA_PATH.exists():

            raise FileExistsError(

                f"Dataset sudah tersedia: {DATA_PATH}"

            )

        downloaded_file.rename(DATA_PATH)

        print("\nDownload berhasil.")

        print(f"Disimpan di: {DATA_PATH}")


# ==========================================
# 5. PROGRAM UTAMA
# ==========================================

def main():

    start_time = time.perf_counter()

    RAW_DIR.mkdir(

        parents=True,

        exist_ok=True

    )

    print("=" * 50)

    print("US ACCIDENTS - DATASET DOWNLOAD")

    print("=" * 50)

    print(f"Sumber : {DATASET_SLUG}")

    print(f"Output : {DATA_PATH}")

    if DATA_PATH.exists():

        print("\nDataset sudah tersedia.")

        print("Download ulang dilewati.")

        validate_dataset(DATA_PATH)

    else:

        download_dataset()

    elapsed = time.perf_counter() - start_time

    print("\n" + "=" * 50)

    print("PENYIAPAN DATASET SELESAI!")

    print("=" * 50)

    print(f"Waktu proses: {elapsed:.2f} detik")


if __name__ == "__main__":

    main()
