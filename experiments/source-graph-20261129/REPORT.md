# Lodestone source-graph research: where do its references lead?

Study date: 29 November 2026 (Asia/Singapore). Analysis rules were fixed before outcomes; this was not a formal preregistration.

**The first-link rule produces one two-page cycle in the frozen public documentation.** Under the first-link rule, 3 of 33 starting documents reach a two-page cycle. Under the last-link rule, none reaches a cycle. Sixteen of the 33 exact endpoints change. These are observations of a deliberately imposed traversal rule, not measurements of Loom's reasoning or normal memory retrieval.

The motivating source was [ABC Science's Wikipedia first-link video](https://www.youtube.com/watch?v=RL9tnrD0rCQ), which cites [Maxime Gabella's 2017 paper](https://arxiv.org/abs/1708.05368). This study does not reproduce Wikipedia's datasets or test cultural explanations. It asks a narrower question about Lodestone's own explicit references.

**Corpus and rules.** The public input is Git commit `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`, tree `b5764ea83a37fb5f89a3dc3b0ff391a041c302f0`. The primary population is 33 documents (231,572 bytes): root README, `docs/**/*.md`, desktop README, `tools/*/README.md`, and orchestrator README. The wider corpus has 52 canonical Markdown files (278,894 bytes). Packaged `desktop/runtime` copies are excluded. Its traversals still start from the same 33 primary documents.

The parser admits links in prose paragraphs, including list and blockquote paragraphs. Headings, tables, code, image targets and self-links are excluded; unsupported HTML is counted. References to documents outside the corpus, missing paths and external URLs remain distinct exits and are never silently skipped. Fragments collapse to documents. There are 116 eligible link occurrences, 96 distinct source–target pairs, and 56 excluded table-link occurrences in the primary arm. Eight documents have no eligible outgoing link, ten have exactly one distinct target, and 15 have more than one. The full extraction ledger records source blocks, containing-block line spans, raw parser hrefs, normalized targets and exclusions.

First and last select from targets deduplicated in first-occurrence order. Thus “last” means the last distinct target in that sequence, not necessarily the literal final occurrence in the document. The control selects one target per node using a documented SHA-256 mapping for each seed 0–199; it is not a new random choice on each visit. The full protocol and amendments are in `PROTOCOL-v2.md` and `PROTOCOL-SEAL.json`.

| Frozen arm and policy | Cycle | No eligible onward link | External exit | Corpus boundary | Missing target |
|---|---:|---:|---:|---:|---:|
| 33-document prose, first | 3 | 20 | 7 | 3 | 0 |
| 33-document prose, last | 0 | 22 | 4 | 7 | 0 |
| 33-document paragraphs without lists, first | 3 | 20 | 7 | 3 | 0 |
| 33-document paragraphs without lists, last | 0 | 22 | 4 | 7 | 0 |
| 52-document corpus, same 33 starts, first | 3 | 20 | 7 | 3 | 0 |
| 52-document corpus, same 33 starts, last | 0 | 25 | 4 | 4 | 0 |

Counts are starting documents, not independent pieces of semantic evidence. A terminal record or boundary is not a software failure.

**What the loop contains.** Pando's guide first links to Quickstart; Quickstart first links to the Nurarihyon guide; that guide first links back to Quickstart. The source passages are practical navigation instructions: generating a sample source, continuing to a guide, and starting with the quickstart.

```mermaid
flowchart LR
    P["Pando guide"] --> Q["Quickstart"]
    Q --> N["Nurarihyon guide"]
    N --> Q
```

The cycle basin is 3/33 (9.1%). In the 200 fixed controls on the primary corpus, the largest cycle basin ranged from 0 to 3/33, with median zero; 8 replicates matched that basin size (not necessarily its cycle identity) and 192 were smaller. These are descriptive comparisons conditional on the frozen links, not p-values or estimates for other corpora. The first/last endpoint agreement is 17/33 (51.5%); fixed pairs of random replicates have median agreement 20/33 (60.6%), range 17/33–28/33. Documents with no choice contribute to that agreement. Terminal-type agreement is 24/33 in the primary arm and 25/33 in the wider arm.

The most frequent endpoints are outside cycles: first-link paths end at `docs/continuity.md` for 6/33 starts, `docs/archives.md` for 4/33, and the v0.4.0 release URL for 4/33. Under last-link selection, `docs/nurarihyon-recovery.md` receives 6/33 starts and `docs/continuity.md` receives 5/33. The dead-end results mean no *eligible* onward link under the declared extraction rules.

| Arm/policy | Hops to cycle entry or terminal: mean (median; range) | Exact-endpoint entropy (bits) | Selected cycle length |
|---|---|---:|---|
| Primary first | 1.091 (1; 0–4) | 3.498 | 2 |
| Primary last | 0.909 (1; 0–3) | 3.715 | none |
| Wider first | 1.152 (1; 0–4) | 3.498 | 2 |
| Wider last | 0.939 (1; 0–3) | 3.715 | none |

These hop distributions are across the 33 starting documents. The paragraph-only arm equals the primary arm on these measures. Full per-start paths, cycle membership and random-control distributions are in `results/<arm>/`; exact endpoint changes can leave aggregate entropy unchanged.

The primary all-link graph has three cyclic strongly connected components: the four-page README/desktop README/portable-preview/project-identity group, the two-page Quickstart/Nurarihyon group, and the two-page reviewed-lessons/reviewed-source-graph group. The wider graph has cyclic components of nine and two pages; the nine-page component includes Quickstart/Nurarihyon. Both graphs have **no closed cyclic terminal component**. The two-page loop is not an unavoidable trap when other eligible links may be followed. All-link connectivity and a one-link policy answer different questions.

**Sensitivity limits.** Removing list paragraphs removed just one duplicate occurrence, a link to the desktop function matrix. The distinct target sequences were unchanged. The identical outcomes therefore do not establish robustness to boilerplate or formatting: this particular intervention did not change the graph used by the policies. Broadening preserved first-link terminal-type counts and the cycle basin, but one first-link and four last-link exact endpoints changed. The first-link Porcelain path now continues past the simulator README boundary to the LICENSE boundary. Three last-link boundary endings become dead ends; a fourth moves from the simulator PROVENANCE boundary to its SOURCE_MANIFEST boundary. The wider random-control maximum was 4/33. Table links were excluded in all arms, so table inclusion was not tested.

**Production relevance.** Bounded static inspection of Loom, Bezoar learning and Origami found configured/explicit SEED selection, typed lineage and evidence aggregation, and passage ranking by question-term overlap with deterministic tie-breaks. No first-`links[]` traversal was observed in those inspected paths. Paths, source revision and inspection limits are recorded in [the production retrieval inspection](reviews/production-retrieval-inspection.md). This is not an exhaustive live trace. The study does not identify a demonstrated production retrieval defect and does not justify changing the running reader on its own.

A separate private memory-store control uses only declared dependency links. Its inputs and detailed outcomes stay local and are not part of this public dataset. Storage sorts those links, so its policies are explicitly named lexicographic-min/max; they cannot be interpreted as author citation order. Pando's source/post/artifact store and private receipt prose were inventoried but excluded before outcomes because they require separate edge contracts. This report is not a census of all Lodestone knowledge.

**Validation and corrections.** All 47 synthetic tests passed in the staged public package, including two regression checks added for the label correction. Validation results are retained in `validation/`. A Codex agent who did not author the extractor, but did author the graph-measurement engine, audited 102 occurrences in seven predetermined documents, checking source-to-extraction and extraction-to-source without seeing topology outcomes. The audit passed with coverage limits; it was agent inspection, not human validation or independent replication. Its initially incorrect expectation that extraction should already deduplicate links is retained with the correction. The engine correctly deduplicates later. The predetermined sample did not cover the three headline-cycle documents and contained no link-bearing list paragraphs, reference definitions, image markup or HTML anchors. A separate [post-outcome targeted audit](reviews/targeted-outcome-audit.md) checked the headline links against source: Pando line 37 (block 37–45), Quickstart line 80 (block 79–82), and Nurarihyon line 9 (block 9–11). The same agent also reconstructed endpoint differences and strongly connected components with a separate script that did not import the measurement engine.

An independent code review required stronger native-record schema/size/symlink checks and explicit sorted-order validation before applying lexical labels. Those safeguards were corrected and tested. The earlier private run was retained, all frozen inputs revalidated, and a corrected run produced identical scientific metrics. No public outcome was calculated before these corrections. Claude subsequently identified a wrong distribution label in the public results: hop distributions are across starts, not seeds. The earlier public runs and runner were retained; a corrected runner regenerated the results with identical scientific values. `VALIDATION-AMENDMENT-02.json` and the rerun comparison record this correction. All three final public arms were reproduced from the bundled frozen source; only computation timestamps are excluded from result comparison. Compressed outcome payloads are compared after decompression to ignore platform-dependent gzip headers. Dependencies and commands are pinned in [README.md](README.md). The offline reproducer checks internal consistency with the bundled manifest. A separate recorded check matched all 52 files and their blob IDs to the named commit and tree in the local Git object store (`validation/public-commit-membership.json`). Neither check authenticates a publisher or makes source claims true.

Claude Code reviewed the supplied methods through the existing subscription and requested eight concrete corrections, which were adopted before analysis. Its review did not inspect a checkout or execute tests. Research evidence distinguishes this bounded collaboration from the historical interactive Claude session; mailbox delivery alone is not treated as a reply. Final review status is recorded separately in `REVIEW.md`.

**What this supports.** Link selection, corpus boundaries and storage contracts must be specified before interpreting convergence. A small loop in guide navigation is compatible with ordinary cross-references. We have not established author intent, a hidden conceptual foundation, cultural causation, improved decisions, semantic learning or a weight update. Changing endpoints after changing the selected edge is partly built into the experiment; its useful contribution is the measured scope, concrete paths, validation and distinction from production retrieval.

The next decision-relevant study would hold evidence content fixed and compare explicit retrieval policies on unseen tasks with recorded outcomes. It would need separate evaluation design. This completed topology study supplies a reproducible baseline rather than evidence that any such policy already helps.
