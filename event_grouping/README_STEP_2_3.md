# STEP 2.3 — Weakly labelled post-pair dataset

This module is deliberately separate from the Twitter, Instagram, Reddit and Facebook acquisition pipelines.
It builds the first exploratory post-pair dataset from the assistant first-pass annotation release v2.1.

## Input files

- `data/annotations/event_annotation_assistant_review_v2_1.csv`
- `data/annotations/event_catalog_assistant_review_v2_1.csv`
- `data/annotations/event_annotation_assistant_review_v2_1_guide.txt`

## What is used

- Positive candidates: rows whose `weak_training_role` is `weak_positive_candidate_pending_QC`. A positive pair is formed only when two rows share the same `assistant_primary_event_id`.
- Negative candidates: rows from different primary event IDs among the positive-candidate event groups.
- Hard negatives: explicit event pairs in `scripts/generate_post_pairs.py`, including Ever Lovely vs US strikes, Kiku vs Ever Lovely, IPL final vs CLT20 reporting, and other catalog-defined related-but-distinct incidents. The Jalveer, Settebello and CLT20 anchor posts are paired only with the event groups specified in the annotation context.

Rows marked broad/background, uncertain, multi-event, excluded from single-event pairs, or context/media mismatch are not forced into one event identity.

## Run on Windows PowerShell

From the repository root:

```powershell
python -m pip install -r .\event_grouping\requirements.txt
python .\event_grouping\scripts\generate_post_pairs.py
```

The outputs are written to:

- `event_grouping/data/pairs/post_pairs_weak_v1.csv`
- `event_grouping/data/pairs/pair_generation_summary_v1.json`

## Important research safeguards

1. All 254 posts in this release are Twitter posts. These pairs do not establish cross-platform or multimodal performance.
2. Every source row is `NOT_HUMAN_VERIFIED`; labels are weak assistant first-pass annotations.
3. The script does not create train, validation or test splits. It sets `split=UNASSIGNED_WEAK_LABELS`.
4. Do not report a test score from these pairs as gold-standard performance. The annotation guide says to have a human verify a stratified sample and construct a separate event-disjoint gold test set.
5. Pair generation is reproducible: source post pairs receive stable IDs based on their two `post_uid` values.

## Pair schema

The CSV stores pair ID, both source post UIDs, platform, event IDs/names, raw text, binary label (`1` same event, `0` different events), pair type (`positive`, `negative`, `hard_negative`), hard-negative rationale, source query, timestamp, confidence, source roles, human-gold status, test eligibility, label provenance and an unassigned split marker.
