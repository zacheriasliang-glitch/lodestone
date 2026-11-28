# Independent runner review

Scope: `run_study.py`, `snapshot_native.py`, sealed `PROTOCOL-v2.md`, graph API and canonical `records.py` contracts. No real outcome files or private payloads read. Synthetic fixtures only.

Two blocking validation gaps:

1. **Native snapshot validation does not match the promised record-reader contract.** `snapshot_native.py:35` checks hashes, owner, schema and links, but omits exact top-level keys, valid `kind`, dict `payload`, the 32-link bound and 16 MiB record bound. A synthetic canonical JSON object containing only schema/owner/links was accepted by `freeze`; `RecordStore.read` rejects it. Ancestor directory symlinks are also not refused as the canonical reader requires. Add equivalent read-contract validation and revalidate the already frozen corpus; preserve the original run and append the validation receipt.

2. **Private first/last labels can be false for accepted input.** `run_study.py:79` unconditionally names first/last lexicographic-min/max, but neither runner nor native extractor enforces sorted arrays. Synthetic private outgoing `n: [z, a]` selects `z` while labeling it lexicographic-min. `extract` calculates `serialized_sorted_link_arrays` but the runner does not gate on it. Refuse unsorted private input for this arm, or explicitly implement the declared lexical policy. Validate current frozen input rather than assuming this fixture establishes an actual-result error.

Checks that passed: secondary traversal used four nodes with one declared primary start and retained denominator one; a reachable cycle without a primary member was flagged. Static review confirms deduplication preserves first occurrence, fixed random seeds 0–199, fixed pairs (0,1)…(198,199), per-node SHA256 choice and separate tagged exits. Runner hop summaries use cycle-entry distance for cycles.

Limits: this is code/protocol review, not validation of the uninspected actual statistics or report claims. No publication code was reviewed. Private result files contain handles/endpoints and remain local-only artifacts regardless of their `private` flag.

## Correction appended after review

Both reported gaps are corrected in source. Native freeze and frozen-input extraction now validate exact keys/types, owner/hash identity, canonical bytes, valid kind, unique valid links, maximum 32 links and 16 MiB. Reads reject aliases within the record path and remain bounded. Private policy labels are gated before computation on original dependency-handle order and any supplied sorted-array count; the gate never reorders links. Public edge-order policies are unchanged.

Validation: `.venv/bin/python -B -m unittest -v test_snapshot_native` — **10 tests passed**, first test iteration, 0.134 seconds. Fixtures cover malformed historical snapshots, type/key failures, limits, directory aliases and refusal before mislabeled private outcomes. No real inputs/outcomes were read or rerun. Historical run-01 remains untouched; root will revalidate frozen inputs and retain a separately named run-02.
