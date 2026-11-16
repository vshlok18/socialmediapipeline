from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd


# =========================================================
# PATH CONFIGURATION
# =========================================================

ROOT = Path(__file__).resolve().parents[2]

PAIR_INPUT = (
    ROOT / "event_grouping" / "data" / "pairs"
    / "post_pairs_weak_v1.csv"
)

QC_INPUT = (
    ROOT / "event_grouping" / "data" / "annotations"
    / "assistant_qc_v1"
    / "assistant_manual_review_posts_v1.csv"
)

OUTPUT_DIR = (
    ROOT / "event_grouping" / "data" / "pairs"
    / "assistant_qc_filtered_v1"
)

CLEAN_OUTPUT = OUTPUT_DIR / "post_pairs_assistant_qc_filtered_v1.csv"
EXCLUDED_OUTPUT = OUTPUT_DIR / "post_pairs_assistant_qc_excluded_v1.csv"
HOLD_OUTPUT = OUTPUT_DIR / "post_pairs_assistant_qc_hold_v1.csv"
AUDIT_OUTPUT = OUTPUT_DIR / "pair_qc_filter_audit_v1.csv"
SUMMARY_OUTPUT = OUTPUT_DIR / "pair_qc_filter_summary_v1.json"

EXCLUDE = "EXCLUDE_FROM_SINGLE_EVENT_PAIRS"
HOLD = "HOLD_FOR_SOURCE_OR_MEDIA_CHECK"

ALLOWED_ACTIONS = {EXCLUDE, HOLD}


# =========================================================
# HELPERS
# =========================================================

def unique_posts(df):

    if df.empty:
        return 0

    return len(
        set(df["post_uid_a"]) |
        set(df["post_uid_b"])
    )


def value_counts_dict(series):

    return {
        str(k): int(v)
        for k, v in series.value_counts(dropna=False).items()
    }


def describe(df):

    return {
        "pair_rows": int(len(df)),
        "unique_posts": unique_posts(df),
        "pair_type_counts": value_counts_dict(df["pair_type"]),
        "label_counts": value_counts_dict(df["label"])
    }


# =========================================================
# MAIN
# =========================================================

