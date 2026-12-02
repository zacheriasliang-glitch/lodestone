# Study 2: order and citation structure in recorded sources

The predeclared first-reference prediction did not meet its criterion. Among 35 eligible Markdown receipts, 10 placed a GOVERNANCE or ORIENTATION reference first: 28.6%, against a within-list permutation expectation of 22.6%. The upper-tail score was q = 0.20218, above the declared threshold of 0.025. The observed difference was positive, at 5.98 percentage points; this result does not establish either enrichment or the absence of an effect.

This study examines the order and graph structure of recorded references in one frozen lifecycle archive. It does not measure whether a reference was actually read, whether it justified a decision, or whether memory improved model behavior. The calculations completed on 29 November 2026 after the method seal, using 10,000 deterministic permutations and no model calls. See [METHODS.md](METHODS.md) for the extraction contract and [REVIEW.md](REVIEW.md) for the actual collaborator's audits, result review, and subsequent reconciliation.

## Coverage and the confirmatory subset

The frozen population contains 140 lifecycle receipts: 88 Markdown and 52 JSON. H1 selects at most one ordered basis list per receipt, following the fixed field priority, and requires at least two occurrences. JSON and Markdown results remain separate.

| Format | Eligible for H1 | Other records |
|---|---:|---|
| Markdown | 35 of 88 | 24 without a list, 26 with unsupported text, 3 selected singletons |
| JSON | 41 of 52 | 11 with unresolved selected-field shape |

These are extraction boundaries, not evidence that the excluded records lack dependencies. The collaborator had already observed an ordering pattern in JSON before the design was fixed, so all JSON results are exploratory. The confirmatory criterion applies only to Markdown, primary role coding, rank one. Markdown also had disclosed extraction-audit exposure; this is a declared format subset, not an independent replication. [Coverage data](results/coverage.json).

## H1: position in the selected list

The primary coding counts GOVERNANCE and ORIENTATION as one, and all other roles, including UNKNOWN and AMBIGUOUS, as zero. Each eligible receipt has equal weight. E is the average within-list fraction of the counted roles; q includes ties and the plus-one correction. The table reports descriptive ranks alongside the single confirmatory comparison.

| Format and rank | Count | Observed share S | Expected share E | Upper-tail q | Interpretation |
|---|---:|---:|---:|---:|---|
| Markdown, first | 10/35 | 28.6% | 22.6% | 0.20218 | Predeclared criterion **not met** |
| Markdown, second | 15/35 | 42.9% | 22.6% | 0.00020 | Descriptive |
| Markdown, third | 12/34 | 35.3% | 23.3% | 0.02390 | Descriptive |
| Markdown, last | 0/35 | 0.0% | 22.6% | 1.00000 | Descriptive |
| JSON, first | 24/41 | 58.5% | 31.9% | 0.00030 | Exploratory; prior exposure |
| JSON, second | 29/41 | 70.7% | 31.9% | 0.00010 | Exploratory |
| JSON, third | 23/40 | 57.5% | 30.2% | 0.00020 | Exploratory |
| JSON, last | 5/41 | 12.2% | 31.9% | 0.99980 | Exploratory |

The third-rank population omits lists shorter than three occurrences, so its expectation can differ from the other ranks. These are upper-tail comparisons; the last-rank q values do not test depletion. Descriptive scores are not additional confirmatory discoveries or a replacement for the failed first-rank criterion. [Full H1 aggregates](results/H1-main.json).

The Markdown first-rank sensitivities also do not establish the predeclared enrichment:

| Sensitivity | Count | S | E | q |
|---|---:|---:|---:|---:|
| Exclude exact-sorted lists; primary coding | 9/33 | 27.3% | 21.9% | 0.24258 |
| Count UNKNOWN and AMBIGUOUS as one | 33/35 | 94.3% | 93.5% | 0.60504 |
| Both changes | 31/33 | 93.9% | 94.1% | 0.72563 |
| Original-v1 parser; primary coding | 7/18 | 38.9% | 33.5% | 0.38746 |
| Heading-declared selected fields only; primary coding | 0/11 | 0.0% | 4.5% | 1.00000 |

The confirmatory criterion is disabled in the original-parser and heading-only analyses. The original-v1 comparison changes the complete parser version, not just heading syntax. [Original-v1 aggregates](results/H1-original-v1.json); [heading-only aggregates](results/H1-heading-only.json).

Changing the uncertain-role coding raises the first-rank count from 10 to 33 in the same 35 Markdown lists. Therefore 23 first entries are classified UNKNOWN or AMBIGUOUS. This arithmetic does not establish that those entries are free text, repository metadata, or context lines. Role and resolution status are different fields. The suggestion that context lines push governance or orientation references to later ranks remains an untested explanation; this study did not identify that mechanism or test a revised “first path-like item” rule.

## H2: citation and predecessor graphs

H2 is descriptive. Relation B captures recorded basis references; relation P captures supported predecessor references. Unique edges determine graph topology, while occurrence counts retain repetitions. Each projection begins from all 140 receipts.

| B projection | Total graph nodes | Unique edges | Recorded edge occurrences | Top-five share of unique edges |
|---|---:|---:|---:|---:|
| Logical documents | 977 | 1,295 | 1,328 | 13.67% |
| Revision-qualified artifacts | 1,248 | 1,328 | 1,328 | 6.40% |

The five highest logical indegrees are 43, 39, 38, 36, and 21; the corresponding five largest values in the versioned projection are 18, 18, 17, 17, and 15. In the logical graph, 12 GOVERNANCE nodes receive 187 unique citations, or 14.44% of all unique B edges. The top five GOVERNANCE nodes receive 131 of those citations, or 70.05% within that role. These concentrations depend on the declared node-identity policy; they do not establish a semantic attractor or explain why citations were made. [Logical B aggregates](results/H2-B-logical.json); [versioned B aggregates](results/H2-B-versioned.json).

| P projection | Nodes | Unique edges | Recorded edge occurrences | Observed roots | Maximum longest-path distance |
|---|---:|---:|---:|---:|---:|
| Frozen-citation primary | 140 | 36 | 40 | 120 | 12 |
| Context-versioned sensitivity | 140 | 33 | 37 | 121 | 12 |

P is sparse under either identity policy. Distances count edges in the component-condensation graph. An observed root means no represented outgoing edge in this capture, not an ultimate foundation or proof that no predecessor exists. The frozen-citation policy joins certain unpinned exact references to bodies observed at the frozen snapshot; it does not prove that those bytes were the historical versions cited. [Frozen-citation P aggregates](results/H2-P-frozen-citation.json); [context-versioned P aggregates](results/H2-P-context.json).

## What this establishes

The archive supports a bounded description of recorded reference order, extraction coverage, and citation structure. The primary Markdown first-rank prediction did not meet its declared criterion. The later-rank pattern and the stronger JSON pattern remain descriptive or exploratory. Graph concentration changes substantially when document versions are kept separate.

No causal conclusion about formatting, relevance, house rules, or author intent follows. No learning, weight update, or improvement in decision quality was tested. The raw archive, item identities, and detailed audit material remain private. Public aggregates and generic code permit inspection of the calculations and recomputation of aggregate scores, but do not permit independent reconstruction of the private corpus extraction or its permutations.
