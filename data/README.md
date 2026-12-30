
# Panduan Dataset — US Accidents (2016–2023)

Dokumentasi dataset untuk Tugas 2 mata kuliah Analisis Big Data, Universitas Muhammadiyah Malang.

**Nama Kelompok:** Gutt

**Topik:** Dashboard Analisis Pola dan Tingkat Keparahan Kecelakaan Lalu Lintas di Amerika Serikat Tahun 2016–2023.

---

## 1. Informasi Dataset Kelompok

| Parameter | Keterangan |
|---|---|
| Nama Dataset | US Accidents (2016–2023) |
| Pembuat Dataset | Sobhan Moosavi et al. |
| Sumber | [Kaggle US Accidents](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents) |
| File Mentah | `US_Accidents_March23.csv` |
| Ukuran Data Mentah | 2,85 GiB |
| Jumlah Baris Mentah | 7.728.394 |
| Jumlah Kolom Mentah | 46 |
| Jumlah Baris Olahan | 7728394 |
| Jumlah Kolom Olahan | 33, termasuk kolom partisi year |
| Ukuran Data Olahan | Sekitar 300 MB |
| Rentang Waktu Hasil Profiling | 14 Januari 2016 – 31 Maret 2023 |
| Format Awal | CSV |
| Format Olahan | Apache Parquet |
| Kompresi | ZSTD |
| Partisi | Berdasarkan tahun (2016–2023) |
| Lisensi | CC BY-NC-SA 4.0 |

Dataset memenuhi persyaratan skala data Tugas 2 karena memiliki lebih dari satu juta baris dan ukuran data mentah lebih dari 500 MB.

### Dataset Olahan

Dataset hasil preprocessing telah dipublikasikan secara publik melalui Hugging Face Datasets:

https://huggingface.co/datasets/Bejongs/us-accidents-cleaned

---

## 2. Instruksi Pengunduhan Dataset

### 2.1 Pengunduhan Manual

1. Buka halaman dataset US Accidents di Kaggle.
2. Unduh dataset.
3. Ekstrak file ZIP.
4. Masukkan file `US_Accidents_March23.csv` ke dalam folder `data/raw/`.

### 2.2 Pengunduhan Otomatis

Unduh dataset menggunakan Kaggle CLI.

```bash
pip install kaggle

kaggle datasets download -d sobhanmoosavi/us-accidents \
  -f US_Accidents_March23.csv \
  -p data/raw --unzip
```

Untuk Windows PowerShell, jalankan dalam satu baris:

```powershell
kaggle datasets download -d sobhanmoosavi/us-accidents -f US_Accidents_March23.csv -p data/raw --unzip
```

Lakukan autentikasi Kaggle apabila diminta. Token atau kredensial API tidak boleh disimpan dalam repository GitHub.

---

## 3. Struktur Penyimpanan Data

```text
data/
├── README.md
├── raw/
│   └── US_Accidents_March23.csv
└── processed/
    ├── us_accidents.duckdb
    └── parquet/
        ├── year=2016/
        ├── year=2017/
        ├── year=2018/
        ├── year=2019/
        ├── year=2020/
        ├── year=2021/
        ├── year=2022/
        └── year=2023/
```

File CSV, database DuckDB, dan file Parquet tidak disimpan di GitHub karena berukuran besar. File-file tersebut diabaikan menggunakan `.gitignore`.

---

## 4. Data Pipeline

Pemrosesan data dilakukan menggunakan DuckDB dan Polars tanpa memuat seluruh dataset CSV sebagai DataFrame Python.

```mermaid
flowchart TD
    A[Kaggle - Raw CSV] --> B[Data Profiling]
    B --> C[Data Cleaning]
    C --> D[Feature Engineering]
    D --> E[Data Validation]
    E --> F[DuckDB Database]
    F --> G[Partitioned Parquet]
    G --> H[Hugging Face Datasets]
    H --> I[DuckDB Query Engine]
    I --> J[Streamlit Dashboard]
```

### 4.1 Data Profiling

Script: `scripts/01_data_profiling.py`

Tahapan profiling meliputi:

- Pemeriksaan ukuran dataset.
- Pemeriksaan jumlah baris dan kolom.
- Pemeriksaan tipe data.
- Pemeriksaan missing values.
- Pemeriksaan duplikat berdasarkan ID.
- Distribusi tingkat keparahan.
- Pemeriksaan rentang waktu.

### Hasil Profiling

