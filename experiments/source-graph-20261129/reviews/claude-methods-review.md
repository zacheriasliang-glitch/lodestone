# Claude Code supplied-text methods review

Provider: existing Claude Pro subscription, Sonnet alias, tools disabled. This is a bounded separate review session, not a response from the historical interactive session. Account metadata and raw CLI receipt are retained locally.

**Verdict: REQUIRED CORRECTIONS.** The design is sound, and all fixes are protocol text or small tests. Once items 1–8 are written in as v2, my position is **ACCEPT WITH LIMITS**.

**Review scope:** I reviewed only the protocol text and inventory summary in this message. I have not checked the commit, file counts, store, renderer or any code.

## Required before real outcomes

1. **Tables are not excluded by plain CommonMark.** CommonMark has no table syntax, so pipe tables can parse as paragraphs and their links would enter the main arm. Enable the markdown-it table rule and test it. Also:
   - State whether blockquote paragraphs count.
   - Include tight-list paragraphs even though their paragraph tokens are marked hidden.
   - State that bare URLs are not links unless linkify is enabled.
   - Count front matter and HTML-block cases that could hide or create links.
   - Record line spans as the containing block's span, since inline tokens do not give exact link lines.

2. **First/last agreement needs a baseline and a choice count.** Documents with zero or one distinct target behave identically under every selection policy.
   - Report the distribution of distinct-target counts and the number of documents with a real choice.
   - Compare first/last agreement with agreement between fixed random seed pairs, such as (0,1), (2,3), …, (198,199).
   - Show where first and last fall in the random concentration distribution, descriptively and without p-values.

3. **Define the walk and its endpoints exhaustively.**
   - Terminal types: cycle, no eligible link, missing target, corpus boundary and external. Count self-link-only documents separately.
   - Apply self-link removal before selection.
   - Exits remain candidates under every policy.
   - A cycle's identity is its canonical directed rotation.
   - A basin includes its cycle members. The largest basin is 0 if there are no cycles, and ties are all reported.
   - Report agreement on exact endpoint and on terminal type.
   - Define path length (edges to cycle entry or exit) and entropy (log base, endpoint identity). Many singleton exits will raise entropy.

4. **Freeze target identity and resolution.**
   - Resolve paths case-sensitively against the Git tree, not the macOS filesystem.
   - Set rules for directory links (whether they map to README.md), root-relative paths, query strings and `tree/` URLs.
   - Decode percent encoding exactly once; the parser also normalizes URLs.
   - State whether external URLs differing only by fragment or query are the same exit.

5. **Make random selection reproducible.** Use a specified digest such as SHA-256 over an unambiguous encoding of (seed, node ID), never Python's `hash()`. Define the mapping to a sorted target index. State that node IDs are the same across arms. A shared seed will not give the same choice if a node's target set differs.

6. **Fix the arm matrix.** I suggest three public arms:
   - primary corpus, main prose
   - primary corpus, paragraph-only
   - secondary corpus, main prose

   No full crossing is needed. Freeze the secondary file list and exclusion patterns. In the secondary arm, count only primary starts, and flag cycles containing no primary document.

7. **Specify the extraction audit.** Choose files by a rule fixed in advance, for example hash order plus at least one file for each construct present. Compare raw source with extracted links in both directions, so missed links are caught too. Say who inspected them. Agent inspection is not independent human validation, and a second pass by the same code is not independent either.

8. **Constrain the private arm.**
   - Before traversal, list the edge fields, their direction as established from the writer code, the definition of "active", and how multiple fields combine.
   - Call the policies **lexicographic-min and lexicographic-max**, not first and last. Do not compare them with prose order as the same manipulation.
   - Snapshot read-only with a manifest.
   - Publish only pre-listed aggregates. Small counts, record types and cycle listings can reveal private content.

## Limits that remain after correction

- Results describe one frozen snapshot under stated extraction rules. Reading behavior, influence, importance and quality are not measured.
- With only 33 primary documents, one changed edge may move a basin substantially. Report counts alongside fractions.
- The paragraph-only arm changes list content generally and cannot isolate boilerplate.
- Describe this as "analysis choices fixed before outcomes were computed", not formal preregistration.
- SCCs describe possible paths across all links, not where any single-choice walk goes. Define "open" as having any edge out of the SCC, including exits.

## Feasible first pass

Complete the three public arms with first, last and 200 random seeds, SCCs, tests, the audit, raw outputs and the amendment log. That is a complete topology study by itself.

Run the private arm only if item 8 can be settled from existing code. Otherwise report it as not run, with the reason. Leave Pando, semantic annotation, intent judgments and centrality out of this study.
