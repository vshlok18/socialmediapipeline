from pathlib import Path
import sys
import pandas as pd

path = Path(
    "event_grouping/data/pairs/local_rebuild_check/post_pairs_weak_v1.csv"
)

if not path.exists():
    raise FileNotFoundError(f"Pair dataset not found: {path}")

df = pd.read_csv(path, dtype=str, keep_default_na=False)

expected_counts = {
    "positive": 2327,
    "negative": 5148,
    "hard_negative": 741,
}

checks = []

def check(name, condition, detail=""):
    passed = bool(condition)
    checks.append((name, passed, detail))
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name}" + (f" -- {detail}" if detail else ""))

required = [
    "pair_id", "post_uid_a", "post_uid_b",
    "event_id_a", "event_id_b", "text_a", "text_b",
    "label", "pair_type", "hard_negative_reason",
    "human_gold_status_a", "human_gold_status_b",
    "eligible_for_final_test_set_a",
    "eligible_for_final_test_set_b",
    "label_provenance", "split",
]

check(
    "Required columns",
    set(required).issubset(df.columns),
    f"{len(df.columns)} columns found"
)

if not set(required).issubset(df.columns):
    sys.exit(1)

labels = pd.to_numeric(df["label"], errors="coerce")
counts = df["pair_type"].value_counts().to_dict()

check("Total row count", len(df) == 8216, f"{len(df)} rows")
check(
    "Pair category counts",
    counts == expected_counts,
    str(counts)
)
check("Labels are binary", labels.isin([0, 1]).all())

check(
    "Positive pairs have matching event IDs",
    (df.loc[df["pair_type"] == "positive", "event_id_a"] ==
     df.loc[df["pair_type"] == "positive", "event_id_b"]).all()
)

negative = df[df["pair_type"].isin(["negative", "hard_negative"])]

check(
    "Negative pairs have different event IDs",
    (negative["event_id_a"] != negative["event_id_b"]).all()
)

expected_labels = {
    "positive": "1",
    "negative": "0",
    "hard_negative": "0",
}

check(
    "Pair type and label consistency",
    all(
        (df.loc[df["pair_type"] == kind, "label"] == label).all()
        for kind, label in expected_labels.items()
    )
)

check("Pair IDs are unique", df["pair_id"].is_unique)
check(
    "No repeated unordered post pairs",
    not df.apply(
        lambda r: tuple(sorted((r["post_uid_a"], r["post_uid_b"])),),
        axis=1
    ).duplicated().any()
)

check(
    "No self-pairs",
    (df["post_uid_a"] != df["post_uid_b"]).all()
)

check(
    "No blank post text",
    df["text_a"].str.strip().ne("").all()
    and df["text_b"].str.strip().ne("").all()
)

check(
    "All posts are marked not human verified",
    (df["human_gold_status_a"] == "NOT_HUMAN_VERIFIED").all()
    and (df["human_gold_status_b"] == "NOT_HUMAN_VERIFIED").all()
)

check(
    "No post eligible for final test",
    (df["eligible_for_final_test_set_a"] == "NO").all()
    and (df["eligible_for_final_test_set_b"] == "NO").all()
)

check(
    "No train/test split assigned",
    (df["split"] == "UNASSIGNED_WEAK_LABELS").all()
)

check(
    "All pairs retain weak-label provenance",
    (df["label_provenance"] ==
     "assistant_first_pass_weak_event_annotation").all()
)

check(
    "Both posts are from Twitter",
    (df["platform_a"] == "twitter").all()
    and (df["platform_b"] == "twitter").all()
)

unique_posts = set(df["post_uid_a"]) | set(df["post_uid_b"])

print("\n--- DATASET SUMMARY ---")
print("Total pairs:", len(df))
print("Unique source posts:", len(unique_posts))
print("Positive pairs:", (df["pair_type"] == "positive").sum())
print("Ordinary negatives:", (df["pair_type"] == "negative").sum())
print("Hard negatives:", (df["pair_type"] == "hard_negative").sum())

print("\n--- HARD-NEGATIVE EVENT COMBINATIONS ---")
hard = df[df["pair_type"] == "hard_negative"].copy()

event_pairs = hard.apply(
    lambda r: " vs ".join(sorted((r["event_id_a"], r["event_id_b"]))),
    axis=1
)

print(event_pairs.value_counts().to_string())

failed = [name for name, passed, _ in checks if not passed]

print("\n--- AUDIT RESULT ---")
if failed:
    print("FAILED CHECKS:", failed)
    sys.exit(1)
else:
    print(f"ALL {len(checks)} CHECKS PASSED.")
