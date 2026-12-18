# Dokumen Arsitektur & Pitch Proposal Produk Data (Phase 1)

**Mata Kuliah:** Analisis Big Data

**Target Check-in:** Pertemuan 10

**Nama Tim:** Gutt

**Topik / Judul Produk Data:** Dashboard Analisis Pola dan Tingkat Keparahan Kecelakaan Lalu Lintas di Amerika Serikat Tahun 2016–2023

---

## 1. Problem Statement & Sasaran Pengguna (The Pitch)

### 1.1 Latar Belakang Masalah

Kecelakaan lalu lintas dapat dipengaruhi oleh waktu kejadian, lokasi, kondisi cuaca, jarak pandang, dan karakteristik jalan. Dataset **US Accidents (2016–2023)** memiliki lebih dari 7,7 juta catatan kecelakaan dari 49 negara bagian di Amerika Serikat. Ukuran data yang besar membuat analisis secara manual atau dengan memuat seluruh CSV ke memori menjadi tidak efisien.

Produk data ini dibuat dalam bentuk dashboard interaktif agar pola kecelakaan dapat dianalisis berdasarkan tahun, waktu, negara bagian, tingkat keparahan, cuaca, dan kondisi jalan. DuckDB digunakan untuk membaca dan melakukan agregasi langsung pada data berukuran besar, sedangkan Polars digunakan untuk transformasi hasil kueri secara efisien.

Pada dataset ini, kolom `Severity` menunjukkan tingkat dampak kecelakaan terhadap arus lalu lintas dalam skala 1–4. Nilai tersebut tidak langsung menunjukkan jumlah korban atau tingkat luka manusia.

### 1.2 Target Pengguna (Target Audience)

Dashboard ditujukan untuk:

- Peneliti dan mahasiswa yang mempelajari keselamatan lalu lintas.
- Analis transportasi yang ingin melihat pola kecelakaan berdasarkan waktu dan wilayah.
- Pemerintah atau pengelola jalan yang membutuhkan informasi lokasi dan kondisi berisiko.
- Masyarakat umum yang ingin memahami hubungan cuaca, waktu, dan kondisi jalan terhadap kecelakaan.

### 1.3 Nilai Tambah & Wawasan Utama

Setelah menggunakan dashboard, pengguna dapat:

- Mengetahui tren jumlah kecelakaan dari tahun 2016 sampai Maret 2023.
- Membandingkan jumlah dan tingkat keparahan kecelakaan antarnegara bagian.
- Mengetahui jam, hari, dan bulan dengan jumlah kecelakaan tertinggi.
- Menganalisis hubungan kondisi cuaca dan jarak pandang dengan tingkat keparahan.
- Menemukan kota, ruas jalan, atau titik koordinat yang sering mengalami kecelakaan.
- Membandingkan kecelakaan pada siang dan malam hari.
- Melihat hasil model klasifikasi untuk memperkirakan kecelakaan berkeparahan tinggi.

---

## 2. Sumber Dataset & Skala Data

| Parameter | Keterangan |
|-----------|------------|
| **Nama Dataset** | US Accidents (2016–2023) |
| **Sumber** | Kaggle — https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents |
| **Nama File** | `US_Accidents_March23.csv` |
| **Format Awal** | CSV |
| **Ukuran Data** | Sekitar 2,9–3,1 GB dalam kondisi tidak terkompresi |
| **Jumlah Data** | 7.728.394 baris dan 46 kolom |
| **Cakupan Wilayah** | 49 negara bagian Amerika Serikat |
| **Dimensi Waktu** | Februari 2016–Maret 2023 |
| **Lisensi** | CC BY-NC-SA 4.0; penggunaan penelitian/akademik dan wajib mencantumkan sumber |
| **Kolom Kunci** | `Severity`, `Start_Time`, `End_Time`, `State`, `City`, `Start_Lat`, `Start_Lng`, `Weather_Condition`, `Visibility(mi)`, `Precipitation(in)`, `Sunrise_Sunset` |

### Kolom yang Digunakan

| Kelompok | Kolom Utama | Kegunaan |
|----------|-------------|----------|
| Waktu | `Start_Time`, `End_Time` | Membuat tahun, bulan, hari, jam, dan durasi kejadian |
| Lokasi | `State`, `City`, `County`, `Start_Lat`, `Start_Lng` | Agregasi wilayah dan visualisasi peta |
| Target | `Severity` | Tingkat dampak kecelakaan terhadap lalu lintas, skala 1–4 |
| Cuaca | `Weather_Condition`, `Temperature(F)`, `Humidity(%)`, `Visibility(mi)`, `Precipitation(in)` | Menganalisis kondisi lingkungan saat kecelakaan |
| Jalan | `Crossing`, `Junction`, `Traffic_Signal`, `Stop`, `Roundabout`, `Bump` | Menganalisis fasilitas dan karakteristik jalan |
| Waktu cahaya | `Sunrise_Sunset` | Membandingkan kejadian siang dan malam |

