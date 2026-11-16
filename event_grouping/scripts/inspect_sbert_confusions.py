
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score


ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "event_grouping" / "results"
    / "sbert_baseline_v1"
    / "pair_similarity_sbert_v1.csv"
)

OUTPUT = (
    ROOT / "event_grouping" / "results"
    / "sbert_baseline_v1"
    / "major_confusion_examples_v1.csv"
)

TARGETS = {
    "US strikes vs Ever Lovely":
        "US strikes on 26 June versus",

    "Venezuela M4.9 vs earthquake sequence":
        "Related Venezuela seismic activity"
}


def main():

    df = pd.read_csv(INPUT, dtype=str, keep_default_na=False)

    df["label"] = pd.to_numeric(df["label"], errors="raise")

    df["sbert_cosine_similarity"] = pd.to_numeric(
        df["sbert_cosine_similarity"], errors="raise"
    )

    positives = df[df["pair_type"] == "positive"]

    positive_scores = positives["sbert_cosine_similarity"]

    print("\nPOSITIVE PAIR REFERENCE")
    print("Count:", len(positives))
    print("Mean:", round(positive_scores.mean(), 4))
    print("Median:", round(positive_scores.median(), 4))

    all_examples = []

    for name, pattern in TARGETS.items():

        hard = df[
            (df["pair_type"] == "hard_negative")
            & df["hard_negative_reason"].str.contains(
                pattern, regex=False
            )
        ].copy()

        if hard.empty:
            print("\nNo results found:", name)
            continue

        scores = pd.concat([
            positive_scores,
            hard["sbert_cosine_similarity"]
        ], ignore_index=True)

        labels = (
            [1] * len(positive_scores)
            + [0] * len(hard)
        )

        auc = roc_auc_score(labels, scores)
        ap = average_precision_score(labels, scores)

        prevalence = len(positives) / len(scores)

        print("\n" + "=" * 65)
        print(name)
        print("=" * 65)

        print("Hard-negative pairs:", len(hard))
        print("Hard-negative mean:", round(
            hard["sbert_cosine_similarity"].mean(), 4
        ))

        print("ROC-AUC:", round(auc, 4))
        print("Average Precision:", round(ap, 4))
        print("Positive prevalence:", round(prevalence, 4))
        print("AP lift:", round(ap - prevalence, 4))

        print("\nTOP 3 CONFUSING PAIRS")

        top = hard.nlargest(3, "sbert_cosine_similarity")

        for _, row in top.iterrows():

            print("\nPair ID:", row["pair_id"])
            print("Similarity:", round(
                row["sbert_cosine_similarity"], 4
            ))

            print("Event A:", row["event_name_a"])
            print("Event B:", row["event_name_b"])

            print("POST A:", row["text_a"][:350])
            print("POST B:", row["text_b"][:350])

        hard["confusion_group"] = name
        all_examples.append(hard)

    if all_examples:

        pd.concat(
            all_examples,
            ignore_index=True
        ).to_csv(
            OUTPUT,
            index=False,
            encoding="utf-8-sig"
        )

        print("\nSaved:", OUTPUT)

    print("\nCONFUSION ANALYSIS COMPLETED")


if __name__ == "__main__":
    main()
