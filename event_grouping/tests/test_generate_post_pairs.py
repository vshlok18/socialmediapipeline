import sys
import unittest
from pathlib import Path

import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
from generate_post_pairs import build_pairs  # noqa: E402


class PairGenerationTests(unittest.TestCase):
    def test_positive_negative_and_hard_negative_generation(self):
        base = {
            "platform": "twitter",
            "source_query": "test",
            "created_at": "2026-01-01T00:00:00Z",
            "review_confidence": "high",
            "human_gold_status": "NOT_HUMAN_VERIFIED",
            "eligible_for_final_test_set": "NO",
            "annotation_stage": "assistant_first_pass",
        }
        rows = []
        for uid, event, role in [
            ("p1", "EVT_004_MV_EVER_LOVELY_ATTACK_20260625", "weak_positive_candidate_pending_QC"),
            ("p2", "EVT_004_MV_EVER_LOVELY_ATTACK_20260625", "weak_positive_candidate_pending_QC"),
            ("p3", "EVT_003_US_STRIKES_IRAN_20260626", "weak_positive_candidate_pending_QC"),
        ]:
            rows.append({**base, "post_uid": uid, "text": f"text {uid}",
                         "assistant_primary_event_id": event,
                         "assistant_primary_event_name": event,
                         "weak_training_role": role})
        annotations = pd.DataFrame(rows)
        catalog = pd.DataFrame([
            {"event_id": "EVT_003_US_STRIKES_IRAN_20260626", "name": "US strikes", "relationship_notes": "distinct"},
            {"event_id": "EVT_004_MV_EVER_LOVELY_ATTACK_20260625", "name": "Ever Lovely", "relationship_notes": "distinct"},
        ])
        pairs, summary = build_pairs(annotations, catalog)
        self.assertEqual(len(pairs), 3)
        self.assertEqual(int((pairs.label == 1).sum()), 1)
        self.assertEqual(int((pairs.label == 0).sum()), 2)
        self.assertEqual(int((pairs.pair_type == "hard_negative").sum()), 2)
        self.assertTrue(pairs.split.eq("UNASSIGNED_WEAK_LABELS").all())
        self.assertTrue(summary["all_pairs_are_weak_labels"])


if __name__ == "__main__":
    unittest.main()
