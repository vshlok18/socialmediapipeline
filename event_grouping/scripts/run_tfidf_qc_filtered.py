from pathlib import Path
import json
import re
import sys

import numpy as np
import pandas as pd
import joblib

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score, average_precision_score


# ---------------------------------------------------------
# 1. PATH CONFIGURATION
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_PATH = (
    PROJECT_ROOT
    / "event_grouping"
    / "data"
    / "pairs"
    / "assistant_qc_filtered_v1"
    / "post_pairs_assistant_qc_filtered_v1.csv"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "event_grouping"
    / "results"
    / "tfidf_qc_filtered_v1"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PAIR_OUTPUT = OUTPUT_DIR / "pair_similarity_tfidf_v1.csv"
METRICS_OUTPUT = OUTPUT_DIR / "tfidf_metrics_v1.json"
MODEL_OUTPUT = OUTPUT_DIR / "tfidf_vectorizer_v1.joblib"

# ---------------------------------------------------------
# 2. TEXT NORMALIZATION
# ---------------------------------------------------------

URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)


def normalize_text(text):
    """
    Minimal normalization:
    - Remove URLs
    - Normalize whitespace
    - Preserve multilingual words, hashtags and event terms
    """

    text = str(text)
    text = URL_PATTERN.sub(" ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# ---------------------------------------------------------
# 3. LOAD AND VALIDATE PAIR DATASET
# ---------------------------------------------------------

def main():

    print("=" * 65)
    print("TF-IDF + COSINE SIMILARITY BASELINE")
    print("=" * 65)

    if not INPUT_PATH.exists():
        raise FileNotFoundError(
            f"Input pair dataset not found: {INPUT_PATH}"
        )

    df = pd.read_csv(
        INPUT_PATH,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )

    required_columns = [
        "pair_id",
        "post_uid_a",
        "post_uid_b",
        "text_a",
        "text_b",
        "label",
        "pair_type",
        "label_provenance"
    ]

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    if df["pair_id"].duplicated().any():
        raise ValueError("Duplicate pair IDs detected.")

    if (df["post_uid_a"] == df["post_uid_b"]).any():
        raise ValueError("Self-pairs detected.")

    labels = pd.to_numeric(df["label"], errors="coerce")

    if labels.isna().any() or not labels.isin([0, 1]).all():
        raise ValueError("Invalid binary labels.")

    if set(df["pair_type"]) - {
        "positive", "negative", "hard_negative"
    }:
        raise ValueError("Unexpected pair types.")

    expected_labels = {
        "positive": 1,
        "negative": 0,
        "hard_negative": 0
    }

    for pair_type, expected_label in expected_labels.items():

        subset = df[df["pair_type"] == pair_type]

        if not (labels.loc[subset.index] == expected_label).all():
            raise ValueError(
                f"Label mismatch in pair type: {pair_type}"
            )

    # -----------------------------------------------------
    # 4. BUILD UNIQUE POST COLLECTION
    # -----------------------------------------------------

    post_text = {}

    for _, row in df.iterrows():

        for uid_column, text_column in [
            ("post_uid_a", "text_a"),
            ("post_uid_b", "text_b")
        ]:

            uid = row[uid_column]
            text = row[text_column]

            if uid in post_text:

                if post_text[uid] != text:
                    raise ValueError(
                        f"Conflicting source text for post {uid}"
                    )

            else:
                post_text[uid] = text

    post_ids = sorted(post_text.keys())

    normalized_texts = [
        normalize_text(post_text[uid])
        for uid in post_ids
    ]

    post_index = {
        uid: idx for idx, uid in enumerate(post_ids)
    }

    print(f"\nInput pairs: {len(df)}")
    print(f"Unique posts: {len(post_ids)}")

    # -----------------------------------------------------
    # 5. TF-IDF VECTORIZATION
    # -----------------------------------------------------

    vectorizer = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        lowercase=True,
        min_df=1,
        max_df=1.0,
        sublinear_tf=True,
        norm="l2",
        stop_words=None,
        token_pattern=r"(?u)\b\w\w+\b"
    )

    tfidf_matrix = vectorizer.fit_transform(normalized_texts)
    joblib.dump(vectorizer, MODEL_OUTPUT)

    print("Saved TF-IDF vectorizer:", MODEL_OUTPUT)

    print("\nTF-IDF configuration:")
    print("N-gram range: (1, 2)")
    print("Stopword removal: Disabled")
    print("Sublinear TF: Enabled")
    print("Vocabulary size:", len(vectorizer.vocabulary_))
    print("TF-IDF matrix shape:", tfidf_matrix.shape)

    zero_vectors = int(
        np.asarray(tfidf_matrix.getnnz(axis=1) == 0).sum()
    )

    print("Zero-vector posts:", zero_vectors)

    # -----------------------------------------------------
    # 6. COSINE SIMILARITY FOR EACH POST PAIR
    # -----------------------------------------------------

    indices_a = np.array([
        post_index[uid]
        for uid in df["post_uid_a"]
    ])

    indices_b = np.array([
        post_index[uid]
        for uid in df["post_uid_b"]
    ])

    # Both matrices contain corresponding rows.
    # Element-wise sparse multiplication computes
    # one cosine score per pair without creating
    # a large pair-by-pair similarity matrix.

    similarities = np.asarray(
        tfidf_matrix[indices_a]
        .multiply(tfidf_matrix[indices_b])
        .sum(axis=1)
    ).ravel()

    similarities = np.clip(similarities, 0.0, 1.0)

    df["tfidf_cosine_similarity"] = similarities

    # -----------------------------------------------------
    # 7. EXPLORATORY WEAK-LABEL EVALUATION
    # -----------------------------------------------------

    y_true = labels.astype(int).to_numpy()

    roc_auc = float(
        roc_auc_score(y_true, similarities)
    )

    avg_precision = float(
        average_precision_score(y_true, similarities)
    )

    # Similarity distribution by pair category

    distribution = {}

    for pair_type, group in df.groupby("pair_type"):

        scores = group["tfidf_cosine_similarity"]

        distribution[pair_type] = {
            "count": int(len(group)),
            "mean": float(scores.mean()),
            "median": float(scores.median()),
            "std": float(scores.std(ddof=0)),
            "min": float(scores.min()),
            "max": float(scores.max())
        }

    # -----------------------------------------------------
    # 8. SAVE PAIR SCORES
    # -----------------------------------------------------

    df.to_csv(
        PAIR_OUTPUT,
        index=False,
        encoding="utf-8-sig"
    )

    # -----------------------------------------------------
    # 9. SAVE METRICS AND EXPERIMENT CONFIGURATION
    # -----------------------------------------------------

    metrics = {
        "experiment": "TF-IDF + Cosine Similarity",
        "experiment_version": "1.0",

        "input_file": str(
            INPUT_PATH.relative_to(PROJECT_ROOT)
        ),

        "output_file": str(
            PAIR_OUTPUT.relative_to(PROJECT_ROOT)
        ),

        "dataset": {
            "total_pairs": int(len(df)),
            "unique_posts": int(len(post_ids)),
            "positive_pairs": int((y_true == 1).sum()),
            "negative_pairs": int((y_true == 0).sum()),
            "pair_type_counts": {
                str(k): int(v)
                for k, v in df["pair_type"].value_counts().items()
            }
        },

        "vectorizer": {
            "analyzer": "word",
            "ngram_range": [1, 2],
            "lowercase": True,
            "min_df": 1,
            "max_df": 1.0,
            "sublinear_tf": True,
            "norm": "l2",
            "stop_words": None,
            "url_removal": True,
            "unique_post_fit": True,
            "vocabulary_size": int(
                len(vectorizer.vocabulary_)
            )
        },

        "matrix": {
            "shape": list(tfidf_matrix.shape),
            "zero_vector_posts": zero_vectors
        },

        "weak_label_evaluation": {
            "roc_auc": roc_auc,
            "average_precision": avg_precision,
            "positive_prevalence": float(y_true.mean()),
            "pair_type_similarity_distribution": distribution
        },

        "evaluation_scope": {
            "label_source": "assistant_first_pass_weak_event_annotation",
            "evaluation_type": "exploratory_weak_label_agreement",
            "independent_gold_test_set": False,
            "train_test_split": None,
            "threshold_optimization": False,
            "warning": (
                "Metrics are descriptive agreement with assistant-generated "
                "weak labels. They are not verified event-matching accuracy "
                "or independent test performance."
            )
        }
    }

    with open(
        METRICS_OUTPUT,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(metrics, f, indent=4, ensure_ascii=False)

    # -----------------------------------------------------
    # 10. FINAL SUMMARY
    # -----------------------------------------------------

    print("\n" + "=" * 65)
    print("TF-IDF BASELINE COMPLETED")
    print("=" * 65)

    print(f"ROC-AUC (weak labels): {roc_auc:.4f}")
    print(f"Average Precision: {avg_precision:.4f}")

    print("\nSimilarity distributions:")

    for pair_type, values in distribution.items():

        print(
            f"{pair_type:15s} "
            f"Mean={values['mean']:.4f} "
            f"Median={values['median']:.4f}"
        )

    print("\nSaved files:")
    print(PAIR_OUTPUT)
    print(METRICS_OUTPUT)

    print("\nWARNING:")
    print(
        "These metrics represent exploratory agreement with weak labels, "
        "not human-verified research performance."
    )


if __name__ == "__main__":

    try:
        main()

    except Exception as exc:

        print(f"\nERROR: {exc}", file=sys.stderr)
        raise