| Parameter | Hasil |
|---|---:|
| Jumlah baris | 7.728.394 |
| Jumlah kolom | 46 |
| Duplikat ID | 0 |
| Severity 1 | 67.366 |
| Severity 2 | 6.156.981 |
| Severity 3 | 1.299.337 |
| Severity 4 | 204.710 |

### Missing Values Utama

| Kolom | Jumlah Missing | Persentase |
|---|---:|---:|
| End_Lat | 3.402.762 | 44,03% |
| End_Lng | 3.402.762 | 44,03% |
| Precipitation(in) | 2.203.586 | 28,51% |
| Wind_Chill(F) | 1.999.019 | 25,87% |
| Wind_Speed(mph) | 571.233 | 7,39% |
| Visibility(mi) | 177.098 | 2,29% |
| Weather_Condition | 173.459 | 2,24% |
| Temperature(F) | 163.853 | 2,12% |
| Humidity(%) | 174.144 | 2,25% |

### 4.2 Data Cleaning

Script: `scripts/02_data_cleaning.py`

Strategi pembersihan data:

1. Memilih kolom yang relevan dengan kebutuhan analisis.
2. Melakukan konversi tipe data menggunakan TRY_CAST.
3. Memvalidasi tingkat keparahan dalam rentang 1–4.
4. Menghapus duplikat berdasarkan ID apabila ditemukan.
5. Menangani kategori kosong dengan nilai `Unknown`.
6. Mempertahankan NULL pada kolom numerik yang tidak diketahui.
7. Memvalidasi rentang koordinat geografis.
8. Memvalidasi nilai numerik cuaca.
9. Mengubah waktu akhir yang lebih awal dari waktu mulai menjadi NULL.
10. Menghapus baris yang tidak memiliki ID, severity valid, waktu mulai valid, atau negara bagian.
11. Menyimpan hasil cleaning pada tabel `accidents_clean` dalam database DuckDB.

### 4.3 Feature Engineering

| Fitur | Deskripsi |
|---|---|
| accident_date | Tanggal kejadian kecelakaan |
| year | Tahun kejadian |
| month | Bulan kejadian |
| day | Tanggal dalam bulan |
| day_of_week | Hari dalam minggu, Senin = 1 dan Minggu = 7 |
| hour | Jam kejadian |
| duration_min | Durasi kejadian dalam menit |
| high_severity | Target klasifikasi tingkat keparahan tinggi |

Target `high_severity` didefinisikan sebagai:

- 0: Severity 1 atau 2.
- 1: Severity 3 atau 4.

### 4.4 Data Validation

Validasi dilakukan untuk memastikan:

- Tidak terdapat duplikat ID.
- Severity berada pada rentang 1–4.
- Tidak terdapat durasi negatif.
- Tidak terdapat ID kosong.
- Tidak terdapat waktu mulai kosong setelah konversi.
- Jumlah baris setiap partisi Parquet sesuai dengan tabel sumber DuckDB.

### 4.5 Export Parquet

Script: `scripts/03_export_parquet.py`

Data bersih diekspor menggunakan format Apache Parquet dengan:

- Kompresi ZSTD.
- Partisi berdasarkan tahun.
- Target row group sebanyak 100.000 baris.
- Validasi jumlah data sebelum dan sesudah ekspor.

### 4.6 Menjalankan Pipeline

Jalankan dari root repository.

```bash
python -m pip install -r requirements.txt

python scripts/01_data_profiling.py
python scripts/02_data_cleaning.py
python scripts/03_export_parquet.py
```

