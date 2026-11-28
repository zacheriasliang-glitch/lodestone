# Final staging publication scope audit

The refreshed staging scan detected no raw private records, private scientific outcome values, credentials, or personal absolute paths. **The two private-control metadata exceptions found in the initial scan were removed from the public projection and verified in the final delta check below.** No remaining disclosure issue was detected within this bounded review.

Scope: all 122 regular files under `experiments/source-graph-20261129/` and `.github/workflows/source-graph-research.yml`, read at `2026-11-28T19:38:29.046203+00:00`. The public worktree's source base is commit `0e1871f5c9fe80b79efc8ab03eb6af4033b799aa`. The SHA-256 of the sorted `{path, sha256}` inventory, using repository-relative paths and compact JSON with sorted object keys, is `3ab5f6c8550632f733ea42b307b16f5c05762116120f983c875b44539cfe8d83`. This is a separate checkpoint from `publication-scope-audit.md`; neither earlier evidence nor files were overwritten.

| Check | Literal result |
|---|---|
| Old and new compressed outputs | All six `random-runs.json.gz` files were decompressed and scanned: each of the three public arms under both `results/` and `results-run-01/`. All decoded as UTF-8. |
| Private identity overlap | No exact match to any private snapshot record identifier or raw-record SHA-256 occurred in staged text, decompressed old/new results, or the workflow. The comparison read the existing private snapshot without changing or reproducing it. |
| Personal absolute paths and file URLs | No matching macOS/Linux personal-home paths, private temporary-root paths, Windows drive paths, or file URLs. |
| Credential and private share patterns | No private-key headers, recognized OpenAI/Anthropic/GitHub token shapes, Google document/file share links, or Notion page-ID share links. |
| Native record handles | No complete Bezoar or Loom handles. |
| File scope and encoding | No symlinks, special files, undecodable payloads, private snapshot/run directories, credentials, databases, bytecode caches, dependency directories, or raw stdout/stderr files. |
| Existing Claude text reviews | Curated `reviews/claude-methods-review.md` and `reviews/claude-results-review.md` were included in the full text scan. No raw review prompt or CLI receipt was included. |
| Scientific checks | Not repeated here. Result values, statistical interpretation, and reproduction correctness are outside this publication scope check. |

The two exceptions found at the initial checkpoint were methodological metadata rather than private scientific measurements:

1. `VALIDATION-AMENDMENT-02.json` names relative locations of preserved and authoritative private runs, including a `private_authoritative_run` field.
2. `validation/rerun-comparison-02.json` includes a private-control entry in `runs`, naming relative run locations and computation timestamps. It also records boolean validation assertions. No exact private metric or endpoint was observed in that entry.

For a strictly public-only comparison, omit the private-control entry and its run-location fields from the public projection, while preserving the original local record. A generic statement that the separately retained private control was also revalidated is sufficient methodological disclosure. This audit did not edit the staging files.

The workflow uses `contents: read`, normal push/pull-request/manual triggers, and a ten-minute Ubuntu job. It checks out the repository, selects Python 3.12, installs the pinned research requirements, runs the four named synthetic test modules, and invokes `verify_reproduction.py`. No secret interpolation, elevated token permission, `pull_request_target`, publishing command, model-provider command, or native-memory capture invocation was found. Dependency installation and hosted checkout use their normal network routes; the stated reproduction command consumes bundled study artifacts. This is a configuration inspection, not a security audit of dependency or action implementations.

The earlier documented exceptions remain: frozen public installation examples, standard system paths, public repository provenance, synthetic test attribution, and an explicitly identified collaboration agent label. They are not newly disclosed operator configuration. The complete final Claude review and `REVIEW.md` had not yet been added at the initial checkpoint; their coverage follows below. No publication, installed-runtime modification, private-state write, or model invocation was performed by this audit.

Final delta check completed at `2026-11-28T19:40:08.651372+00:00`: the following five final files passed personal-path, credential, private-share, native-handle and private-location pattern checks, and each had zero exact private-record identifier or raw-record SHA-256 overlaps. Paths in this table are relative to the experiment directory.

| Final file | SHA-256 |
|---|---|
| `REPORT.md` | `e7fb9d0521f51fcecd8d046738f3276a7919cf343a3df2e8100a015cd939fe92` |
| `REVIEW.md` | `4c64d52f4c321f2d9fc79c78a380d2fbcf98a711c2599a2a6fd5dbe59d5db0c4` |
| `reviews/claude-corrected-review.md` | `155393d9a3ea549d03d7bfe9e5eebb3468127f83830b7f7c3f5d1b176a1e6d1e` |
| `VALIDATION-AMENDMENT-02.json` | `8c4a041be8c1c393a9adae9cc95cd532550ead9a24ed4fca811db479c9ad6aa4` |
| `validation/rerun-comparison-02.json` | `639933c8a56fff551f3116c3bebcfbb9b84aa258671eef7e0656551eab7b3004` |

The amendment no longer contains `private_authoritative_run` or private run locations. The comparison now contains exactly the three public arms and no private-control row. Both contain an explicit `public_projection` note preserving the fact that full originals remain local. The corrected Claude review is supplied text with stated limits, not a raw CLI receipt. No later file changes are covered by these hashes. This audit note itself contains no private record identifiers, private source payloads, private result values, or operator-specific absolute paths.
