
from pathlib import Path
import pandas as pd
from sentence_transformers import SentenceTransformer


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "event_grouping" / "data" / "pairs"
    / "local_rebuild_check" / "post_pairs_weak_v1.csv"
)

MODEL_NAME = (
    "sentence-transformers/"
    "paraphrase-multilingual-MiniLM-L12-v2"
)


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("=" * 65)
    print("MULTILINGUAL SENTENCE-BERT MODEL INSPECTION")
    print("=" * 65)

    if not INPUT.exists():
        raise FileNotFoundError(f"Dataset not found: {INPUT}")

    df = pd.read_csv(
        INPUT,
        dtype=str,
        keep_default_na=False
    )

    # Build unique post collection
    posts = {}

    for _, row in df.iterrows():

        for uid_col, text_col in [
            ("post_uid_a", "text_a"),
            ("post_uid_b", "text_b")
        ]:

            uid = row[uid_col]
            text = row[text_col]

            if uid in posts and posts[uid] != text:
                raise ValueError(f"Conflicting text for post: {uid}")

            posts[uid] = text

    post_ids = sorted(posts.keys())
    texts = [posts[uid] for uid in post_ids]

    print("\nDATASET INFORMATION")
    print("Total pairs:", len(df))
    print("Unique posts:", len(texts))

    # Load model on CPU
    print("\nLoading Sentence-BERT model...")
    print("Model:", MODEL_NAME)

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu"
    )

    print("\nMODEL DETAILS")
    print("Device:", model.device)
    print(
        "Embedding dimension:",
        model.get_sentence_embedding_dimension()
    )
    print("Maximum sequence length:", model.max_seq_length)

    # --------------------------------------------------
    # TOKEN LENGTH ANALYSIS
    # --------------------------------------------------

    tokenizer = model[0].tokenizer

    lengths = []

    for text in texts:

        encoded = tokenizer(
            text,
            add_special_tokens=True,
            truncation=False
        )

        lengths.append(len(encoded["input_ids"]))

    lengths = pd.Series(lengths)

    limit = model.max_seq_length

    over_limit = int((lengths > limit).sum())

    print("\nTOKEN LENGTH ANALYSIS")
    print("Minimum tokens:", int(lengths.min()))
    print("Median tokens:", float(lengths.median()))
    print("Mean tokens:", round(float(lengths.mean()), 2))
    print("95th percentile:", float(lengths.quantile(0.95)))
    print("Maximum tokens:", int(lengths.max()))

    print(f"\nPosts exceeding {limit} tokens:", over_limit)

    print(
        "Percentage exceeding limit:",
        round(100 * over_limit / len(lengths), 2),
        "%"
    )

    # Show the longest posts
    longest_indices = lengths.nlargest(5).index

    print("\nTOP 5 LONGEST POSTS")

    for idx in longest_indices:
        print(
            f"Post ID: {post_ids[idx]} | "
            f"Tokens: {int(lengths.iloc[idx])}"
        )

    print("\nMODEL INSPECTION COMPLETED")


if __name__ == "__main__":
    main()
