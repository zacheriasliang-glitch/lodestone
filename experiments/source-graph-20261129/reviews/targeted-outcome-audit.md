# Targeted post-outcome audit

Completed: 2026-11-28 19:33:18 UTC (2026-11-29 03:33:18 Asia/Singapore).

**Post-outcome check: R1 and R2 confirmed; headline source links verified.** This check was requested after reading Claude's results review. It is separate from the predetermined seven-document extraction audit and does not retroactively expand that blinded sample.

Auditor: Codex sub-agent `/root/wikipedia_evidence`, who also authored `graph_metrics.py`. This is independent inspection of the extractor and report claims, not an independently authored production graph engine or human validation. The audit did not edit code, sources, report text or recorded results. The earlier audit's requested filename-case correction is separate.

## Method and headline source check

Read the three complete frozen source documents at commit `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`, then compared their first eligible links with extraction records. Earlier material in each file contains no eligible prose hyperlink before the indicated occurrence.

| Source | Actual link line | Containing block | First eligible target |
|---|---:|---|---|
| docs/pando.md | 37 | 37–45 | docs/quickstart.md |
| docs/quickstart.md | 80 | 79–82 | docs/nurarihyon.md |
| docs/nurarihyon.md | 9 | 9–11 | docs/quickstart.md |

These are ordinary paragraph links. Thus the first-link rule produces the directed two-page cycle `nurarihyon → quickstart → nurarihyon`; Pando enters it in one hop. Its three starting documents are exactly those three files: **3/33**. The two cycle members have zero hops to cycle entry. Completing a cycle is a different distance.

For numerical checks, a separate temporary validation script reconstructed first/last choices from stable unique extraction targets and walked every fixed primary start to its terminal. It imported neither `graph_metrics` nor NetworkX. Every endpoint and protocol path length matched the saved first/last files in both arms. A second check computed all-link SCCs through pairwise mutual reachability on internal edges, then checked every edge leaving each component, including tagged exits. All component memberships, cycle flags and open/closed flags matched recorded results.

## R1: corpus expansion changes exact endpoints

Both arms retain the same 33 starting documents. The first-link terminal counts remain **3 cycle, 20 dead end, 7 external, 3 boundary, 0 unresolved**. The cycle basin also remains identical. Nevertheless, **one first-link exact endpoint changes**: `docs/porcelain.md` ends at the Porcelain README boundary in primary, then at `LICENSE` in secondary. Its path grows from one to three hops; summed path lengths rise **36 → 38**, and means **36/33 → 38/33**.

The last-link rule changes **four exact endpoints**, including three terminal-type changes:

| Starting document | Primary ending | Secondary ending |
|---|---|---|
| README.md | Boundary: desktop/THIRD_PARTY.md | Dead end: desktop/THIRD_PARTY.md |
| docs/desktop-validation/portable-preview.md | Boundary: desktop/THIRD_PARTY.md | Dead end: desktop/THIRD_PARTY.md |
| docs/reviewed-source-graph.md | Boundary: skills/lodestone-compact-context/SKILL.md | Dead end: same document |
| docs/porcelain.md | Boundary: experiments/porcelain-simulator/PROVENANCE.md | Boundary: experiments/porcelain-simulator/SOURCE_MANIFEST.json |

Last-link counts change from **22 dead end / 4 external / 7 boundary** to **25 / 4 / 4**, with zero cycle or unresolved endings in either arm. Summed path lengths rise **30 → 31**. Exact endpoint agreement across corpus arms is **32/33 for first** and **29/33 for last**. Preserving terminal-type counts is therefore not preserving exact outcomes.

## R2: first-link cycles differ from all-link structure

The primary all-link graph has **three cyclic SCCs**:

- Four documents: README.md, desktop/README.md, docs/desktop-validation/portable-preview.md, docs/project-identity.md.
- Two documents: docs/nurarihyon.md and docs/quickstart.md.
- Two documents: docs/reviewed-lessons.md and docs/reviewed-source-graph.md.

