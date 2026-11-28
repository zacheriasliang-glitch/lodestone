# Lodestone source-graph research: where do its references lead?

Study date: 29 November 2026 (Asia/Singapore). Analysis rules were fixed before outcomes; this was not a formal preregistration.

**The frozen public documentation has a small navigation loop, not a single destination reached by most documents.** Under the first-link rule, 3 of 33 starting documents reach a two-page cycle. Under the last-link rule, none reaches a cycle. Sixteen of the 33 exact endpoints change. These are observations of a deliberately imposed traversal rule, not measurements of Loom's reasoning or normal memory retrieval.

The motivating source was [ABC Science's Wikipedia first-link video](https://www.youtube.com/watch?v=RL9tnrD0rCQ), which cites [Maxime Gabella's 2017 paper](https://arxiv.org/abs/1708.05368). This study does not reproduce Wikipedia's datasets or test cultural explanations. It asks a narrower question about Lodestone's own explicit references.

**Corpus and rules.** The public input is Git commit `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`, tree `b5764ea83a37fb5f89a3dc3b0ff391a041c302f0`. The primary population is 33 documents (231,572 bytes): root README, `docs/**/*.md`, desktop README, `tools/*/README.md`, and orchestrator README. The wider corpus has 52 canonical Markdown files (278,894 bytes). Packaged `desktop/runtime` copies are excluded. Its traversals still start from the same 33 primary documents.

The parser admits links in prose paragraphs, including list and blockquote paragraphs. Headings, tables, code, image targets and self-links are excluded; unsupported HTML is counted. References to documents outside the corpus, missing paths and external URLs remain distinct exits and are never silently skipped. Fragments collapse to documents. There are 116 eligible link occurrences, 96 distinct source–target pairs, and 56 excluded table-link occurrences in the primary arm. Eight documents have no eligible outgoing link; 15 have more than one distinct target. The full extraction ledger records source blocks, containing-block line spans, raw parser hrefs, normalized targets and exclusions.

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

The cycle basin is 3/33 (9.1%). In the 200 fixed controls on the primary corpus, the largest cycle basin ranged from 0 to 3/33, with median zero; 8 replicates matched 3/33 and 192 were smaller. These are descriptive comparisons conditional on the frozen links, not p-values or estimates for other corpora. The first/last endpoint agreement is 17/33 (51.5%); fixed pairs of random replicates have median agreement 20/33 (60.6%), range 17/33–28/33. Documents with no choice contribute to that agreement.

The all-link graph has **no closed cyclic terminal component**. The two-page loop is not an unavoidable trap when other eligible links may be followed. All-link connectivity and a one-link policy answer different questions.

**Sensitivity limits.** Removing list paragraphs removed just one duplicate occurrence, a link to the desktop function matrix. The distinct target sequences were unchanged. The identical outcomes therefore do not establish robustness to boilerplate or formatting: this particular intervention did not change the graph used by the policies. Broadening the corpus preserved first-link outcomes; three last-link boundary endings instead continued to documents without onward links. The wider random-control maximum was 4/33. Table links were excluded in all arms, so table inclusion was not tested.

**Production relevance.** Bounded static inspection of Loom, Bezoar learning and Origami found configured/explicit SEED selection, typed lineage and evidence aggregation, and passage ranking by question-term overlap with deterministic tie-breaks. No first-`links[]` traversal was observed in those inspected paths. This is not an exhaustive live trace. The study does not identify a demonstrated production retrieval defect and does not justify changing the running reader on its own.

A separate private memory-store control uses only declared dependency links. Its inputs and detailed outcomes stay local and are not part of this public dataset. Storage sorts those links, so its policies are explicitly named lexicographic-min/max; they cannot be interpreted as author citation order. Pando's source/post/artifact store and private receipt prose were inventoried but excluded before outcomes because they require separate edge contracts. This report is not a census of all Lodestone knowledge.

**Validation and corrections.** Forty-five synthetic tests passed. An independent Codex agent audited 102 occurrences in seven predetermined documents, checking source-to-extraction and extraction-to-source without seeing topology outcomes. The audit passed with coverage limits; it was agent inspection, not human validation or independent replication. Its initially incorrect expectation that extraction should already deduplicate links is retained with the correction. The engine correctly deduplicates later.

An independent code review required stronger native-record schema/size/symlink checks and explicit sorted-order validation before applying lexical labels. Those safeguards were corrected and tested. The earlier private run was retained, all frozen inputs revalidated, and a corrected run produced identical scientific metrics. No public outcome was calculated before these corrections. All three public arms were then reproduced from the bundled frozen source; only computation timestamps are excluded from result comparison. Compressed outcome payloads are compared after decompression to ignore platform-dependent gzip headers.

Claude Code reviewed the supplied methods through the existing subscription and requested eight concrete corrections, which were adopted before analysis. Its review did not inspect a checkout or execute tests. Research evidence distinguishes this bounded collaboration from the historical interactive Claude session; mailbox delivery alone is not treated as a reply. Final review status is recorded separately in `REVIEW.md`.

**What this supports.** Link selection, corpus boundaries and storage contracts must be specified before interpreting convergence. A small loop in guide navigation is compatible with ordinary cross-references. We have not established author intent, a hidden conceptual foundation, cultural causation, improved decisions, semantic learning or a weight update. Changing endpoints after changing the selected edge is partly built into the experiment; its useful contribution is the measured scope, concrete paths, validation and distinction from production retrieval.

The next decision-relevant study would hold evidence content fixed and compare explicit retrieval policies on unseen tasks with recorded outcomes. It would need separate evaluation design. This completed topology study supplies a reproducible baseline rather than evidence that any such policy already helps.