def main():

    print("=" * 68)
    print("ASSISTANT QC FILTER — WEAK EXPLORATORY PAIRS")
    print("=" * 68)

    # -----------------------------------------------------
    # 1. Check input files
    # -----------------------------------------------------

    for path in [PAIR_INPUT, QC_INPUT]:

        if not path.exists():
            raise FileNotFoundError(
                f"Required input file not found: {path}"
            )

    pairs = pd.read_csv(
        PAIR_INPUT,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )

    qc = pd.read_csv(
        QC_INPUT,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )

    required_pairs = {
        "pair_id",
        "post_uid_a",
        "post_uid_b",
        "pair_type",
        "label"
    }

    required_qc = {
        "post_uid",
        "pair_generation_action"
    }

    missing_pairs = required_pairs - set(pairs.columns)
    missing_qc = required_qc - set(qc.columns)

    if missing_pairs:
        raise ValueError(
            f"Missing pair columns: {sorted(missing_pairs)}"
        )

    if missing_qc:
        raise ValueError(
            f"Missing QC columns: {sorted(missing_qc)}"
        )

    if pairs.empty or qc.empty:
        raise ValueError("An input dataset is empty.")

    if pairs["pair_id"].duplicated().any():
        raise ValueError("Duplicate pair_id found.")

    if qc["post_uid"].duplicated().any():
        raise ValueError("Duplicate post_uid found in QC file.")

    qc["pair_generation_action"] = (
        qc["pair_generation_action"].str.strip()
    )

    unknown = (
        set(qc["pair_generation_action"]) - ALLOWED_ACTIONS
    )

    if unknown:
        raise ValueError(
            f"Unexpected QC actions: {sorted(unknown)}"
        )

    print("\nINPUT VALIDATION")
    print("Original pairs:", len(pairs))
    print("QC-reviewed posts:", len(qc))

    print("\nQC ACTION COUNTS")

    print(
        qc["pair_generation_action"]
        .value_counts()
        .to_string()
    )

    # -----------------------------------------------------
    # 2. Build post-level action mapping
    # -----------------------------------------------------

    action_map = dict(
        zip(qc["post_uid"], qc["pair_generation_action"])
    )

    original_posts = (
        set(pairs["post_uid_a"]) |
        set(pairs["post_uid_b"])
    )

    qc_posts = set(qc["post_uid"])

    missing_posts = qc_posts - original_posts

    if missing_posts:
        raise ValueError(
            "QC posts not found in original pair dataset: "
            f"{sorted(missing_posts)}"
        )

    action_a = (
        pairs["post_uid_a"]
        .map(action_map)
        .fillna("NOT_FLAGGED")
    )

    action_b = (
        pairs["post_uid_b"]
        .map(action_map)
        .fillna("NOT_FLAGGED")
    )

    exclude_mask = (
        action_a.eq(EXCLUDE) |
        action_b.eq(EXCLUDE)
    )

    # Exclusion takes priority over hold.
    hold_mask = (
        ~exclude_mask &
        (action_a.eq(HOLD) | action_b.eq(HOLD))
    )

    retained_mask = ~exclude_mask & ~hold_mask

    retained = pairs.loc[retained_mask].copy()
    excluded = pairs.loc[exclude_mask].copy()
    held = pairs.loc[hold_mask].copy()

    # -----------------------------------------------------
    # 3. Create full audit ledger
    # -----------------------------------------------------

    audit = pairs.copy()

    audit["qc_action_a"] = action_a.to_numpy()
    audit["qc_action_b"] = action_b.to_numpy()

    audit["qc_filter_status"] = "RETAINED_EXPLORATORY"

    audit.loc[
        exclude_mask, "qc_filter_status"
    ] = "EXCLUDED_FLAGGED_POST"

    audit.loc[
        hold_mask, "qc_filter_status"
    ] = "HOLD_SOURCE_OR_MEDIA_CHECK"

    # -----------------------------------------------------
    # 4. Integrity checks
    # -----------------------------------------------------

    total = len(retained) + len(excluded) + len(held)

    if total != len(pairs):
        raise RuntimeError("Partition row-count check failed.")

    retained_ids = set(retained["pair_id"])
    excluded_ids = set(excluded["pair_id"])
    held_ids = set(held["pair_id"])
    original_ids = set(pairs["pair_id"])

    if retained_ids & excluded_ids:
        raise RuntimeError("Retained/excluded pair overlap.")

    if retained_ids & held_ids:
        raise RuntimeError("Retained/held pair overlap.")

    if excluded_ids & held_ids:
        raise RuntimeError("Excluded/held pair overlap.")

    if retained_ids | excluded_ids | held_ids != original_ids:
        raise RuntimeError("Some original pair IDs are missing.")

    retained_posts = (
        set(retained["post_uid_a"]) |
        set(retained["post_uid_b"])
    )

    if retained_posts & qc_posts:
        raise RuntimeError(
            "A QC-flagged post remains in retained pairs."
        )

    print("\nINTEGRITY CHECKS")
    print("[PASS] All original pair IDs accounted for.")
    print("[PASS] No pair overlaps between output groups.")
    print("[PASS] No QC-flagged posts remain in retained pairs.")

    # -----------------------------------------------------
    # 5. Save separate outputs
    # -----------------------------------------------------

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    retained.to_csv(
        CLEAN_OUTPUT, index=False, encoding="utf-8-sig"
    )

    excluded.to_csv(
        EXCLUDED_OUTPUT, index=False, encoding="utf-8-sig"
    )

    held.to_csv(
        HOLD_OUTPUT, index=False, encoding="utf-8-sig"
    )

    audit.to_csv(
        AUDIT_OUTPUT, index=False, encoding="utf-8-sig"
    )

    summary = {

        "experiment": "assistant_qc_filter_v1",

        "original_dataset_modified": False,

        "human_gold_status": "NOT_HUMAN_VERIFIED",

        "qc_overlay_status":
            "ASSISTANT_REVIEW_PENDING_HUMAN_QC",

        "qc_reviewed_posts": int(len(qc)),

        "qc_action_counts":
            value_counts_dict(qc["pair_generation_action"]),

        "partition": {

            "original": describe(pairs),

            "retained_exploratory": describe(retained),

            "excluded_flagged_posts": describe(excluded),

            "held_for_source_or_media_check": describe(held)
        },

        "partition_rule": (
            "Exclude takes priority. Otherwise hold if either "
            "post has a HOLD action. Retain only unflagged pairs."
        ),

        "warning": (
            "Retained data remains assistant-labelled weak "
            "exploratory data, not human-verified ground truth."
        )
    }

    with open(
        SUMMARY_OUTPUT,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            summary,
            f,
            indent=4,
            ensure_ascii=False
        )

    # -----------------------------------------------------
    # 6. Final report
    # -----------------------------------------------------

    print("\n" + "=" * 68)
    print("QC FILTER SUMMARY")
    print("=" * 68)

    print("Original pairs:", len(pairs))
    print("Retained exploratory pairs:", len(retained))
    print("Excluded pairs:", len(excluded))
    print("Held pairs:", len(held))
    print("Partition total:", total)

    print("\nRETAINED PAIR TYPES")

    print(
        retained["pair_type"]
        .value_counts()
        .to_string()
    )

    print("\nUNIQUE POSTS")

    print("Original:", unique_posts(pairs))
    print("Retained:", unique_posts(retained))
    print("Excluded:", unique_posts(excluded))
    print("Held:", unique_posts(held))

    print("\nOUTPUT DIRECTORY:")
    print(OUTPUT_DIR)

    print("\nALL QC PARTITION CHECKS PASSED.")
    print("Original pair dataset was not modified.")
    print("Retained data is still weak-label exploratory data.")


if __name__ == "__main__":

    try:
        main()

    except Exception as error:

        print(f"\nERROR: {error}", file=sys.stderr)
        raise
