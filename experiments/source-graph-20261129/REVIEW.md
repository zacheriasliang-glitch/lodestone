# Review and validation record

**Accepted with limits.** Claude Code reviewed the supplied methods, results and corrected report. Codex performed local validation and bounded source audits. This acceptance applies to the frozen topology study, not to semantic improvement or a product release.

## Claude collaboration

The user requested collaboration with Claude Lodestone. Proposals, methods and correction notes were sent through the existing append-only local mailbox. No reply from the historical interactive session was observed during this study. Three separate bounded Claude Code sessions ran through the existing Claude Pro subscription using the Sonnet alias, with tools and MCP disabled. They reviewed supplied text; they did not independently access a checkout, execute tests or verify the private arm. No API-key fallback was used.

1. [Methods review](reviews/claude-methods-review.md): eight corrections adopted in the sealed protocol before topology outcomes.
2. [Results review](reviews/claude-results-review.md): required corrections R1–R5. The [prior report](reviews/REPORT-before-results-review.md), old public results in `results-run-01/`, and [prior runner](reviews/run_study-before-label-fix.py) remain available.
3. [Corrected-results review](reviews/claude-corrected-review.md): **ACCEPT WITH LIMITS**, no remaining required correction to scientific results. Its three nonblocking wording/provenance suggestions were applied: old result paths identified, same-agent reconstruction stated, and dead ends distinguished from external exits. Its reference to pending 47-test validation describes what was supplied at review time; Codex subsequently verified the staged package locally.

Public review files contain the review text and scope. Raw CLI JSON responses/inputs, including `reviews/claude-results.json` cited by hash in audits, remain local to exclude account and transport metadata. Those receipt hashes identify local evidence; their publication is not a claim that the receipts are bundled.

## Codex checks

- [Predetermined extraction audit](reviews/extraction-audit.md): 102 occurrences across seven fixed documents, blinded to topology outcomes. The auditor wrote the measurement engine, not the extractor. Coverage limits and an initially incorrect audit assumption are retained.
- [Post-outcome targeted audit](reviews/targeted-outcome-audit.md): checks the three headline source links and reconstructs endpoint differences/SCCs separately, by that same agent. This is not independent replication or human validation.
- [Runner review](reviews/runner-review.md): schema/size/symlink and order-label corrections recorded in amendment01 before public outcomes.
- Amendment02 corrects a public result-description error; all scientific values and raw outcomes remain identical, as recorded in `validation/rerun-comparison-02.json`.
- `validation/package-synthetic.log`: **47 tests passed** in the staged package.
- `validation/package-reproduction.json`: all three public arms, 52 frozen sources and 200 controls per arm reproduced offline; only computation timestamps excluded, gzip compared after decompression.
- `validation/public-commit-membership.json`: all frozen bytes and blob IDs match the pinned commit/tree in the local Git object store. This is not publisher authentication.
- Public scope audit excludes private raw records, source handles, detailed private outcomes and review-transport metadata. Final repository automation status belongs to the PR/check records and is not preclaimed here.

Research model calls: zero. The reviewer conversations above are collaboration, not study trials. Installed runtimes, model weights and existing frozen model studies were unchanged. The candidate retention lesson is advice; no demonstrated learning fold is claimed.
