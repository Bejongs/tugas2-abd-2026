# US Accidents — Interactive Big Data Dashboard

**Tugas 2 Analisis Big Data (ABD) 2026 — Data Product**

Kelompok **Gutt** · Program Studi Teknik Informatika · Universitas Muhammadiyah Malang

Dashboard analitik interaktif untuk memahami pola waktu, wilayah, kondisi cuaca, serta tingkat gangguan arus lalu lintas akibat kecelakaan di Amerika Serikat pada periode 2016 hingga Maret 2023. Proyek mengolah lebih dari 7,7 juta catatan menggunakan DuckDB dan Polars, menyajikan hasil analisis melalui Streamlit dan Plotly, serta mengevaluasi model klasifikasi severity tinggi.

## Tautan Produk Data

| Produk | Tautan |
|--------|--------|
| Dashboard live (Streamlit Community Cloud) | [gutt-us-accidents.streamlit.app](https://gutt-us-accidents.streamlit.app) |
| Dataset olahan (Hugging Face Datasets) | [Bejongs/us-accidents-cleaned](https://huggingface.co/datasets/Bejongs/us-accidents-cleaned) |
| Dataset asli (Kaggle) | [US Accidents (2016–2023)](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents) |
| Repository kelompok | [Bejongs/tugas2-abd-2026](https://github.com/Bejongs/tugas2-abd-2026) |
| Video presentasi (3–4 menit) | [Video Presentasi Kelompok Gutt — Google Drive](https://drive.google.com/drive/folders/1qQVNr1XVLW15tSzJmDpVSbuDXF9SnMKM?usp=sharing) |

## Anggota Kelompok dan Peran

| No. | Nama | NIM | Akun GitHub | Peran |
|:---:|------|-----|-------------|-------|
| 1 | Maulana Bima Hedy Pratama | 202310370311123 | [@Bejongs](https://github.com/Bejongs) | Data Backend |
| 2 | Novita Dian Nazarina | 202310370311395 | [@novittavn](https://github.com/novittavn) | Aplikasi Frontend |
| 3 | Siti Zahwa Nabila Putri | 202310370311417 | [@zahwanbl](https://github.com/zahwanbl) | Repo & Deploy Maintainer |

Pembagian tanggung jawab selengkapnya terdapat pada [identitas.md](identitas.md) dan [docs/architecture.md](docs/architecture.md).

## Latar Belakang dan Tujuan

Data kecelakaan berukuran besar membutuhkan pemrosesan efisien agar pola temporal, geografis, cuaca, dan severity dapat dianalisis secara interaktif tanpa memuat seluruh CSV mentah ke memori Python.

Pertanyaan analisis utama:

- Kapan dan di wilayah mana kecelakaan paling banyak tercatat?
- Bagaimana distribusi tingkat gangguan arus lalu lintas berdasarkan waktu, wilayah, dan cuaca?
- Sejauh mana model klasifikasi mampu mengenali kecelakaan dengan severity tinggi?

Dashboard ditujukan untuk mahasiswa, peneliti, dan analis transportasi sebagai sarana eksplorasi data dan pemahaman pola kecelakaan. Severity adalah tingkat dampak terhadap arus lalu lintas pada skala 1–4, **bukan** ukuran jumlah korban atau tingkat cedera.

## Dataset

| Parameter | Keterangan |
|-----------|------------|
| Sumber | US Accidents, Sobhan Moosavi dkk., Kaggle |
| Data mentah | 7.728.394 baris × 46 kolom |
| Ukuran CSV mentah | 2,85 GiB |
| Data olahan | 7.728.394 baris × 33 kolom (termasuk partisi tahun) |
| Ukuran data olahan | Sekitar 300 MB |
| Periode | 2016–Maret 2023 |
| Wilayah | 49 negara bagian dalam cakupan dataset |
| Format data olahan | Apache Parquet, kompresi ZSTD, partisi per tahun |
| Lisensi dataset | CC BY-NC-SA 4.0 |

Dataset memenuhi syarat ABD yaitu lebih dari 1 juta baris atau lebih dari 500 MB, serta memiliki dimensi waktu, wilayah, dan kategori. File data mentah dan Parquet tidak disimpan dalam GitHub. Dataset olahan diakses dari Hugging Face.

Detail skema, validasi, pengunduhan, lisensi, dan pengolahan terdapat pada [data/README.md](data/README.md).

## Arsitektur dan Data Pipeline

```mermaid
flowchart TD
    A["Kaggle: CSV mentah"] --> B["DuckDB: profiling, cleaning, validasi"]
    B --> C["Parquet terpartisi per tahun"]
    C --> D["Hugging Face Datasets"]
    D --> E["DuckDB: kueri berparameter dan agregasi"]
    E --> F["Polars: transformasi hasil"]
    F --> G["Streamlit cache"]
    G --> H["Dashboard Plotly"]
    C --> I["Training dan evaluasi ML offline"]
    I --> J["Metrik evaluasi JSON"]
    J --> H
```

1. Dataset mentah diunduh dan diperiksa ukuran, kolom, serta jumlah barisnya.
2. DuckDB melakukan profiling, konversi tipe, pemeriksaan ID, penanganan nilai kosong, validasi severity dan koordinat, serta pembuatan fitur waktu dan target.
3. Data bersih diekspor menjadi Parquet berkompresi dan terpartisi berdasarkan tahun.
4. Parquet dipublikasikan ke Hugging Face Datasets. Aplikasi membaca data publik menggunakan `hf://`.
5. Filter pengguna diterjemahkan menjadi parameter kueri DuckDB (`?`); agregasi dilakukan sebelum hasil kecil dikirim ke Polars dan dashboard.
6. Streamlit menggunakan `@st.cache_resource` untuk koneksi dan `@st.cache_data` untuk hasil kueri. Aplikasi tidak membaca CSV mentah secara langsung.
7. Model klasifikasi dilatih secara offline dengan sampling terstratifikasi dari Parquet. Dashboard menampilkan hasil evaluasi dari artefak yang sudah disimpan, bukan melatih model saat pengguna membuka halaman.

Lihat [dokumen arsitektur](docs/architecture.md) untuk penjelasan lebih lengkap.

## Fitur Dashboard

| Halaman | Fitur dan visualisasi |
|---------|-----------------------|
| Ringkasan | KPI total kejadian, persentase severity tinggi, durasi rata-rata, wilayah teratas, tren bulanan, komposisi severity, peringkat negara bagian, dan unduhan ringkasan bulanan. |
| Waktu & Wilayah | Distribusi per jam dan hari, peta kepadatan agregat, serta daftar kota dengan kejadian terbanyak. |
| Cuaca & Severity | Perbandingan kondisi cuaca dan severity, distribusi siang/malam, serta box plot jarak pandang menurut severity. |
| Model ML | Pembagian data berdasarkan waktu, metrik evaluasi, grafik perbandingan model, confusion matrix, dan interpretasi keterbatasan. |

Terdapat lima filter interaktif: rentang tahun, negara bagian, severity, kondisi cuaca, serta siang/malam. Tombol terapkan dan reset filter mempermudah eksplorasi. Pilihan kosong berarti semua kategori; hasil kueri kosong ditangani dengan pesan yang sesuai.

## Insight Utama

Seluruh temuan berikut berasal dari dashboard dengan filter default seluruh periode dan wilayah. Angka menggambarkan **jumlah kejadian yang tercatat dalam dataset**, bukan tingkat risiko per kendaraan.

1. **Konsentrasi wilayah.** California (CA) mencatat 1.741.433 kecelakaan atau 22,53% dari total 7.728.394 kejadian. Ini menunjukkan konsentrasi catatan yang besar di California, tetapi tidak membuktikan bahwa risikonya paling tinggi karena volume lalu lintas tidak tersedia. (Grafik negara bagian.)
2. **Puncak bulanan.** April 2022 merupakan bulan dengan jumlah kejadian tercatat tertinggi, yaitu 196.687 kejadian. Data tahun 2023 hanya sampai Maret, sehingga total tahun tersebut tidak sebanding langsung dengan tahun penuh. (Grafik tren bulanan.)
3. **Severity yang dominan.** Severity 2 mencakup 79,67% kejadian. Sebanyak 1.504.047 kejadian (19,46%) termasuk severity 3–4, yaitu kategori dampak lalu lintas tinggi. (Grafik komposisi severity.)
4. **Pola berdasarkan waktu.** Jumat mencatat 1.366.499 kejadian, paling banyak dibanding hari lainnya; jam 07.00 menjadi jam dengan catatan terbanyak, yaitu 587.472 kejadian. Angka ini merupakan frekuensi observasi, bukan probabilitas kecelakaan. (Grafik kejadian per hari dan per jam.)
5. **Kondisi cuaca.** Kategori Fair merupakan kondisi cuaca yang paling sering tercatat di antara kondisi teratas, sebanyak 2.560.802 kecelakaan. Hal ini tidak membuktikan hubungan sebab-akibat karena dataset tidak menyediakan ukuran paparan cuaca atau volume lalu lintas. (Grafik cuaca dan severity.)
6. **Distribusi siang dan malam.** Kategori Day mencatat 5.334.553 kejadian; 19,73% di antaranya termasuk severity tinggi. Perbandingan frekuensi siang/malam harus memperhitungkan perbedaan aktivitas lalu lintas yang tidak tercakup dalam dataset. (Grafik siang dan malam.)

## Analitik Lanjutan — Klasifikasi Severity Tinggi

Target klasifikasi biner didefinisikan sebagai:

- **Kelas 0:** severity 1–2.
- **Kelas 1:** severity 3–4.

Fitur meliputi waktu kejadian, negara bagian, cuaca, jarak pandang, suhu, kelembapan, curah hujan, kondisi siang/malam, serta karakteristik jalan. Pembagian data berdasarkan waktu digunakan untuk mengevaluasi generalisasi terhadap periode yang lebih baru. DuckDB melakukan sampling terstratifikasi secara proporsional dengan hash deterministik dan seed 42 agar ukuran data latih lebih hemat memori.

| Data | Periode | Jumlah sampel |
|------|---------|--------------:|
| Training | 2016–2020 | 200.000 |
| Validation | 2021 | 80.000 |
| Test | 2022–2023 | 100.000 |

Tiga model dibandingkan: Dummy Classifier sebagai baseline, Logistic Regression, dan Decision Tree. Pemilihan model dilakukan berdasarkan F1-score data validasi. Logistic Regression terpilih dengan validation F1-score **27,98%**.

### Evaluasi pada Test Set

| Model | Accuracy | Precision | Recall | F1-score | ROC-AUC |
|-------|---------:|----------:|-------:|---------:|--------:|
| Dummy Classifier | 93,61% | 0,00% | 0,00% | 0,00% | 0,5000 |
| Logistic Regression (terpilih) | 62,36% | 9,11% | 54,51% | 15,61% | 0,6206 |
| Decision Tree | 51,70% | 9,00% | 72,03% | 16,00% | 0,6241 |

Dummy Classifier memiliki accuracy tinggi karena kelas mayoritas mendominasi data uji, tetapi tidak berhasil mendeteksi satu pun sampel positif. Logistic Regression mengenali 3.481 dari 6.386 kejadian severity tinggi pada data uji, tetapi menghasilkan 34.737 false positive. Precision dan F1-score yang rendah menunjukkan keterbatasan model, termasuk perubahan distribusi kelas antarperiode. Decision Tree memiliki F1 test sedikit lebih tinggi, tetapi model akhir dipilih berdasarkan data validasi, bukan berdasarkan hasil test.

Model merupakan eksperimen akademik dan bukan sistem peringatan real-time. Hasil evaluasi tersedia pada [metrics.json](artifacts/severity_model/metrics.json), sedangkan artefak model berada di `artifacts/severity_model/best_model.joblib`.

## Struktur Repository

```text
.
├── .github/
│   ├── scripts/bangunkan_app.py
│   └── workflows/
│       ├── lint_check.yml
│       └── jaga_app_aktif.yml
├── .streamlit/config.toml
├── artifacts/severity_model/
│   ├── best_model.joblib
│   └── metrics.json
├── assets/
├── static/
├── data/README.md
├── docs/
│   ├── architecture.md
│   └── tutorial_deploy.md
├── scripts/
│   ├── 00_download_dataset.py
│   ├── 01_data_profiling.py
│   ├── 02_data_cleaning.py
│   ├── 03_export_parquet.py
│   └── 04_train_severity_model.py
├── src/queries.py
├── tests/test_queries.py
├── app.py
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
├── identitas.md
└── README.md
```

## Prasyarat dan Menjalankan Dashboard Secara Lokal

Gunakan Python 3.12, Git, koneksi internet untuk mengakses Parquet publik, dan Docker jika ingin menjalankan versi container.

```bash
git clone https://github.com/Bejongs/tugas2-abd-2026.git
cd tugas2-abd-2026
python -m venv .venv
```

Aktifkan environment sesuai sistem operasi.

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Instal dependensi dan jalankan aplikasi:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Buka [http://localhost:8501](http://localhost:8501). Dataset publik di Hugging Face sudah disediakan sehingga tidak perlu mengunduh CSV mentah untuk menjalankan dashboard.

### Menjalankan dengan Docker

```bash
docker build -t gutt-us-accidents .
docker run --rm -p 8501:8501 gutt-us-accidents
```

Buka [http://localhost:8501](http://localhost:8501). Dockerfile memakai Python 3.12 dan menjalankan Streamlit pada port 8501. Docker digunakan untuk reprodusibilitas lokal, bukan untuk deployment Community Cloud.

### Menjalankan Ulang Pipeline dan Model (Opsional)

Untuk mereproduksi pengolahan dari data mentah, instal Kaggle CLI, siapkan akses Kaggle jika dibutuhkan, dan pastikan ruang penyimpanan cukup. Jalankan dari akar repository:

```bash
python -m pip install -r requirements.txt
python -m pip install kaggle
python scripts/00_download_dataset.py
python scripts/01_data_profiling.py
python scripts/02_data_cleaning.py
python scripts/03_export_parquet.py
python scripts/04_train_severity_model.py
```

Ikuti [data/README.md](data/README.md) apabila direktori output Parquet sudah ada. Untuk reproduksi model yang persis, perhatikan bahwa versi NumPy dan scikit-learn yang tercatat pada artefak evaluasi berbeda dari versi di requirements dashboard. Lingkungan training harus diselaraskan berdasarkan `metrics.json` dan hasil evaluasi dihasilkan ulang sebelum mengklaim reproduksi identik.

### Pengujian Otomatis

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -v
python -m ruff check . --select=E9,F63,F7,F82 --output-format=full
```

Unit test memeriksa query engine, filter, KPI, agregasi, dan kondisi khusus. Workflow GitHub Actions juga menjalankan pemeriksaan dependensi, kompilasi Python, lint, unit test, dan validasi keberadaan dokumen arsitektur.

## Deployment dan CI/CD

Dashboard menggunakan Streamlit Community Cloud dan membaca Parquet publik dari Hugging Face. Konfigurasi deployment:

| Pengaturan | Nilai |
|------------|-------|
| Repository | `Bejongs/tugas2-abd-2026` |
| Branch | `main` |
| Main file | `app.py` |
| App URL | [gutt-us-accidents.streamlit.app](https://gutt-us-accidents.streamlit.app) |

Pengembangan menggunakan feature branch, pull request, pemeriksaan CI `validate`, dan review anggota lain sebelum merge ke `main`. Perubahan yang masuk ke `main` menjadi sumber deployment otomatis. Branch protection yang mensyaratkan satu approval dan status check `validate` perlu dipastikan pada pengaturan repo oleh pemilik.

Workflow `Jaga Dashboard Tetap Aktif` menggunakan variabel repository `STREAMLIT_URL` untuk membuka dashboard setiap enam jam dengan browser headless. Pengujian manual workflow telah dilaporkan berhasil. Workflow ini mengurangi kemungkinan app tertidur, tetapi tidak menjamin app tetap aktif jika mengalami error atau keterbatasan sumber daya. Status workflow dapat dipantau melalui [GitHub Actions](https://github.com/Bejongs/tugas2-abd-2026/actions).

Panduan detail: [docs/tutorial_deploy.md](docs/tutorial_deploy.md).

## Etika Data dan UU PDP

Pembahasan proyek memperhatikan prinsip pelindungan data sebagaimana topik etika data dan UU No. 27 Tahun 2022 tentang Pelindungan Data Pribadi pada modul ABD. Dataset olahan tidak memiliki kolom nama pengemudi, korban, atau nomor identitas pribadi. Meskipun demikian, waktu, lokasi jalan, koordinat, dan pengenal kejadian dapat menimbulkan risiko pengaitan dengan sumber lain. Status dataset publik tidak otomatis menghilangkan risiko privasi.

Langkah mitigasi yang diterapkan pada dashboard:

- Menampilkan hasil berupa agregasi waktu, wilayah, cuaca, dan severity, bukan catatan individu.
- Membulatkan koordinat peta menjadi grid 0,1 derajat dengan minimal lima kejadian per grid serta membatasi jumlah area yang ditampilkan.
- Menyediakan unduhan ringkasan hasil analisis, bukan unduhan seluruh data mentah dari antarmuka dashboard.
- Tidak menggunakan data untuk mengidentifikasi individu atau menyimpulkan jumlah korban dari severity.
- Menggunakan dataset untuk tujuan akademik/nonkomersial, mencantumkan sumber dan lisensi dataset, serta tidak memasukkan kredensial dan token ke repository.

Agregasi mengurangi risiko privasi, tetapi bukan jaminan anonimisasi mutlak. Aplikasi bukan alat penilaian keselamatan individu atau dasar keputusan operasional real-time.

## Keterbatasan Analisis

- Dataset merupakan catatan kecelakaan yang dikumpulkan dari sumber data tertentu, bukan catatan resmi lengkap semua kecelakaan di Amerika Serikat.
- Cakupan tahun 2023 hanya hingga Maret dan informasi cuaca memiliki nilai yang hilang.
- Frekuensi kecelakaan tidak setara dengan risiko karena ukuran paparan, jumlah kendaraan, dan volume lalu lintas tidak tersedia.
- Hubungan antarvariabel bersifat deskriptif atau prediktif, dan tidak boleh langsung ditafsirkan sebagai hubungan sebab-akibat.
- Performa klasifikasi severity tinggi masih terbatas akibat ketidakseimbangan kelas dan perubahan distribusi antarperiode.

## Pernyataan Penggunaan AI (AI Disclosure Statement)

- **Apakah menggunakan AI?** Ya.
- **Alat:** ChatGPT/OpenAI Codex.
- **Komponen yang dibantu:** saran desain dan implementasi frontend Streamlit, peninjauan kode serta ketentuan modul, bantuan troubleshooting Git/GitHub dan deployment, dan penyusunan dokumentasi proyek.
- **Komitmen tim:** Setiap anggota bertanggung jawab meninjau, menguji, dan memahami bagian kode yang dikerjakan serta dapat menjelaskannya saat evaluasi. Tim bertanggung jawab atas ketepatan data, integritas kode, interpretasi, dan fungsionalitas aplikasi.

Pernyataan ini mencatat penggunaan AI yang telah diketahui; seluruh anggota perlu mengonfirmasi dan menambahkan alat atau bagian lain yang juga dibantu AI, apabila ada, sebelum pengumpulan final.

## Lisensi dan Referensi

Dataset US Accidents dikreditkan kepada Sobhan Moosavi dkk. dan menggunakan lisensi [Creative Commons Attribution-NonCommercial-ShareAlike 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Aset pihak ketiga mengikuti lisensi masing-masing yang disertakan pada repository.

- Moosavi, S., Samavatian, M. H., Parthasarathy, S., & Ramnath, R. (2019). *A Countrywide Traffic Accident Dataset*.
- Moosavi, S., Samavatian, M. H., Parthasarathy, S., Teodorescu, R., & Ramnath, R. (2019). *Accident Risk Prediction based on Heterogeneous Sparse Data: New Dataset and Insights*.
- [Dataset asli — Kaggle US Accidents](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents).
- [Modul Tugas 2 Analisis Big Data 2026](https://github.com/UMM-GURU/tugas2-abd-2026).