The secondary all-link graph has **two cyclic SCCs**:

- Nine documents: CHANGELOG.md, README.md, desktop/README.md, docs/capability-map.md, docs/desktop-validation/portable-preview.md, docs/nurarihyon.md, docs/project-identity.md, docs/quickstart.md, docs/toolkits.md.
- The same reviewed-lessons/reviewed-source-graph pair.

All five listed components are open. Examples include the root README's boundary CHANGELOG edge in primary, Nurarihyon's link to capability-map outside its primary pair, and reviewed-lessons' link to reviewed-answers outside its pair. Both arms have **zero closed cyclic terminal SCCs**. Total internal SCC counts are **28 primary** and **43 secondary**. The nine-document secondary component includes the former Nurarihyon/quickstart pair; it does not mean every possible walk stays inside that component.

## Scope, failures and retained identities

All assertions in this targeted check passed. The earlier extraction audit's failed deduplication assertion and correction remain preserved in `extraction-audit.md`; they were not erased or relabelled here. This check validates raw source only for the three headline documents; whole-graph comparisons rely on the already frozen extraction artifacts. It does not establish semantic hierarchy, intent or learning, and does not authenticate the bundled manifest against a remote Git server.

Checked artifact SHA256 values from the initial public run, before the description-label correction. The first/last raw outcome hashes also match the authoritative rerun; the RESULT hashes below identify the retained initial run only:

| Artifact | SHA256 |
|---|---|
| reviews/claude-results.json (local-only full CLI review receipt) | 4173fa6ff1789bc052164aeab0f9da12efacc6716d69cfa32248811b87e6d26b |
| primary_prose.json | 2bce7936ce13557fb603046188c29c5793835fced9acf5416f3aa72a86d380d2 |
| secondary_prose.json | ab710cbbebfe5590b04392c832dbd9d5b7c7a378ef6de42fa9b5239d72e38cd0 |
| results/primary_prose/first.json | 7fc8b37487a67d97eac21c1e309aac628db80c748eda9ad085926c531b3f21eb |
| results/primary_prose/last.json | ae9b97602fce189446a7faeea0636bb4711c0710a66a13eb6459af6a5555da44 |
| results/secondary_prose/first.json | 4dd8cfe2b7247c15d8f9f5e5a23dd6e528315ee9fb5687fb23734bb7c67cb772 |
| results/secondary_prose/last.json | bf13d7ae4dba5ef6e8c906bdded6068389cf8a387ea25d3eb55dd8a2c8a1a2ab |
| results-run-01/primary_prose/RESULT.json (initial run) | 77d8641841517d39c7b2f07522289b08b2327855dddccb67d5d54a65cf16caec |
| results-run-01/secondary_prose/RESULT.json (initial run) | 9209c0ccd2a0b40b8502359d877dee18ff62076be6cbfff963a94e2f3a9fd034 |

## Addendum: initial-run custody after the label correction

2026-11-28 19:40:48 UTC: This audit inspected the initial public run. Its original RESULT bytes now reside under `results-run-01/`; their hashes above remain unchanged. `validation/rerun-comparison-02.json` records PASS, unchanged inputs, identical scientific values, and byte-identical first/last/random raw outcomes across the rerun. The allowed RESULT differences are timestamps, the runner-code hash, and the two path-distribution descriptions. The authoritative corrected summaries remain under `results/`. This addendum does not repeat the analysis or treat a label correction as a new scientific outcome.

The full CLI review receipt identified above remains local; the public bundle supplies the review text separately. The standalone standard-library check used for the numerical audit is retained as `reviews/verify-targeted-outcomes.py`, with portable input paths. It checks recorded outcomes and SCCs without importing the production graph engine or NetworkX; it does not substitute for the separately described manual source inspection. From the study root, run `python3 reviews/verify-targeted-outcomes.py` to check the retained initial results, or add `--results-root results` to check the authoritative rerun. The archival script was saved during this addendum without rerunning the analysis.
