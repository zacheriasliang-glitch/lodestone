# Claude Code corrected-results review

Bounded supplied-text review using the existing subscription, Sonnet alias, with tools disabled. Raw CLI metadata remains local.

# Verdict: ACCEPT WITH LIMITS

R1–R5 are addressed, and the headline claims agree with the supplied metrics and records. I found no remaining required correction to the scientific results. Three small provenance and wording fixes are worth making before merge.

## R1–R5

| Item | Status | Basis |
|---|---|---|
| **R1** Corpus sensitivity | Addressed | The report states one first-link and four last-link endpoint changes. The supplied endpoint maps agree: README boundary to LICENSE, three boundary endings to dead ends, and PROVENANCE to SOURCE_MANIFEST. Mean hops (36→38 and 30→31, each over 33) also agree. |
| **R2** Loop versus all-link structure | Addressed | The opening is now scoped to the first-link rule. Primary cyclic components of 4, 2 and 2 pages, wider components of 9 and 2, and zero closed cyclic terminal components all match. |
| **R3** Where references lead | Addressed | Largest endpoints, 24/33 and 25/33 terminal-type agreement, the 8/10/15 choice split, and the hop, entropy and cycle-length table match. |
| **R4** Audit coverage | Addressed | The sample gap, engine authorship, missing constructs and post-outcome status are disclosed. Line spans are given for all three headline links. |
| **R5** Distribution label | Addressed | The code passes `population="starting_nodes"`, the current results carry the new description, and seed distributions keep their label. The amendment and rerun comparison record preserved history and unchanged scientific values. |

The six-row terminal table, the 3/33 basin, 16 changed endpoints, the 192 below / 8 equal comparison and the wider 4/33 random maximum also match.

## Recommended before merge (not blocking)

1. **Stale paths in the targeted audit.**
   - The audit is timestamped 19:33:18 UTC, before the corrected rerun at about 19:34:39.
   - Its two `results/.../RESULT.json` hashes therefore appear to identify the earlier files, now under `results-run-01/`. I infer this from the timestamps and did not compute any hash.
   - Add a dated addendum giving the preserved paths, and leave the recorded hashes unchanged.

2. **"Independently reconstructed" in the report.**
   - The targeted audit was done by the same agent that wrote `graph_metrics.py`, as the audit itself says.
   - Suggested wording: "The same agent also reconstructed endpoint differences and strongly connected components with a separate script that did not import the measurement engine."

3. **"These dead ends" in the endpoint paragraph.**
   - The preceding list includes the v0.4.0 release URL, which is an external exit.
   - Suggested wording: "The dead-end results mean no eligible onward link…"

## Limits of this acceptance

- **No execution or retrieval:** I had no tools. I did not run code or tests, compute hashes, open the repository, or check the cited video and paper.
- **CI is still pending:** The 47-test run and offline reproduction in the final public package are planned, not observed. This acceptance does not certify them, and a failure would need to be resolved before merge.
- **Recorded validation:** The reproduction and commit-membership files report success. The 12-test label log is only summarized, and I saw no log for the original 45 tests.
- **Not supplied, so unchecked:**
  - Protocol, seal, extraction ledgers, `requirements.txt` and `REVIEW.md`
  - Source passages behind the cycle and the production source lines
  - Byte counts and the 116 eligible and 56 table-excluded occurrences
  - The removed list occurrence
  - Random-pair agreement (median 20/33, range 17–28)
  - The earlier methods and code reviews
- **Scientific scope:** The results describe imposed link-selection rules on one frozen corpus. They do not show author intent, learning, a production defect or generalization to other corpora.
- **Packaging:** Confirm that any published review JSON or receipt omits account metadata, private handles and local absolute paths. If `reviews/claude-results.json` is withheld, note that where its hash is cited.

This is a bounded review of the supplied text. It is not the historical interactive session.
