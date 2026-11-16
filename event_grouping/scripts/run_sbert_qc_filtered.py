
from pathlib import Path
import json
import re
import sys

import numpy as np
import pandas as pd
import torch

from sentence_transformers import SentenceTransformer
from sklearn.metrics import roc_auc_score, average_precision_score


# =========================================================
# 1. CONFIGURATION
# =========================================================

ROOT = Path(__file__).resolve().parents[2]

INPUT_PATH = (
    ROOT / "event_grouping" / "data" / "pairs"
    / "assistant_qc_filtered_v1" / "post_pairs_assistant_qc_filtered_v1.csv"
)

OUTPUT_DIR = (
    ROOT / "event_grouping" / "results"
    / "sbert_qc_filtered_v1"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_NAME = (
    "sentence-transformers/"
    "paraphrase-multilingual-MiniLM-L12-v2"
)

PAIR_OUTPUT = OUTPUT_DIR / "pair_similarity_sbert_v1.csv"
METRICS_OUTPUT = OUTPUT_DIR / "sbert_metrics_v1.json"
EMBEDDINGS_OUTPUT = OUTPUT_DIR / "post_embeddings_sbert_v1.npz"
MANIFEST_OUTPUT = OUTPUT_DIR / "post_embedding_manifest_v1.csv"

CHUNK_OVERLAP = 32
BATCH_SIZE = 16


# =========================================================
# 2. TEXT NORMALIZATION
# =========================================================

URL_PATTERN = re.compile(
    r"https?://\S+|www\.\S+",
    re.IGNORECASE
)


def normalize_text(text):

    text = str(text)
    text = URL_PATTERN.sub(" ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# =========================================================
# 3. BUILD UNIQUE POST COLLECTION
# =========================================================

def build_unique_posts(df):

    posts = {}

    for _, row in df.iterrows():

        for uid_col, text_col in [
            ("post_uid_a", "text_a"),
            ("post_uid_b", "text_b")
        ]:

            uid = row[uid_col]
            text = row[text_col]

            if uid in posts and posts[uid] != text:
                raise ValueError(
                    f"Conflicting text for post: {uid}"
                )

            posts[uid] = text

    return posts


# =========================================================
# 4. CHUNK LONG POSTS
# =========================================================

def create_chunks(text, tokenizer, max_seq_length):

    tokens = tokenizer.tokenize(text)

    if not tokens:
        raise ValueError("Post contains no usable tokens.")

    special_count = tokenizer.num_special_tokens_to_add(
        pair=False
    )

    # Leave four additional tokens as a safety margin
    chunk_size = min(
        122,
        max_seq_length - special_count - 4
    )

    if chunk_size <= CHUNK_OVERLAP:
        raise ValueError("Invalid chunk configuration.")

    stride = chunk_size - CHUNK_OVERLAP

    chunks = []
    weights = []

    for start in range(0, len(tokens), stride):

        token_window = tokens[start:start + chunk_size]

        chunk_text = tokenizer.convert_tokens_to_string(
            token_window
        )

        # Ensure the reconstructed chunk fits the model.
        # Trim a few tokens if decoding/re-tokenizing changes length.
        while token_window:

            check = tokenizer(
                chunk_text,
                add_special_tokens=True,
                truncation=False
            )

            if len(check["input_ids"]) <= max_seq_length:
                break

            token_window = token_window[:-1]

            chunk_text = tokenizer.convert_tokens_to_string(
                token_window
            )

        if not token_window:
            raise ValueError("Unable to create a valid chunk.")

        chunks.append(chunk_text)
        weights.append(len(token_window))

        if start + chunk_size >= len(tokens):
            break

    return chunks, weights, len(tokens)


# =========================================================
# 5. AGGREGATE CHUNK EMBEDDINGS
# =========================================================

def aggregate_embeddings(chunk_embeddings, weights):

    weights = np.asarray(weights, dtype=np.float32)

    # Token-weighted mean of chunk embeddings
    document_embedding = np.average(
        chunk_embeddings,
        axis=0,
        weights=weights
    )

    # L2 normalization
    norm = np.linalg.norm(document_embedding)

    if norm == 0:
        raise ValueError("Zero-norm document embedding.")

    document_embedding = document_embedding / norm

    return document_embedding.astype(np.float32)


# =========================================================
# 6. MAIN PIPELINE
# =========================================================

def main():

    print("=" * 70)
    print("MULTILINGUAL SENTENCE-BERT BASELINE")
    print("=" * 70)

    if not INPUT_PATH.exists():
        raise FileNotFoundError(INPUT_PATH)

    df = pd.read_csv(
        INPUT_PATH,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )

    required = [
        "pair_id", "post_uid_a", "post_uid_b",
        "text_a", "text_b", "label", "pair_type"
    ]

    missing = set(required) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    if df["pair_id"].duplicated().any():
        raise ValueError("Duplicate pair IDs found.")

    labels = pd.to_numeric(df["label"], errors="coerce")

    if labels.isna().any() or not labels.isin([0, 1]).all():
        raise ValueError("Invalid binary labels.")

    posts = build_unique_posts(df)

    post_ids = sorted(posts)

    texts = {
        uid: normalize_text(posts[uid])
        for uid in post_ids
    }

    print("\nDATASET")
    print("Input pairs:", len(df))
    print("Unique posts:", len(post_ids))

    # -----------------------------------------------------
    # LOAD MODEL
    # -----------------------------------------------------

    print("\nLoading model:", MODEL_NAME)
    print("Device: CPU")

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu"
    )

    tokenizer = model[0].tokenizer

    max_seq_length = model.max_seq_length
    embedding_dimension = model.get_embedding_dimension()

    print("\nMODEL DETAILS")
    print("Embedding dimension:", embedding_dimension)
    print("Maximum sequence length:", max_seq_length)
    print("Chunk overlap:", CHUNK_OVERLAP)

    # -----------------------------------------------------
    # GENERATE DOCUMENT EMBEDDINGS
    # -----------------------------------------------------

    post_embeddings = {}
    manifest = []

    total_chunks = 0

    for post_number, uid in enumerate(post_ids, start=1):

        text = texts[uid]

        chunks, weights, token_count = create_chunks(
            text,
            tokenizer,
            max_seq_length
        )

        # Encode all chunks belonging to one post
        chunk_embeddings = model.encode(
            chunks,
            batch_size=BATCH_SIZE,
            convert_to_numpy=True,
            normalize_embeddings=False,
            show_progress_bar=False
        )

        final_embedding = aggregate_embeddings(
            chunk_embeddings,
            weights
        )

        post_embeddings[uid] = final_embedding

        total_chunks += len(chunks)

        manifest.append({
            "post_uid": uid,
            "original_token_count": token_count,
            "chunk_count": len(chunks),
            "embedding_dimension": embedding_dimension
        })

        if post_number % 20 == 0 or post_number == len(post_ids):

            print(
                f"Processed posts: {post_number}/{len(post_ids)}"
            )

    # -----------------------------------------------------
    # CREATE EMBEDDING MATRIX
    # -----------------------------------------------------

    embedding_matrix = np.vstack([
        post_embeddings[uid]
        for uid in post_ids
    ])

    if embedding_matrix.shape != (
        len(post_ids), embedding_dimension
    ):
        raise ValueError("Unexpected embedding matrix shape.")

    if not np.isfinite(embedding_matrix).all():
        raise ValueError("Non-finite embedding values.")

    # Check vector norms after aggregation
    norms = np.linalg.norm(embedding_matrix, axis=1)

    if not np.allclose(norms, 1.0, atol=1e-5):
        raise ValueError("Some embeddings are not normalized.")

    post_index = {
        uid: index
        for index, uid in enumerate(post_ids)
    }

    # -----------------------------------------------------
    # COSINE SIMILARITY FOR ALL PAIRS
    # -----------------------------------------------------

    indices_a = np.array([
        post_index[uid]
        for uid in df["post_uid_a"]
    ])

    indices_b = np.array([
        post_index[uid]
        for uid in df["post_uid_b"]
    ])

    # Since document vectors are L2 normalized,
    # their dot product is cosine similarity.

    similarities = np.sum(
        embedding_matrix[indices_a] *
        embedding_matrix[indices_b],
        axis=1
    )

    # Preserve the natural cosine range [-1, 1].
    similarities = np.clip(similarities, -1.0, 1.0)

    df["sbert_cosine_similarity"] = similarities

    # -----------------------------------------------------
    # EXPLORATORY WEAK-LABEL EVALUATION
    # -----------------------------------------------------

    y_true = labels.astype(int).to_numpy()

    roc_auc = float(
        roc_auc_score(y_true, similarities)
    )

    average_precision = float(
        average_precision_score(y_true, similarities)
    )

    distribution = {}

    for pair_type, group in df.groupby("pair_type"):

        scores = group["sbert_cosine_similarity"]

        distribution[pair_type] = {
            "count": int(len(group)),
            "mean": float(scores.mean()),
            "median": float(scores.median()),
            "std": float(scores.std(ddof=0)),
            "min": float(scores.min()),
            "max": float(scores.max())
        }

    # -----------------------------------------------------
    # SAVE OUTPUTS
    # -----------------------------------------------------

    df.to_csv(
        PAIR_OUTPUT,
        index=False,
        encoding="utf-8-sig"
    )

    np.savez_compressed(
        EMBEDDINGS_OUTPUT,
        post_ids=np.asarray(post_ids),
        embeddings=embedding_matrix
    )

    pd.DataFrame(manifest).to_csv(
        MANIFEST_OUTPUT,
        index=False,
        encoding="utf-8-sig"
    )

    metrics = {

        "experiment": "Multilingual Sentence-BERT",
        "experiment_version": "1.0",

        "model_name": MODEL_NAME,
        "device": str(model.device),

        "dataset": {
            "total_pairs": int(len(df)),
            "unique_posts": len(post_ids),
            "total_chunks": total_chunks,
            "pair_type_counts": {
                str(k): int(v)
                for k, v in df["pair_type"].value_counts().items()
            }
        },

        "embedding": {
            "dimension": embedding_dimension,
            "max_sequence_length": max_seq_length,
            "chunk_overlap": CHUNK_OVERLAP,
            "chunk_aggregation": "token_weighted_mean",
            "normalization": "L2",
            "embedding_shape": list(embedding_matrix.shape)
        },

        "weak_label_evaluation": {
            "roc_auc": roc_auc,
            "average_precision": average_precision,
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
                "Results represent exploratory agreement with weak labels, "
                "not human-verified event-matching performance."
            )
        }
    }

    with open(
        METRICS_OUTPUT,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            metrics,
            file,
            indent=4,
            ensure_ascii=False
        )

    # -----------------------------------------------------
    # FINAL SUMMARY
    # -----------------------------------------------------

    print("\n" + "=" * 70)
    print("SENTENCE-BERT BASELINE COMPLETED")
    print("=" * 70)

    print("Unique posts:", len(post_ids))
    print("Total chunks:", total_chunks)
    print("Embedding shape:", embedding_matrix.shape)

    print("\nROC-AUC (weak labels):", round(roc_auc, 4))
    print("Average Precision:", round(average_precision, 4))

    print("\nSIMILARITY DISTRIBUTION")

    for pair_type, values in distribution.items():

        print(
            f"{pair_type:15s} "
            f"Mean={values['mean']:.4f} "
            f"Median={values['median']:.4f}"
        )

    print("\nSAVED FILES")
    print(PAIR_OUTPUT)
    print(METRICS_OUTPUT)
    print(EMBEDDINGS_OUTPUT)
    print(MANIFEST_OUTPUT)

    print("\nWARNING: These are weak-label exploratory results.")


if __name__ == "__main__":

    try:
        main()

    except Exception as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        raise