---

## 3. Diagram Arsitektur Data & Aliran Informasi

```mermaid
flowchart TD
    A[Kaggle CSV: 7,7 juta baris] --> B[DuckDB: validasi dan pembersihan]
    B --> C[Parquet terpartisi per tahun]
    C --> D[HuggingFace Datasets]
    D --> E[DuckDB: filter dan agregasi]
    E --> F[Polars: transformasi hasil]
    F --> G[Streamlit cache]
    G --> H[Dashboard Plotly]
```

### Aliran Proses

1. Dataset ZIP diunduh dari Kaggle dan diekstrak secara lokal.
2. DuckDB membaca CSV secara langsung tanpa memuat seluruh data ke memori Python.
3. Data divalidasi, dibersihkan, dipilih kolomnya, dan disimpan ke Parquet terpartisi berdasarkan tahun.
4. Parquet hasil olahan dipublikasikan ke HuggingFace Datasets.
5. Dashboard membaca Parquet menggunakan DuckDB melalui `hf://`.
6. DuckDB menjalankan filter dan agregasi sebelum data dikirim ke aplikasi.
7. Polars mengolah hasil agregasi yang ukurannya lebih kecil.
8. Streamlit menyimpan koneksi dan hasil kueri menggunakan caching.
9. Plotly menampilkan KPI, grafik, dan peta interaktif.

---

## 4. Rencana Pemrosesan Data & Strategi Caching

### 4.1 Peran DuckDB (SQL Engine)

DuckDB digunakan untuk:

- Membaca CSV dengan `read_csv_auto()` tanpa menggunakan Pandas.
- Mengubah `Start_Time` dan `End_Time` menjadi tipe waktu.
- Menghapus duplikat berdasarkan kolom `ID`.
- Menangani nilai kosong pada kolom analisis.
- Memvalidasi `Severity` agar hanya berisi nilai 1–4.
- Memvalidasi koordinat, nilai cuaca, dan rentang waktu.
- Membuat fitur tahun, bulan, hari, jam, dan durasi kecelakaan.
- Menyimpan hasil pembersihan ke Parquet terpartisi per tahun.
- Menjalankan agregasi berdasarkan filter waktu, negara bagian, cuaca, dan tingkat keparahan.
- Menggunakan parameter kueri `?` untuk nilai filter dari dashboard.

### 4.2 Peran Polars (Transformasi Data)

Polars digunakan untuk:

- Mengurutkan hasil agregasi.
- Menghitung persentase kontribusi tiap wilayah atau kategori.
- Membuat moving average tren kecelakaan.
- Membentuk tabel ringkasan untuk Plotly.
- Membantu menyiapkan data latih dan uji untuk model klasifikasi.

### 4.3 Analitik Lanjutan

Analitik lanjutan yang direncanakan adalah klasifikasi kecelakaan berkeparahan tinggi.

- **Target:** `high_severity = 1` jika `Severity >= 3`, selain itu `0`.
- **Fitur:** waktu kejadian, negara bagian, kondisi cuaca, jarak pandang, curah hujan, suhu, siang/malam, persimpangan, dan lampu lalu lintas.
- **Pembagian data:** data lama sebagai data latih dan data tahun terbaru sebagai data uji agar tidak terjadi kebocoran waktu.
- **Model pembanding:** Dummy Classifier, Logistic Regression, dan Decision Tree.
- **Metrik:** precision, recall, F1-score, ROC-AUC, dan confusion matrix.
- **Strategi memori:** melakukan sampling terstratifikasi setelah pembersihan menggunakan DuckDB, bukan memuat 7,7 juta baris langsung ke scikit-learn.

### 4.4 Strategi Optimasi Memori & Caching Streamlit

- Dataset mentah tidak dibaca langsung oleh `app.py`.
- Dashboard hanya membaca Parquet hasil olahan dari HuggingFace.
- Agregasi dilakukan di DuckDB sehingga Streamlit hanya menerima hasil ringkas.
- Koneksi DuckDB disimpan menggunakan `@st.cache_resource`.
- Hasil kueri berdasarkan filter disimpan menggunakan `@st.cache_data`.
- Kolom teks panjang yang tidak diperlukan, seperti `Description`, tidak dimuat ke dashboard.
- Hasil model dan metrik evaluasi disimpan sebagai file kecil agar tidak melatih model setiap kali halaman dibuka.

---

## 5. Rencana Tampilan Dashboard (Wireframe & Fitur UI)

