"""Generate an exploratory weakly labelled post-pair dataset for event grouping.

This script deliberately does not create train/validation/test splits. All labels in
its input annotation release are assistant first-pass labels, not human gold labels.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

LOGGER = logging.getLogger("generate_post_pairs")

POSITIVE_ROLE = "weak_positive_candidate_pending_QC"
NEGATIVE_ROLE = "weak_negative_candidate_pending_QC"

REQUIRED_ANNOTATION_COLUMNS = {
    "post_uid", "platform", "source_query", "created_at", "text",
    "assistant_primary_event_id", "assistant_primary_event_name",
    "review_confidence", "weak_training_role", "human_gold_status",
    "eligible_for_final_test_set", "annotation_stage",
}
REQUIRED_CATALOG_COLUMNS = {"event_id", "name", "relationship_notes"}

# Event pairs whose semantic/temporal proximity makes them useful hard negatives.
# Pair keys are stored in sorted order so lookup is independent of left/right order.
HARD_NEGATIVE_REASONS = {
    tuple(sorted(("EVT_003_US_STRIKES_IRAN_20260626",
                  "EVT_004_MV_EVER_LOVELY_ATTACK_20260625"))):
        "US strikes on 26 June versus the preceding 25 June Ever Lovely attack; causally related, distinct occurrences.",
    tuple(sorted(("EVT_004_MV_EVER_LOVELY_ATTACK_20260625",
                  "EVT_005_MT_KIKU_TANKER_ATTACK_20260627"))):
        "Ever Lovely attack versus the separate Kiku tanker attack.",
    tuple(sorted(("EVT_002_IPL_FINAL_RCB_GT_20260531",
                  "EVT_009_CLT20_RETURN_REPORT_20260616"))):
        "IPL final occurrence versus separate reporting about a possible CLT20 return.",
    tuple(sorted(("EVT_001_VENEZUELA_EARTHQUAKE_SEQUENCE_20260624",
                  "EVT_001A_VENEZUELA_M49_QUAKE_20260626"))):
        "Related Venezuela seismic activity, but the 26 June M4.9 tremor is a separate occurrence-level event.",
    tuple(sorted(("EVT_004_MV_EVER_LOVELY_ATTACK_20260625",
                  "EVT_007_MT_JALVEER_ENGINE_FIRE_20260611"))):
        "MT Jalveer 11 June engine-room fire versus the separate Ever Lovely attack.",
    tuple(sorted(("EVT_005_MT_KIKU_TANKER_ATTACK_20260627",
                  "EVT_007_MT_JALVEER_ENGINE_FIRE_20260611"))):
        "MT Jalveer 11 June engine-room fire versus the separate Kiku attack.",
    tuple(sorted(("EVT_004_MV_EVER_LOVELY_ATTACK_20260625",
                  "EVT_008_SETTEBELLO_TANKER_STRIKE_20260610"))):
        "Settebello 10 June strike versus the separate Ever Lovely attack.",
    tuple(sorted(("EVT_005_MT_KIKU_TANKER_ATTACK_20260627",
                  "EVT_008_SETTEBELLO_TANKER_STRIKE_20260610"))):
        "Settebello 10 June strike versus the separate Kiku attack.",
}

# The single-post hard-negative anchors EVT_007 and EVT_008 are paired only with
# the two tanker-attack event groups named in their annotation/catalog context.
ANCHOR_TARGET_EVENTS = {
    "EVT_007_MT_JALVEER_ENGINE_FIRE_20260611": {
        "EVT_004_MV_EVER_LOVELY_ATTACK_20260625",
        "EVT_005_MT_KIKU_TANKER_ATTACK_20260627",
    },
    "EVT_008_SETTEBELLO_TANKER_STRIKE_20260610": {
        "EVT_004_MV_EVER_LOVELY_ATTACK_20260625",
        "EVT_005_MT_KIKU_TANKER_ATTACK_20260627",
    },
    "EVT_009_CLT20_RETURN_REPORT_20260616": {
        "EVT_002_IPL_FINAL_RCB_GT_20260531",
    },
}

PAIR_COLUMNS = [
    "pair_id", "post_uid_a", "post_uid_b", "platform_a", "platform_b",
    "event_id_a", "event_id_b", "event_name_a", "event_name_b",
    "text_a", "text_b", "label", "pair_type", "hard_negative_reason",
    "source_query_a", "source_query_b", "created_at_a", "created_at_b",
    "review_confidence_a", "review_confidence_b", "weak_training_role_a",
    "weak_training_role_b", "human_gold_status_a", "human_gold_status_b",
    "eligible_for_final_test_set_a", "eligible_for_final_test_set_b",
    "label_provenance", "split",
]


def _clean_text(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _pair_id(uid_a: str, uid_b: str) -> str:
    left, right = sorted((uid_a, uid_b))
    digest = hashlib.sha256(f"{left}\x1f{right}".encode("utf-8")).hexdigest()[:16]
    return f"PAIR_{digest}"


def _event_pair(event_a: str, event_b: str) -> tuple[str, str]:
    return tuple(sorted((event_a, event_b)))


def _record_pair(row_a: pd.Series, row_b: pd.Series, label: int,
                 pair_type: str, reason: str = "") -> dict[str, Any]:
    # Canonical ordering makes pair IDs stable and prevents reversed duplicates.
    if str(row_a["post_uid"]) > str(row_b["post_uid"]):
        row_a, row_b = row_b, row_a

    event_a = str(row_a["assistant_primary_event_id"])
    event_b = str(row_b["assistant_primary_event_id"])
    if label == 1 and event_a != event_b:
        raise ValueError("Positive pair has different event IDs.")
    if label == 0 and event_a == event_b:
        raise ValueError("Negative pair has identical event IDs.")

    return {
        "pair_id": _pair_id(str(row_a["post_uid"]), str(row_b["post_uid"])),
        "post_uid_a": row_a["post_uid"],
        "post_uid_b": row_b["post_uid"],
        "platform_a": row_a["platform"],
        "platform_b": row_b["platform"],
        "event_id_a": event_a,
        "event_id_b": event_b,
        "event_name_a": row_a["assistant_primary_event_name"],
        "event_name_b": row_b["assistant_primary_event_name"],
        "text_a": _clean_text(row_a["text"]),
        "text_b": _clean_text(row_b["text"]),
        "label": int(label),
        "pair_type": pair_type,
        "hard_negative_reason": reason,
        "source_query_a": row_a["source_query"],
        "source_query_b": row_b["source_query"],
        "created_at_a": row_a["created_at"],
        "created_at_b": row_b["created_at"],
        "review_confidence_a": row_a["review_confidence"],
        "review_confidence_b": row_b["review_confidence"],
        "weak_training_role_a": row_a["weak_training_role"],
        "weak_training_role_b": row_b["weak_training_role"],
        "human_gold_status_a": row_a["human_gold_status"],
        "human_gold_status_b": row_b["human_gold_status"],
        "eligible_for_final_test_set_a": row_a["eligible_for_final_test_set"],
        "eligible_for_final_test_set_b": row_b["eligible_for_final_test_set"],
        "label_provenance": "assistant_first_pass_weak_event_annotation",
        "split": "UNASSIGNED_WEAK_LABELS",
    }


def load_inputs(annotation_path: Path, catalog_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not annotation_path.is_file():
        raise FileNotFoundError(f"Annotation CSV not found: {annotation_path}")
    if not catalog_path.is_file():
        raise FileNotFoundError(f"Event catalog CSV not found: {catalog_path}")

    annotations = pd.read_csv(annotation_path, keep_default_na=True)
    catalog = pd.read_csv(catalog_path, keep_default_na=True)

    missing_annotations = REQUIRED_ANNOTATION_COLUMNS - set(annotations.columns)
    missing_catalog = REQUIRED_CATALOG_COLUMNS - set(catalog.columns)
    if missing_annotations:
        raise ValueError(f"Annotation CSV is missing columns: {sorted(missing_annotations)}")
    if missing_catalog:
        raise ValueError(f"Event catalog CSV is missing columns: {sorted(missing_catalog)}")

    if annotations["post_uid"].isna().any():
        raise ValueError("Annotation CSV contains missing post_uid values.")
    if annotations["post_uid"].duplicated().any():
        duplicates = annotations.loc[annotations["post_uid"].duplicated(), "post_uid"].tolist()[:10]
        raise ValueError(f"Duplicate post_uid values found (first 10): {duplicates}")
    if annotations["text"].fillna("").astype(str).str.strip().eq("").any():
        raise ValueError("Annotation CSV contains blank post text; resolve before pair generation.")
    if catalog["event_id"].duplicated().any():
        raise ValueError("Event catalog contains duplicate event_id values.")

    return annotations, catalog


def build_pairs(annotations: pd.DataFrame, catalog: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    catalog_ids = set(catalog["event_id"].dropna().astype(str))
    if catalog["event_id"].isna().any():
        raise ValueError("Event catalog contains a missing event_id.")

    positive_pool = annotations.loc[
        annotations["weak_training_role"].eq(POSITIVE_ROLE)
    ].copy()
    negative_pool = annotations.loc[
        annotations["weak_training_role"].eq(NEGATIVE_ROLE)
    ].copy()

    if positive_pool.empty:
        raise ValueError(f"No rows found with weak_training_role={POSITIVE_ROLE!r}.")
    for pool_name, pool in (("positive", positive_pool), ("negative", negative_pool)):
        if pool["assistant_primary_event_id"].isna().any():
            raise ValueError(f"{pool_name.title()} candidate pool contains rows without event IDs.")
        unknown = set(pool["assistant_primary_event_id"].astype(str)) - catalog_ids
        if unknown:
            raise ValueError(f"{pool_name.title()} pool references event IDs missing from catalog: {sorted(unknown)}")
        if pool["text"].fillna("").astype(str).str.strip().eq("").any():
            raise ValueError(f"{pool_name.title()} candidate pool contains blank text.")

    positive_groups = {
        str(event_id): group.sort_values("post_uid")
        for event_id, group in positive_pool.groupby("assistant_primary_event_id", sort=True)
    }
    records: list[dict[str, Any]] = []

    # A positive is formed only within one primary event ID.
    for event_id, group in positive_groups.items():
        for row_a, row_b in itertools.combinations(
            (row for _, row in group.iterrows()), 2
        ):
            records.append(_record_pair(row_a, row_b, 1, "positive"))

    # All cross-event pairs among the six positive-candidate event groups are
    # negatives. Catalog-defined related-but-distinct incidents are flagged hard.
    event_ids = sorted(positive_groups)
    for event_a, event_b in itertools.combinations(event_ids, 2):
        event_key = _event_pair(event_a, event_b)
        reason = HARD_NEGATIVE_REASONS.get(event_key, "")
        pair_type = "hard_negative" if reason else "negative"
        for _, row_a in positive_groups[event_a].iterrows():
            for _, row_b in positive_groups[event_b].iterrows():
                records.append(_record_pair(row_a, row_b, 0, pair_type, reason))

    # Add explicit hard-negative anchors, but only against event groups named in
    # the annotation/catalog context. Do not pair an anchor against every event.
    for anchor_event, target_events in ANCHOR_TARGET_EVENTS.items():
        anchor_rows = negative_pool.loc[
            negative_pool["assistant_primary_event_id"].astype(str).eq(anchor_event)
        ].sort_values("post_uid")
        if anchor_rows.empty:
            continue
        for target_event in sorted(target_events):
            target_rows = positive_groups.get(target_event)
            if target_rows is None:
                raise ValueError(
                    f"Hard-negative target {target_event} has no weak-positive candidate rows."
                )
            reason = HARD_NEGATIVE_REASONS.get(_event_pair(anchor_event, target_event))
            if not reason:
                raise ValueError(f"Missing hard-negative explanation for {anchor_event} vs {target_event}.")
            for _, anchor_row in anchor_rows.iterrows():
                for _, target_row in target_rows.iterrows():
                    records.append(_record_pair(anchor_row, target_row, 0, "hard_negative", reason))

    pairs = pd.DataFrame.from_records(records, columns=PAIR_COLUMNS)
    if pairs.empty:
        raise ValueError("Pair generation produced no rows.")

    # Each unordered source-post pair must appear exactly once.
    dup_mask = pairs["pair_id"].duplicated(keep=False)
    if dup_mask.any():
        duplicates = pairs.loc[dup_mask, ["post_uid_a", "post_uid_b", "pair_id"]].head(10)
        raise ValueError(f"Duplicate generated pairs detected:\n{duplicates.to_string(index=False)}")

    if not pairs["label"].isin([0, 1]).all():
        raise ValueError("Unexpected pair label found; expected binary labels 0/1.")
    if not pairs["human_gold_status_a"].eq("NOT_HUMAN_VERIFIED").all():
        raise ValueError("Unexpected human_gold_status in left posts; re-check annotation release.")
    if not pairs["human_gold_status_b"].eq("NOT_HUMAN_VERIFIED").all():
        raise ValueError("Unexpected human_gold_status in right posts; re-check annotation release.")
    if not pairs["eligible_for_final_test_set_a"].astype(str).str.upper().eq("NO").all():
        raise ValueError("Some left posts are marked eligible for final test; inspect before proceeding.")
    if not pairs["eligible_for_final_test_set_b"].astype(str).str.upper().eq("NO").all():
        raise ValueError("Some right posts are marked eligible for final test; inspect before proceeding.")

    pairs = pairs.sort_values(
        ["label", "pair_type", "event_id_a", "event_id_b", "post_uid_a", "post_uid_b"],
        ascending=[False, True, True, True, True, True],
        kind="stable",
    ).reset_index(drop=True)

    event_group_counts = {
        event_id: int(len(group)) for event_id, group in positive_groups.items()
    }
    event_positive_pair_counts = {
        event_id: int(len(group) * (len(group) - 1) // 2)
        for event_id, group in positive_groups.items()
    }
    event_pair_counts = Counter(
        "|".join(sorted((str(a), str(b))))
        for a, b in zip(pairs["event_id_a"], pairs["event_id_b"])
        if a != b
    )

    summary: dict[str, Any] = {
        "input_annotation_rows": int(len(annotations)),
        "positive_candidate_posts_used": int(len(positive_pool)),
        "weak_negative_anchor_posts_used": int(len(negative_pool)),
        "positive_event_groups": event_group_counts,
        "positive_pairs_by_event": event_positive_pair_counts,
        "total_pairs": int(len(pairs)),
        "label_counts": {str(k): int(v) for k, v in pairs["label"].value_counts().sort_index().items()},
        "pair_type_counts": {str(k): int(v) for k, v in pairs["pair_type"].value_counts().items()},
        "unique_event_pairs": int(len(event_pair_counts)),
        "all_pairs_are_weak_labels": True,
        "all_pairs_split": "UNASSIGNED_WEAK_LABELS",
        "human_gold_test_set_created": False,
        "notes": [
            "Only weak_positive_candidate_pending_QC rows form positive clusters.",
            "Cross-event pairs among positive clusters are negative; catalog-defined related incidents are marked hard_negative.",
            "Weak-negative anchor posts are paired only with their contextually specified target event groups.",
            "No excluded, uncertain, multi-event, or context/media-mismatch rows were forced into single-event pairs.",
            "All input labels are assistant first-pass labels, not human ground truth.",
            "The annotation release contains Twitter posts only; this is not a cross-platform pair dataset.",
            "No train/validation/test split is assigned by this script.",
        ],
    }
    return pairs, summary


def main() -> None:
    module_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--annotations", type=Path,
        default=module_root / "data" / "annotations" / "event_annotation_assistant_review_v2_1.csv",
    )
    parser.add_argument(
        "--catalog", type=Path,
        default=module_root / "data" / "annotations" / "event_catalog_assistant_review_v2_1.csv",
    )
    parser.add_argument(
        "--output-dir", type=Path,
        default=module_root / "data" / "pairs",
    )
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(levelname)s: %(message)s",
    )
    try:
        annotations, catalog = load_inputs(args.annotations, args.catalog)
        pairs, summary = build_pairs(annotations, catalog)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        pairs_path = args.output_dir / "post_pairs_weak_v1.csv"
        summary_path = args.output_dir / "pair_generation_summary_v1.json"
        pairs.to_csv(pairs_path, index=False, encoding="utf-8-sig")
        summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        LOGGER.info("Input annotation rows: %s", summary["input_annotation_rows"])
        LOGGER.info("Positive candidate posts used: %s", summary["positive_candidate_posts_used"])
        LOGGER.info("Weak-negative anchor posts used: %s", summary["weak_negative_anchor_posts_used"])
        LOGGER.info("Generated pairs: %s", summary["total_pairs"])
        LOGGER.info("Labels: %s", summary["label_counts"])
        LOGGER.info("Pair types: %s", summary["pair_type_counts"])
        LOGGER.info("Saved: %s", pairs_path)
        LOGGER.info("Saved: %s", summary_path)
        LOGGER.warning("These are weak exploratory labels, not human gold labels or final-test data.")
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        LOGGER.error("Pair generation failed: %s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
