# Independent extraction audit

Completed: 2026-11-28 19:22:38 UTC (2026-11-29 03:22:38 Asia/Singapore).

Disposition: **PASS WITH COVERAGE LIMITS for the predetermined seven-document sample.** No extraction correction is required by this audit. This is a source-to-record and record-to-source inspection, not an assessment of graph outcomes or meaning.

Auditor: independent Codex sub-agent `/root/wikipedia_evidence`. The auditor did not author the prose extractor, but did author the graph-measurement engine. This is independent agent inspection within the same collaboration, not human validation or independent replication. No graph endpoints, basin measurements, ranks or study results were read during this audit.

## Frozen inputs and sample selection

The public Git snapshot is `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`. The protocol was read before examining extraction records. The five files below have the smallest SHA256 of their UTF-8 repository-relative paths among the 33 primary documents:

| Path | SHA256(path) |
|---|---|
| docs/decision-discernment.md | 0172a2a103346868820078d04d5fd6cbdf0e860acd66b2b2b7c770ed776aa826 |
| tools/local-memory/README.md | 039496c3de9fa5db7ade5aeeab648b8ccdee513aaa554cea47ae7cd4f03b3d54 |
| docs/porcelain.md | 0c0b4a5d82b7b4e07028bbf5a31241850313a9395ea99555537d26ce993bc92f |
| docs/capability-map.md | 0fcc9f9dfb268700a8c4150451817faec3a2a4a2c7934744cf499683ad965960 |
| docs/reviewed-source-graph.md | 1455919a1566ac1b5766c7fc103d6cb84754b2aa69b27136742328ca25270966 |

`README.md` and `desktop/README.md` were added as required. A separate raw-source scan across every primary file found no reference-definition lines, HTML `<a>` anchors, Markdown image markup, or HTML `<img>` constructs; therefore this rule added no other documents. This scan did not use production-parser output. The root README contains `<details>`/`<summary>` wrappers; these are not anchors.

Audited input identities:

| Artifact | SHA256 |
|---|---|
| PROTOCOL-v2.md | 25f1c4f52d35281e454282bb9f52651f8dcf9183b9f8a0bfb21eda73864e5c15 |
| public-snapshot/manifest.json | 7b484d929f6a4e02475b59d661279f98685fc5c85a435bf061660a5a6361c7cc |
| primary_prose.json | 2bce7936ce13557fb603046188c29c5793835fced9acf5416f3aa72a86d380d2 |
| primary_paragraph_only.json | 8d75cc6d5155979309c95046b461ef991933663425610968d1d5c880c2173005 |
| secondary_prose.json | ab710cbbebfe5590b04392c832dbd9d5b7c7a378ef6de42fa9b5239d72e38cd0 |

All seven frozen source-file SHA256 values matched the manifest. Hash matching establishes input identity, not the correctness of extraction.

## Independent method and findings

The auditor first inspected numbered raw source, recording candidate-link locations and expected eligibility without using extracted targets as the source of truth. The smaller documents and root README were read in full; capability-map source was read with a separate recovery of the initially truncated table region. For the desktop README, every raw line containing `[` or `<` was inspected with surrounding source, covering the link introducers relevant to this simple sample. Remaining desktop lines had no such introducer.

The resulting manual source-line ledger was then compared against every extracted occurrence for the sampled documents, in both directions. A small independent regex cross-check was limited to the ordinary inline-link syntax actually present in these seven documents; it is not a replacement Markdown parser and did not import the production extractor. Counts and order had to match the manually inspected ledger. Each record's containing-block span was checked against raw source and its exact `source_block`; target identities and eligibility were checked against the source and case-sensitive frozen Git inventory. An additional assertion checked the ordered outgoing occurrence projection. No graph traversal or endpoint computation was used.

| Sample document | Source occurrences | Included | Table exclusions | Self exclusions |
|---|---:|---:|---:|---:|
| README.md | 60 | 35 | 24 | 1 |
| desktop/README.md | 8 | 8 | 0 | 0 |
| docs/capability-map.md | 27 | 10 | 17 | 0 |
| docs/decision-discernment.md | 0 | 0 | 0 | 0 |
| docs/porcelain.md | 3 | 3 | 0 | 0 |
| docs/reviewed-source-graph.md | 3 | 3 | 0 | 0 |
| tools/local-memory/README.md | 1 | 1 | 0 | 0 |
| Total | 102 | 60 | 41 | 1 |

