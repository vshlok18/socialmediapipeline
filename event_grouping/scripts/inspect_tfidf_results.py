from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "event_grouping" / "results" /
    "tfidf_baseline_v1" / "pair_similarity_tfidf_v1.csv"
)

OUTPUT = INPUT.parent / "tfidf_error_analysis_v1.csv"

df = pd.read_csv(INPUT, dtype=str, keep_default_na=False)
df["tfidf_cosine_similarity"] = pd.to_numeric(
    df["tfidf_cosine_similarity"], errors="raise"
)

print("\n========== SIMILARITY DISTRIBUTION ==========")

print(
    df.groupby("pair_type")["tfidf_cosine_similarity"]
    .agg(["count", "mean", "median", "std", "min", "max"])
    .round(4).to_string()
)

print("\n========== HARD-NEGATIVE REASONS ==========")

if "hard_negative_reason" in df.columns:
    hard = df[df["pair_type"] == "hard_negative"]

    print(
        hard.groupby("hard_negative_reason")["tfidf_cosine_similarity"]
        .agg(["count", "mean", "median"])
        .round(4).to_string()
    )

columns = [
    "pair_id", "pair_type", "event_name_a", "event_name_b",
    "tfidf_cosine_similarity", "text_a", "text_b"
]

def show_examples(title, subset):
    print(f"\n========== {title} ==========")

    for _, row in subset[columns].iterrows():
        print("\nPair:", row["pair_id"])
        print("Events:", row["event_name_a"], "VS", row["event_name_b"])
        print("Similarity:", row["tfidf_cosine_similarity"])
        print("Post A:", row["text_a"][:350])
        print("Post B:", row["text_b"][:350])

# Highest similarity among hard negatives
show_examples(
    "TOP 10 HARD NEGATIVES (POTENTIAL FALSE MATCHES)",
    df[df["pair_type"] == "hard_negative"]
      .nlargest(10, "tfidf_cosine_similarity")
)

# Lowest similarity among positive pairs
show_examples(
    "BOTTOM 10 POSITIVES (POTENTIAL MISSED MATCHES)",
    df[df["pair_type"] == "positive"]
      .nsmallest(10, "tfidf_cosine_similarity")
)

# Highest similarity among ordinary negatives
show_examples(
    "TOP 10 ORDINARY NEGATIVES",
    df[df["pair_type"] == "negative"]
      .nlargest(10, "tfidf_cosine_similarity")
)

# Save the full diagnostic examples
examples = pd.concat([
    df[df["pair_type"] == "hard_negative"].nlargest(20, "tfidf_cosine_similarity"),
    df[df["pair_type"] == "positive"].nsmallest(20, "tfidf_cosine_similarity"),
    df[df["pair_type"] == "negative"].nlargest(20, "tfidf_cosine_similarity")
]).drop_duplicates("pair_id")

examples.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

print("\nDiagnostic examples saved to:", OUTPUT)
