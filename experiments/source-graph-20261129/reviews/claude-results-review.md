# Claude Code supplied-text results review

Provider: existing Claude Pro subscription, Sonnet alias, tools disabled. This is a bounded separate review session, not a response from the historical interactive session. Account metadata and raw CLI receipt are retained locally.

# Verdict: REQUIRED CORRECTIONS

The terminal-count table and headline fractions match the supplied metrics. The problems are one false sensitivity statement, some incomplete or overbroad reporting, and an undisclosed audit gap. None needs a new graph rule or semantic study.

## Required

**R1. "Broadening the corpus preserved first-link outcomes" is false for exact endpoints.**
- Terminal-type counts are unchanged (3/20/7/3), but one start ends somewhere else.
- The primary arm has `boundary:experiments/porcelain-simulator/README.md` (1 start). The secondary arm has `boundary:LICENSE` (1 start) instead.
- Mean hops also rises from 36/33 to 38/33.

The last-link sentence is also incomplete. Three boundary endings become dead ends. A fourth moves from `PROVENANCE.md` to a different boundary, `SOURCE_MANIFEST.json`.

Suggested wording: "Broadening preserved first-link terminal-type counts and the cycle basin; one first-link and four last-link exact endpoints changed."

**R2. The opening sentence reads as a claim about the documentation's loops.**
- "The frozen public documentation has a small navigation loop" describes only the first-link graph.
- The primary all-link graph has three cyclic SCCs:
  - README, desktop README, portable-preview and project-identity (4 nodes)
  - nurarihyon and quickstart
  - reviewed-lessons and reviewed-source-graph
- The secondary arm has a 9-node cyclic SCC that absorbs the nurarihyon/quickstart pair, plus the reviewed-lessons pair.

Say "the first-link rule produces one two-page cycle", and report the all-link cyclic components alongside "no closed cyclic terminal component".

**R3. The report does not fully answer "where do references lead?"**
The cycle is not the largest basin.

| Rule (primary) | Largest endpoints |
|---|---|
| First | `docs/continuity.md` 6/33; `docs/archives.md` 4/33; v0.4.0 release URL 4/33 |
| Last | `docs/nurarihyon-recovery.md` 6/33; `docs/continuity.md` 5/33 |

Add these. Also add the items the protocol said would be reported:
- Terminal-type agreement: 24/33 primary, 25/33 secondary.
- The one-choice count (10), alongside 8 zero-choice and 15 multiple-choice.
- Path length and entropy, with cycle length. A compact table or an explicit pointer to the result files is enough.

**R4. The extraction audit did not cover the headline cycle.**
- None of `docs/pando.md`, `docs/quickstart.md` or `docs/nurarihyon.md` is among the seven audited documents. The reported cycle basin therefore rests on edges outside that audit.
- State this. You could also check those first links against source, give their line spans, and label it a post-outcome targeted check, separate from the predetermined sample.
- Disclose that the auditor also wrote the graph-measurement engine. The audit says so, but the report's "independent Codex agent" omits it.
- Mention that the sample had no link-bearing list paragraphs, reference definitions, image markup or HTML anchors.

**R5. A public result field is mislabelled.**
- `distribution()` attaches "Descriptive across fixed seeds" to `hops_to_cycle_entry_or_terminal`.
- That distribution is across the 33 starting documents for a single policy, not across seeds.
- Either add an erratum, or fix the code and produce a new, separately retained run. Editing `run_study.py` changes `code_sha256`, so `verify_reproduction.py` will then fail against the old `RESULT.json` files.

## Recommended, not blocking

- **Reproduction environment:** publish pinned dependencies and the exact command. Results embed `networkx_version`, so a different NetworkX version fails the equality check. The extractor enforces only the markdown-it-py version, and URL normalisation may also depend on `mdurl`.
- **Scope of the blob check:** `verify_reproduction.py` checks file bytes against blob IDs in the bundled manifest. It does not authenticate the manifest, path membership or tree `b5764ea…` against the public commit. Describe it as internal consistency unless you add that check.
- **Production relevance:** cite the inspection record, with paths and commit. No evidence for the Loom, Bezoar or Origami statement was supplied to me.
- **Random controls:** "8 replicates matched 3/33" means matched in size, not necessarily the same cycle.
- **Private control:** the scope language is appropriately restrained. "Identical scientific metrics" reveals no outcome values. Before publishing, confirm the bundle excludes private run directories, receipts containing handles or endpoints, and local absolute paths.

## Consistent with the supplied metrics

- All six table rows.
- The 3/33 cycle basin and 16/33 changed endpoints.
- 17/33 first/last agreement.
- The 192 below / 8 equal comparison, and the random maxima of 3/33 (primary) and 4/33 (secondary).
- 96 distinct pairs, and 8 zero-choice and 15 multiple-choice documents.
- Zero closed cyclic terminal components.

Reading the supplied code, I found no defect in cycle detection, hop accounting, target deduplication or seeded selection that would change these results.

The limits on intent, causation, learning and production behaviour are well stated. So is the note that the list-removal arm does not demonstrate robustness. With R1–R5 addressed, I would expect **ACCEPT WITH LIMITS**.

## Limits of this review

I had no tools. I did not run code or tests, retrieve the repository or the cited video and paper, or verify artifact hashes or reproduction.

The supplied material did not let me check:
- byte and file counts
- the 116 eligible and 56 table-excluded occurrences
- random-pair agreement (median 20/33, range 17–28)
- the single removed list occurrence
- the source passages behind the cycle
- anything about the private arm's results

This is a bounded review of supplied text, not the earlier interactive session.