All 102 source occurrences matched the corresponding extraction records in order. All 60 included occurrences were grounded in eligible source paragraphs. All 41 table exclusions and the single root README self-link exclusion matched the source. No missing eligible occurrence, extra occurrence, reversed order, inaccurate containing-block span, or incorrect target classification was found. The same checks passed for all three public extraction arms.

Source-line ledger, with repeated line numbers denoting multiple distinct occurrences on a line:

- README.md: 7, 8, 9, 10, 10, 12, 16, 18, 22, 26, 27, 28, 30, 31, 39, 95, 99, 104, 104, 105, 114, every line 122–134, 149, 152, 153, 154, 163, 164, 166, 168, 174, 175, 176, 178, 179, 180, 183, 184, 214, 227, 228, 229, 240, 243, 244, 251, 252, 253.
- desktop/README.md: 3, 4, 5, 16, 21, 113, 190, 359.
- docs/capability-map.md: 5, 10, 11, 14, 15, 21, 40, 42, 45, every line 53–69, 132.
- docs/decision-discernment.md: none. Square brackets in its Python/JSON examples are code, not prose hyperlinks.
- docs/porcelain.md: 14, 48, 49.
- docs/reviewed-source-graph.md: 9, 74, 159.
- tools/local-memory/README.md: 81.

Specific resolution and context checks:

- The repository-root URL at README line 7 becomes its own document and is excluded. The identical URL at desktop README line 3 becomes a valid link to the root README.
- Same-repository `/blob/main/` links at desktop README lines 5 and 21 resolve to the corresponding frozen primary documents. Release pages, issue pages and action runs remain external URLs.
- The historical `/tree/fix/deterministic-reap-timeout-v032` link at capability-map line 10 remains a distinct version-boundary exit. Links to the separate `lodestone-lab` repository remain external; they are not treated as local links.
- Relative paths, including `../../docs/continuity.md`, resolve against the source document directory. Fragments in desktop, quickstart and Porcelain links collapse to document identities while raw hrefs remain available.
- Existing licenses, JSON files, excluded runtime Markdown and primary-excluded Markdown are boundaries, not missing targets. This was checked against the frozen tracked-path inventory, not the local filesystem's case behavior.
- Table spans in the root README and capability map were excluded in full. Raw HTML wrapper blocks in the root README were counted as unsupported HTML; surrounding ordinary paragraph links remained eligible under the stated CommonMark behavior.
- This sample has no link-bearing list paragraphs. Therefore primary prose and paragraph-only extraction agree on all sample occurrences; this sample alone does not validate list-ablation behavior.
- Exactly eight sampled occurrences change from boundary to internal in the secondary arm, as expected from its larger frozen corpus: root README's two CHANGELOG links and desktop credits; capability-map's CHANGELOG link; Porcelain's two README references and provenance link; reviewed-source-graph's compact-context skill link. Their order and source spans remain unchanged. No other sampled target changes.

## Retained failed audit assertion and correction

The first automated cross-check stopped with:

```text
AssertionError: ('primary_prose', 'README.md', 'outgoing projection')
```

The auditor had incorrectly expected the extraction artifact's outgoing list to be deduplicated. Inspection showed that it preserves every eligible occurrence in source order, which retains useful source evidence. The graph engine separately performs the preregistered stable first-occurrence deduplication before first/last/random selection. The audit assertion was corrected to compare the full occurrence projection. No extractor, source, or graph rule was changed in response. The corrected checks passed for all three arms. This failed assertion is retained here rather than represented as an uninterrupted passing audit.

## Limits and graph-engine terminology

This is a seven-document sample with 102 ordinary inline-link occurrences, not exhaustive manual validation of all 33 primary or 52 secondary documents. The construct-driven expansion found no real reference-definition, image or HTML-anchor examples. Missing targets, URL decoding/query edge cases, reference-definition relocation, nested/escaped destinations and link-bearing lists therefore depend on the separately retained synthetic representation tests rather than this sample. The audit does not claim browser-rendered equivalence for unsupported HTML or a complete model of every Markdown extension.

The graph engine's protocol path length is explicitly `hops_to_endpoint`: to the first cycle member, dead-end document or tagged exit. `hops_to_cycle_entry` is available for cycles, and `traversal_edges_to_repeat` separately includes a complete cycle traversal. Legacy `path_hops` retains repeat-traversal semantics for compatibility and is documented accordingly. The parent confirmed its report computation uses cycle-entry hops for cycles and terminal hops otherwise. The engine's 15 synthetic tests passed after adding the explicit field; no real graph results were inspected for this audit.

These checks establish sampled extraction fidelity under the declared rules. They do not establish conceptual hierarchy, semantic meaning, author intent, cultural causation, learning or weight updates.
