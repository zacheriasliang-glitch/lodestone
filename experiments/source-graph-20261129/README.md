# Lodestone first-link research

The first-link rule creates a small Quickstart/Nurarihyon navigation loop in the frozen public corpus: 3 of 33 starting documents reach it under first-link selection, and none under last-link selection. The imposed policies change 16 endpoints. This does not establish a production retrieval defect, a conceptual foundation, or semantic learning. Read the [full report](REPORT.md) and [method/review record](REVIEW.md).

The dataset is frozen at public commit `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`. All 52 canonical Markdown source files, their Git identities, all three extraction ledgers and all public outcomes are bundled. Each arm uses the same 33 starting documents and 200 deterministic control seeds. Private memory records and outcomes are excluded from this distribution.

## Reproduce

Use Python 3.12 and a separate virtual environment (the source supports Python 3.10+, but CI uses 3.12). From the repository root:

```sh
python3 -m venv .venv-source-graph
.venv-source-graph/bin/python -m pip install -r experiments/source-graph-20261129/requirements.txt
cd experiments/source-graph-20261129
../../.venv-source-graph/bin/python -B -m unittest -v test_extract_graph.py test_graph_metrics.py test_snapshot_native.py test_run_study_labels.py
../../.venv-source-graph/bin/python -B verify_reproduction.py
```

On Windows, create the environment with `py -3 -m venv .venv-source-graph` and use its `Scripts/python.exe` instead of `bin/python`. Git must be installed for the synthetic snapshot tests. Dependency installation uses the network; analysis and reproduction use only the bundled files, with no API key, account, model or runtime installation.

`verify_reproduction.py` checks Git blob identities, reconstructs all three extraction ledgers, recomputes first/last and all 200 controls, and compares the metrics and raw per-start outcomes. Only computation timestamps are omitted; gzip payloads are compared after decompression to ignore platform header differences. It writes into a temporary directory and preserves the originals.

For a new separately scoped capture, `extract_graph.py snapshot --repo PATH --ref COMMIT --out NEW_DIRECTORY` reads immutable objects from the explicit public Lodestone origin. The recorded experiment's manifest and protocol define its exact frozen membership. Do not replace its snapshot with current main and call that a reproduction.

`graph_metrics.py` can analyze an explicitly supplied graph; `run_study.py INPUT.json NEW_OUTPUT_DIRECTORY` applies the recorded policies. First/last operate on stable first-occurrence-distinct targets; random sorts unique targets and maps SHA-256 of compact UTF-8 JSON `[seed,node_id]` modulo their count. Candidate order is preserved in the extraction ledger. Exact endpoints distinguish every cycle, dead-end record, missing target, boundary and external URL.

The optional `snapshot_native.py` helper is read-only with respect to an explicitly selected local organ-record store; callers must choose a new private destination. Its synthetic tests use temporary records. This public reproduction does not inspect any installed memory store.

## Preserved corrections

`results/` is authoritative. `results-run-01/` preserves the earlier public run whose hop-distribution description incorrectly said “across fixed seeds.” `reviews/run_study-before-label-fix.py` preserves its runner. `VALIDATION-AMENDMENT-02.json` and `validation/rerun-comparison-02.json` show that only descriptions, computation timestamps and runner hash changed; scientific values and raw outcomes are identical. The prior report and Claude reviews are retained in `reviews/`.
