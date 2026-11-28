# Publication scope audit

Disposition: **no private-data disclosure detected in the inspected staging checkpoint, with the exceptions and limits below.** This is a scope and content check, not a security certification or a review of the scientific result values.

Checked `experiments/source-graph-20261129/` in the public staging worktree at base commit `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`. The checkpoint at `2026-11-28T19:35:33.120016+00:00` contained 92 regular files, including three gzip files. The audit read every file and decompressed all three gzip payloads. It found no symlinks or other special files. The SHA-256 of the sorted list of `{path, sha256}` entries, encoded as compact JSON with sorted object keys, was `4d511cfe924273ecf7b3cb60f96216e4dd1f5628a45cdfddf7ff11ae6410e6ab`. Paths in that inventory are relative to the experiment directory.

| Check | Result |
|---|---|
| Frozen public source custody | All 52 bundled Markdown source files were byte-for-byte equal to `git show COMMIT:PATH` at the pinned public commit. |
| Personal filesystem references | No concrete macOS or Linux user-home paths, private temporary-root paths, Windows drive paths, or file URLs were detected. Generic public documentation examples are listed below. |
| Credentials and private shares | No private-key headers, recognized OpenAI/Anthropic/GitHub token shapes, Google document/file share links, or Notion page-ID share links were detected. This is a pattern scan, not authentication or secret validation. |
| Native record disclosure | No complete Bezoar or Loom handle strings were detected. Comparison against the private snapshot's record identifiers and raw-file SHA-256 values found no exact matches in staged text or decompressed results. The private identifiers, hashes, payloads, and outcomes are not reproduced here. |
| File and directory scope | No private snapshot directory, private run directory, credential file, database, bytecode cache, repository metadata directory, or dependency directory was present in the experiment bundle. |
| Review transport artifacts | No raw Claude review inputs, JSON responses, stdout, or stderr files were present. The inspected review files were the curated extraction and runner audits. |
| Attribution and account-like strings | Identified repository-owner strings were public repository provenance and public-source links. The email-like matches were Git SSH endpoint syntax and an invalid-domain synthetic test identity. |
| Text decoding | Every regular file, or its decompressed gzip payload, decoded as UTF-8. No uninspected binary payload was encountered. |

Retained exceptions are evidence or portable examples already present in the public source, not newly disclosed machine configuration:

- `public-snapshot/sources/desktop/README.md:249` and `:275` contain generic home-relative installation examples. Other lines name standard system utilities. These are frozen public documentation bytes, not the operator's resolved paths.
- `public-snapshot/sources/docs/supplied-candidates.md:13` contains a generic temporary-directory example. `extract_graph.py:1` contains its standard interpreter shebang.
- `reviews/extraction-audit.md:7` contains a collaboration agent identifier that resembles a root-directory path. The surrounding sentence identifies it as an agent label, not a filesystem source or credential.
- The public repository owner, public Git commit and blob identities, and links already present in the frozen corpus are preserved for attribution and reproducibility. This includes pre-existing references to other repositories; this audit did not test their current accessibility.
- `PROTOCOL-v2.md`, `VALIDATION-AMENDMENT-01.json`, and the runner audit acknowledge a separately retained private control and validation amendment. Those methodological descriptions do not include its exact source records, identifiers, endpoints, or run results.

The audit also scanned the current report and result files for disclosure patterns, but did not validate their scientific values. Those files were scheduled for update. This checkpoint therefore does not certify later replacements or additions, including this audit note and the retrieval-inspection note. Repeat the same scope and pattern checks on the final copy before publication. Files outside the experiment directory, including the proposed workflow, were outside this check. No publication, source edit, installed-runtime edit, model invocation, or private-state mutation was performed by this audit.