Dokumentasi perintah untuk Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\01_data_profiling.py
.\.venv\Scripts\python.exe scripts\02_data_cleaning.py
.\.venv\Scripts\python.exe scripts\03_export_parquet.py
```

Jika folder output Parquet sudah ada, pindahkan atau ubah nama folder tersebut sebelum menjalankan ekspor ulang.

---

## 5. Skema Struktur Kolom Data Olahan

| Nama Kolom | Tipe Data | Deskripsi |
|---|---|---|
| accident_id | VARCHAR | ID unik kejadian kecelakaan |
| severity | INTEGER | Tingkat dampak terhadap lalu lintas (1–4) |
| start_time | TIMESTAMP | Waktu mulai kejadian |
| end_time | TIMESTAMP | Waktu akhir kejadian |
| state | VARCHAR | Kode negara bagian |
| city | VARCHAR | Nama kota |
| county | VARCHAR | Nama county |
| street | VARCHAR | Nama jalan |
| start_lat | DOUBLE | Latitude lokasi kejadian |
| start_lng | DOUBLE | Longitude lokasi kejadian |
| distance_mi | DOUBLE | Jarak ruas jalan terdampak dalam mil |
| weather_condition | VARCHAR | Kondisi cuaca |
| temperature_f | DOUBLE | Suhu dalam Fahrenheit |
| humidity_pct | DOUBLE | Kelembapan dalam persen |
| visibility_mi | DOUBLE | Jarak pandang dalam mil |
| precipitation_in | DOUBLE | Curah hujan dalam inci |
| pressure_in | DOUBLE | Tekanan udara dalam inci merkuri |
| wind_speed_mph | DOUBLE | Kecepatan angin dalam mil per jam |
| crossing | BOOLEAN | Keberadaan penyeberangan |
| junction | BOOLEAN | Keberadaan persimpangan atau junction |
| traffic_signal | BOOLEAN | Keberadaan lampu lalu lintas |
| stop | BOOLEAN | Keberadaan rambu berhenti |
| roundabout | BOOLEAN | Keberadaan bundaran |
| bump | BOOLEAN | Keberadaan penghambat laju kendaraan |
| day_night | VARCHAR | Kondisi siang, malam, atau tidak diketahui |
| accident_date | DATE | Tanggal kejadian |
| year | BIGINT* | Tahun kejadian |
| month | BIGINT | Bulan kejadian |
| day | BIGINT | Tanggal dalam bulan |
| day_of_week | BIGINT | Hari dalam minggu |
| hour | BIGINT | Jam kejadian |
| duration_min | DOUBLE | Durasi kejadian dalam menit |
| high_severity | INTEGER | Target klasifikasi biner |

*Kolom year disimpan sebagai partisi Hive pada struktur folder Parquet dan dapat dibaca kembali menggunakan `hive_partitioning=true`.

---

## 6. Akses Dataset Melalui DuckDB

Dataset olahan dapat diakses langsung dari Hugging Face menggunakan protokol `hf://`.

```python
import duckdb

con = duckdb.connect()

con.execute("INSTALL httpfs")
con.execute("LOAD httpfs")

dataset_path = (
    "hf://datasets/Bejongs/us-accidents-cleaned/"
    "data/year=*/*.parquet"
)

result = con.execute("""
    SELECT
        year,
        COUNT(*) AS total_accidents
    FROM read_parquet(
        ?,
        hive_partitioning = true
    )
    GROUP BY year
    ORDER BY year
""", [dataset_path]).fetchall()

for row in result:
    print(row)

con.close()
```

Agregasi dan filter dilakukan menggunakan DuckDB agar aplikasi tidak perlu membaca seluruh data mentah ke memori Python.

---

## 7. Strategi Optimasi Memori

- DuckDB digunakan untuk pemrosesan data berukuran besar.
- Batas memori DuckDB dikonfigurasi sebesar 3 GB.
- Pemrosesan menggunakan dua thread sebagai konfigurasi awal.
- Polars digunakan untuk transformasi hasil kueri berukuran kecil.
- Format Parquet mendukung pembacaan kolom yang diperlukan.
- Partisi tahun memungkinkan pembacaan data berdasarkan periode tertentu.
- Dashboard direncanakan menggunakan caching Streamlit.

---

## 8. Etika dan Keterbatasan Dataset

- Dataset digunakan untuk kepentingan akademik dan nonkomersial.
- Dataset tidak digunakan untuk mengidentifikasi individu.
- Visualisasi lokasi pada dashboard direncanakan dalam bentuk agregasi atau kepadatan.
- Nilai Severity menunjukkan dampak terhadap arus lalu lintas, bukan jumlah korban maupun tingkat cedera.
- Dataset memiliki missing values, terutama pada informasi cuaca.
- Dataset tidak dapat dianggap sebagai catatan resmi seluruh kecelakaan di Amerika Serikat.
- Data tahun 2023 hanya mencakup periode hingga Maret.
- Distribusi kelas tidak seimbang dan perlu diperhatikan pada tahap pemodelan.

---

## 9. Lisensi dan Referensi

Dataset menggunakan lisensi Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International.

https://creativecommons.org/licenses/by-nc-sa/4.0/

Sumber dataset:

https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents

Referensi:

1. Moosavi, S., Samavatian, M. H., Parthasarathy, S., & Ramnath, R. (2019). A Countrywide Traffic Accident Dataset.

2. Moosavi, S., Samavatian, M. H., Parthasarathy, S., Teodorescu, R., & Ramnath, R. (2019). Accident Risk Prediction based on Heterogeneous Sparse Data: New Dataset and Insights.
