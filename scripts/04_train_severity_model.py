
from pathlib import Path
from datetime import datetime
import json
import time

import duckdb
import polars as pl
import numpy as np
import sklearn
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import (
    OneHotEncoder,
    StandardScaler
)
from sklearn.impute import SimpleImputer

from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    confusion_matrix
)


# ==========================================
# 1. KONFIGURASI
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

PARQUET_DIR = (
    ROOT / "data" / "processed" / "parquet"
)

PARQUET_PATH = (
    PARQUET_DIR / "year=*" / "*.parquet"
).as_posix()

OUTPUT_DIR = (
    ROOT / "artifacts" / "severity_model"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)

RANDOM_STATE = 42

TRAIN_SAMPLE = 200_000
VALIDATION_SAMPLE = 80_000
TEST_SAMPLE = 100_000

TARGET = "high_severity"

NUMERIC_FEATURES = [
    "month",
    "day_of_week",
    "hour",
    "temperature_f",
    "humidity_pct",
    "visibility_mi",
    "precipitation_in",
    "crossing",
    "junction",
    "traffic_signal",
    "stop",
    "roundabout",
    "bump"
]

CATEGORICAL_FEATURES = [
    "state",
    "weather_condition",
    "day_night"
]

FEATURES = (
    NUMERIC_FEATURES
    + CATEGORICAL_FEATURES
)

if not list(
    PARQUET_DIR.glob("year=*/*.parquet")
):

    raise FileNotFoundError(
        "Dataset Parquet tidak ditemukan."
    )

start_time = time.perf_counter()

print("=" * 50)
print("US ACCIDENTS - SEVERITY CLASSIFICATION")
print("=" * 50)


# ==========================================
# 2. KONEKSI DUCKDB
# ==========================================

con = duckdb.connect()

con.execute("SET memory_limit = '3GB'")
con.execute("SET threads = 2")
con.execute("SET preserve_insertion_order = false")

safe_path = PARQUET_PATH.replace(
    "'", "''"
)

con.execute(f"""
    CREATE VIEW accidents AS

    SELECT *

    FROM read_parquet(
        '{safe_path}',
        hive_partitioning = true
    )
""")


# ==========================================
# 3. STRATIFIED SAMPLING
# ==========================================

def sample_dataset(
    year_min,
    year_max,
    sample_size,
    split_name
):

    print(
        f"\nMengambil sampel {split_name} "
        f"({year_min}-{year_max})..."
    )

    counts = dict(
        con.execute("""
            SELECT
                high_severity,
                COUNT(*) AS total

            FROM accidents

            WHERE year BETWEEN ? AND ?
            AND high_severity IN (0, 1)

            GROUP BY high_severity

        """, [
            year_min,
            year_max
        ]).fetchall()
    )

    if set(counts) != {0, 1}:

        raise ValueError(
            f"Split {split_name} "
            "harus memiliki dua kelas."
        )

    total = sum(counts.values())

    sample_size = min(
        sample_size,
        total
    )

    if sample_size < 2:

        raise ValueError(
            "Jumlah sampel terlalu sedikit."
        )

    # Menghitung kuota berdasarkan
    # proporsi kelas asli
    positive = round(
        sample_size * counts[1] / total
    )

    min_positive = max(
        1,
        sample_size - counts[0]
    )

    max_positive = min(
        counts[1],
        sample_size - 1
    )

    positive = min(
        max(positive, min_positive),
        max_positive
    )

    quotas = {
        0: sample_size - positive,
        1: positive
    }

    numeric_sql = [
        f'CAST("{col}" AS DOUBLE) AS "{col}"'
        for col in NUMERIC_FEATURES
    ]

    categorical_sql = [
        (
            f'COALESCE(CAST("{col}" AS VARCHAR), '
            f"""'Unknown') AS "{col}" """
        )
        for col in CATEGORICAL_FEATURES
    ]

    selected_columns = ", ".join(

        numeric_sql

        + categorical_sql

        + ["high_severity"]

    )

    schema = {

        **{
            col: pl.Float64
            for col in NUMERIC_FEATURES
        },

        **{
            col: pl.String
            for col in CATEGORICAL_FEATURES
        },

        TARGET: pl.Int64

    }

    frames = []

    for label, quota in quotas.items():

        sql = f"""
            SELECT
                {selected_columns}

            FROM accidents

            WHERE year BETWEEN ? AND ?
            AND high_severity = ?

            ORDER BY
                HASH(
                    accident_id
                    || ':'
                    || CAST(? AS VARCHAR)
                ),
                accident_id

            LIMIT ?
        """

        rows = con.execute(

            sql,

            [
                year_min,
                year_max,
                label,
                RANDOM_STATE,
                quota
            ]

        ).fetchall()

        frame = pl.DataFrame(

            rows,

            schema=schema,

            orient="row",

            strict=False

        )

        frames.append(frame)

    dataset = pl.concat(frames)

    # Mengacak urutan sampel dalam split
    dataset = dataset.sample(

        fraction=1.0,

        shuffle=True,

        seed=RANDOM_STATE

    )

    distribution_rows = (

        dataset

        .group_by(TARGET)

        .agg(
            pl.len().alias("jumlah")
        )

        .sort(TARGET)

    )

    distribution = {

        int(row[TARGET]): int(row["jumlah"])

        for row in distribution_rows.to_dicts()

    }

    print(f"Data awal  : {total:,}")

    print(f"Data sampel: {dataset.height:,}")

    print(distribution_rows)

    metadata = {

        "year_min": year_min,

        "year_max": year_max,

        "original_rows": total,

        "sampled_rows": dataset.height,

        "original_distribution": counts,

        "sample_distribution": distribution

    }

    return dataset, metadata