### 5.1 Filter Interaktif di Sidebar

1. Rentang tahun atau tanggal kejadian.
2. Pilihan negara bagian.
3. Pilihan tingkat keparahan.
4. Pilihan kondisi cuaca.
5. Pilihan waktu siang atau malam.

### 5.2 Kartu KPI

1. Total kecelakaan terfilter.
2. Persentase kecelakaan berkeparahan tinggi.
3. Rata-rata durasi gangguan lalu lintas.
4. Negara bagian dengan kecelakaan terbanyak.

### 5.3 Visualisasi Utama

| No. | Visualisasi | Jenis Grafik | Tujuan |
|----:|-------------|--------------|--------|
| 1 | Tren kecelakaan per bulan | Line chart | Melihat perubahan jumlah kecelakaan dari waktu ke waktu |
| 2 | Kecelakaan berdasarkan jam | Bar chart | Menemukan jam paling rawan |
| 3 | Distribusi tingkat keparahan | Donut chart | Membandingkan Severity 1–4 |
| 4 | Negara bagian dengan kecelakaan terbanyak | Horizontal bar chart | Membandingkan wilayah |
| 5 | Kecelakaan berdasarkan cuaca | Stacked bar chart | Melihat hubungan cuaca dan keparahan |
| 6 | Peta titik atau kepadatan kecelakaan | Map/Scatter map | Menampilkan persebaran lokasi |
| 7 | Jarak pandang berdasarkan tingkat keparahan | Box plot | Membandingkan distribusi numerik |
| 8 | Hasil evaluasi model | Confusion matrix dan metric cards | Menjelaskan performa klasifikasi |

### 5.4 Penanganan Kondisi Khusus

- Jika hasil filter kosong, dashboard menampilkan pesan yang mudah dipahami dan tidak mengalami error.
- Peta menggunakan hasil agregasi atau sampel terbatas agar aplikasi tetap cepat.
- Tombol unduh hanya menyediakan data ringkasan terfilter, bukan seluruh dataset mentah.

---

## 6. Pembagian Tugas & Tanggung Jawab Anggota Tim

> Ganti bagian nama, NIM, dan akun GitHub setelah data seluruh anggota tersedia.

| Anggota Tim | Peran | Tanggung Jawab Utama di Phase 1–4 |
|-------------|-------|-----------------------------------|
| `Maulana Bima Hedy Pratama` — NIM: `202310370311123` — GitHub: `@Bejongs` | Data Backend | Unduh dan bersihkan dataset, membuat Parquet, mengembangkan `src/queries.py`, model klasifikasi, serta test |
| `Novita Dian Nazarina` — NIM: `202310370311395` — GitHub: `@novittavn` | Aplikasi Frontend | Mengembangkan `app.py`, filter, KPI, visualisasi Plotly, dan narasi insight |
| `Siti Zahwa Nabila Putri` — NIM: `202310370311417` — GitHub: `@zahwanbl` | Repo & Deploy Maintainer | Mengelola branch dan PR, GitHub Actions, Dockerfile, README, HuggingFace, dan deployment Streamlit |

Jika kelompok hanya terdiri dari dua mahasiswa, salah satu anggota merangkap sebagai **Repo & Deploy Maintainer**.

---

## 7. Risiko, Etika Data, dan Batasan

- Dataset digunakan hanya untuk keperluan akademik sesuai lisensi CC BY-NC-SA 4.0.
- Sumber dataset dan makalah pembuat dataset harus dicantumkan dalam README dan presentasi.
- Dashboard tidak menampilkan identitas pribadi karena dataset tidak menyediakan nama pengemudi atau korban.
- Koordinat ditampilkan sebagai agregasi atau kepadatan untuk mengurangi risiko penyalahgunaan titik kejadian individual.
- Nilai `Severity` diinterpretasikan sebagai dampak terhadap arus lalu lintas, bukan tingkat luka atau jumlah korban.
- Data dapat memiliki hari yang hilang akibat gangguan koneksi pada proses pengumpulan sehingga hasil tidak boleh dianggap sebagai catatan resmi yang sepenuhnya lengkap.

---

## 8. Kriteria Keberhasilan Phase 1

- Topik dan sasaran pengguna dijelaskan dengan jelas.
- Dataset memenuhi syarat lebih dari satu juta baris atau lebih dari 500 MB.
- Terdapat kolom waktu, wilayah, kategori, dan metrik numerik.
- Diagram arsitektur memperlihatkan alur dari Kaggle sampai Streamlit.
- Pembagian tugas sesuai wilayah kerja setiap peran.
- Rencana analitik lanjutan, dashboard, caching, dan etika data sudah ditentukan.
