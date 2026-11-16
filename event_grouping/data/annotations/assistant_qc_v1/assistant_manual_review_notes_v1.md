# Assistant manual review of Sentence-BERT confusion pairs — v1

## Scope
Reviewed the supplied 557-row confusion export from two event-pair groups:
- US strikes vs Ever Lovely: 272 pair rows, 42 unique posts.
- Venezuela M4.9 vs earthquake sequence: 285 pair rows, 62 unique posts.

This is an assistant content audit, **not human gold annotation**. Original source annotations and pair files have not been modified.

## Event identity checks
- The official U.S. Central Command statement published through DVIDS dates the U.S. strikes to 26 June 2026 and says they followed the 25 June attack on M/V Ever Lovely. The source describes a causal relationship, not one occurrence.
- USGS identifies the 24 June 2026 M7.2/M7.5 Venezuela doublet as a foreshock/mainshock sequence, with the M7.5 mainshock 30 seconds after the M7.2 foreshock.
- Reuters reports a separate M4.9 tremor off Venezuela's northern coast on 26 June 2026, two days after the major earthquakes.

Therefore, the intended occurrence-level distinction in both hard-negative groups is substantively correct. High semantic similarity is expected because posts share geography, subject vocabulary, and causal context.

## Post-level records flagged for review
Nine posts are flagged in `assistant_manual_review_posts_v1.csv`:
- Four US/Iran posts appear to summarize multiple occurrences rather than one event: a world-news digest, a dated escalation chronology, a detailed multi-occurrence report, and a short escalation/retaliation summary.
- One Venezuela post is a multi-story podcast digest.
- One post is broad political speculation about US forces and earthquake relief rather than a specific earthquake occurrence.
- One podcast-title-only post lacks enough information to distinguish the 24 June sequence from the 26 June M4.9 tremor.
- One generic before/after imagery post lacks date/magnitude details, and its media bytes are unavailable.
- One forwarded email subject-only post lacks substantive event-specific text.

The corresponding pair-level review queue contains 57 of the 557 hard-negative rows. These should be held out of clean single-event pair training pending human QC. The remaining 500 rows were not flagged by this targeted review; they remain weak-label candidates, not verified gold pairs.

## Key methodological cautions
The annotation guide states that:
- the post annotations are assistant-produced and not human ground truth;
- posts summarizing multiple occurrences should not be forced into one event ID;
- image/video bytes were not included in the annotation export;
- a separate human-verified gold test set and event-disjoint evaluation are required.

## Output files
- `assistant_manual_review_posts_v1.csv`: nine post-level review suggestions.
- `assistant_manual_review_pairs_v1.csv`: the 57 pair rows impacted by those flagged posts.

Do not overwrite the original annotation CSV or pair dataset. Human adjudication should be stored as a separate overlay and applied only after review.