# ==========================================
# 4. TEMPORAL SPLIT
# ==========================================

print("\n[1/5] Menyiapkan train, validation dan test...")

try:

    train_df, train_info = sample_dataset(

        2016,

        2020,

        TRAIN_SAMPLE,

        "TRAIN"

    )

    validation_df, validation_info = sample_dataset(

        2021,

        2021,

        VALIDATION_SAMPLE,

        "VALIDATION"

    )

    test_df, test_info = sample_dataset(

        2022,

        2023,

        TEST_SAMPLE,

        "TEST"

    )

finally:

    con.close()


# ==========================================
# 5. PEMISAHAN FITUR DAN TARGET
# ==========================================

def prepare_xy(df):

    numeric = (

        df

        .select(NUMERIC_FEATURES)

        .to_numpy()

    )

    categorical = (

        df

        .select(CATEGORICAL_FEATURES)

        .to_numpy()

    )

    X = np.empty(

        (
            df.height,
            len(FEATURES)
        ),

        dtype=object

    )

    X[:, :len(NUMERIC_FEATURES)] = numeric

    X[:, len(NUMERIC_FEATURES):] = categorical

    y = (

        df[TARGET]

        .to_numpy()

        .astype(np.int32)

    )

    return X, y


X_train, y_train = prepare_xy(
    train_df
)

X_validation, y_validation = prepare_xy(
    validation_df
)

X_test, y_test = prepare_xy(
    test_df
)

del train_df
del validation_df
del test_df

print("\n=== UKURAN DATA ===")

print("Training  :", X_train.shape)
print("Validation:", X_validation.shape)
print("Testing   :", X_test.shape)


# ==========================================
# 6. PREPROCESSING MACHINE LEARNING
# ==========================================

def create_preprocessor():

    numeric_indices = list(
        range(len(NUMERIC_FEATURES))
    )

    categorical_indices = list(
        range(
            len(NUMERIC_FEATURES),
            len(FEATURES)
        )
    )

    numeric_pipeline = Pipeline([

        (
            "imputer",
            SimpleImputer(
                strategy="median",
                add_indicator=True
            )
        ),

        (
            "scaler",
            StandardScaler()
        )

    ])

    categorical_pipeline = Pipeline([

        (
            "encoder",

            OneHotEncoder(

                handle_unknown="ignore",

                min_frequency=20,

                sparse_output=True

            )

        )

    ])

    return ColumnTransformer(

        transformers=[

            (
                "numeric",

                numeric_pipeline,

                numeric_indices

            ),

            (
                "categorical",

                categorical_pipeline,

                categorical_indices

            )

        ],

        remainder="drop"

    )


# ==========================================
# 7. DEFINISI MODEL
# ==========================================

models = {

    "dummy_classifier":

        DummyClassifier(

            strategy="most_frequent",

            random_state=RANDOM_STATE

        ),

    "logistic_regression":

        LogisticRegression(

            max_iter=1000,

            solver="liblinear",

            class_weight="balanced",

            random_state=RANDOM_STATE

        ),

    "decision_tree":

        DecisionTreeClassifier(

            max_depth=12,

            min_samples_leaf=50,

            class_weight="balanced",

            random_state=RANDOM_STATE

        )

}


# ==========================================
# 8. FUNGSI EVALUASI
# ==========================================

def evaluate_model(
    model,
    X,
    y
):

    predictions = model.predict(X)

    positive_index = list(
        model.classes_
    ).index(1)

    probabilities = (

        model.predict_proba(X)

        [:, positive_index]

    )

    return {

        "accuracy": round(
            float(
                accuracy_score(y, predictions)
            ),
            4
        ),

        "precision": round(
            float(
                precision_score(
                    y,
                    predictions,
                    zero_division=0
                )
            ),
            4
        ),

        "recall": round(
            float(
                recall_score(
                    y,
                    predictions,
                    zero_division=0
                )
            ),
            4
        ),

        "f1_score": round(
            float(
                f1_score(
                    y,
                    predictions,
                    zero_division=0
                )
            ),
            4
        ),

        "roc_auc": round(
            float(
                roc_auc_score(
                    y,
                    probabilities
                )
            ),
            4
        ),

        "average_precision": round(
            float(
                average_precision_score(
                    y,
                    probabilities
                )
            ),
            4
        ),

        "confusion_matrix":

            confusion_matrix(

                y,

                predictions,

                labels=[0, 1]

            ).tolist()

    }


# ==========================================
# 9. TRAINING DAN VALIDATION
# ==========================================

print("\n[2/5] Melatih model...")

trained_models = {}

validation_results = {}

for model_name, estimator in models.items():

    print("\nTraining:", model_name)

    model_start = time.perf_counter()

    pipeline = Pipeline([

        (
            "preprocessing",

            create_preprocessor()

        ),

        (
            "classifier",

            estimator

        )

    ])

    # Preprocessing dan training hanya
    # menggunakan data training
    pipeline.fit(

        X_train,

        y_train

    )

    validation_metrics = evaluate_model(

        pipeline,

        X_validation,

        y_validation

    )

    validation_metrics["training_seconds"] = round(

        time.perf_counter() - model_start,

        2

    )

    trained_models[model_name] = pipeline

    validation_results[model_name] = (
        validation_metrics
    )

    print(

        f"Validation F1-score: "
        f"{validation_metrics['f1_score']:.4f}"

    )

    print(

        f"Validation ROC-AUC : "
        f"{validation_metrics['roc_auc']:.4f}"

    )


# ==========================================
# 10. PEMILIHAN MODEL TERBAIK
# ==========================================

print("\n[3/5] Memilih model terbaik...")

# Model terbaik dipilih berdasarkan
# F1-score pada validation set,
# bukan berdasarkan test set

best_model_name = max(

    validation_results,

    key=lambda name: (

        validation_results[name]["f1_score"],

        validation_results[name]["roc_auc"]

    )

)

best_model = trained_models[
    best_model_name
]

print("Model terbaik:", best_model_name)

print(

    "Validation F1-score:",

    validation_results[best_model_name]["f1_score"]

)


# ==========================================
# 11. EVALUASI TEST SET
# ==========================================

print("\n[4/5] Mengevaluasi test set...")

test_results = {}

comparison_rows = []

for model_name, pipeline in trained_models.items():

    metrics = evaluate_model(

        pipeline,

        X_test,

        y_test

    )

    test_results[model_name] = metrics

    comparison_rows.append({

        "model": model_name,

        "accuracy": metrics["accuracy"],

        "precision": metrics["precision"],

        "recall": metrics["recall"],

        "f1_score": metrics["f1_score"],

        "roc_auc": metrics["roc_auc"]

    })

comparison = pl.DataFrame(

    comparison_rows

).sort(

    "f1_score",

    descending=True

)

print("\n=== PERBANDINGAN MODEL - TEST SET ===")

print(comparison)

print("\n=== CONFUSION MATRIX MODEL TERPILIH ===")

print(

    np.array(

        test_results[best_model_name][
            "confusion_matrix"
        ]

    )

)


# ==========================================
# 12. SIMPAN ARTIFACT MODEL
# ==========================================

print("\n[5/5] Menyimpan artifact model...")

model_path = (
    OUTPUT_DIR / "best_model.joblib"
)

joblib.dump(

    {

        "pipeline": best_model,

        "model_name": best_model_name,

        "features": FEATURES,

        "numeric_features": NUMERIC_FEATURES,

        "categorical_features": CATEGORICAL_FEATURES,

        "target": TARGET

    },

    model_path,

    compress=3

)


# ==========================================
# 13. SIMPAN HASIL EVALUASI
# ==========================================

elapsed = time.perf_counter() - start_time

results = {

    "project": "US Accidents Severity Classification",

    "created_at": datetime.now().isoformat(),

    "random_state": RANDOM_STATE,

    "target": TARGET,

    "target_definition": {

        "0": "Severity 1-2",

        "1": "Severity 3-4"

    },

    "sampling_method":

        "Proportional stratified sampling "
        "with deterministic hash",

    "numeric_features": NUMERIC_FEATURES,

    "categorical_features": CATEGORICAL_FEATURES,

    "data_splits": {

        "train": train_info,

        "validation": validation_info,

        "test": test_info

    },

    "selection_metric": "validation_f1_score",

    "best_model": best_model_name,

    "validation_results": validation_results,

    "test_results": test_results,

    "versions": {

        "duckdb": duckdb.__version__,

        "polars": pl.__version__,

        "numpy": np.__version__,

        "scikit_learn": sklearn.__version__

    },

    "total_seconds": round(elapsed, 2)

}

metrics_path = (
    OUTPUT_DIR / "metrics.json"
)

with open(

    metrics_path,

    "w",

    encoding="utf-8"

) as file:

    json.dump(

        results,

        file,

        indent=4

    )

print("\n" + "=" * 50)

print("MACHINE LEARNING SELESAI!")

print("=" * 50)

print("Model terbaik :", best_model_name)

print(

    "Test F1-score :",

    test_results[best_model_name]["f1_score"]

)

print(

    "Test ROC-AUC  :",

    test_results[best_model_name]["roc_auc"]

)

print("Model artifact:", model_path)

print("Metrics       :", metrics_path)

print(f"Total waktu   : {elapsed:.2f} detik")
