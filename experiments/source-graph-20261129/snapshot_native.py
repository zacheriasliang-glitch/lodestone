"""Read-only freeze of a configured organ-record store; private artifacts stay local."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


NAME = re.compile(r"[a-z][a-z0-9_-]{0,47}\Z")
HANDLE = re.compile(r"[a-z][a-z0-9_-]{0,47}:[0-9a-f]{64}\Z")
MAX_BYTES = 16 * 1024 * 1024
RECORD_KEYS = {"schema", "owner", "kind", "payload", "links"}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode()


def validate_record(identity, raw):
    """Match RecordStore.read's byte, identity, schema and direct-link contract.

    Read validation permits unsorted link arrays; the study's lexical-policy gate
    checks their order separately. Missing dependencies remain unresolved edges.
    """
    if len(raw) > MAX_BYTES:
        raise ValueError("Organ record exceeds 16 MiB bound")
    if (not isinstance(identity, str) or HANDLE.fullmatch(identity) is None
            or hashlib.sha256(raw).hexdigest() != identity.partition(":")[2]):
        raise ValueError("Organ record identity mismatch")
    data = json.loads(raw)
    if (type(data) is not dict or set(data) != RECORD_KEYS
            or data["schema"] != "organ-record/v1"
            or data["owner"] != identity.partition(":")[0]
            or not isinstance(data["kind"], str) or NAME.fullmatch(data["kind"]) is None
            or type(data["payload"]) is not dict
            or type(data["links"]) is not list or len(data["links"]) > 32
            or any(not isinstance(link, str) or HANDLE.fullmatch(link) is None for link in data["links"])
            or len(set(data["links"])) != len(data["links"])
            or canonical(data) != raw):
        raise ValueError("Invalid immutable record schema: " + identity)
    return data


def _read_record(root, relative):
    """Bounded read with the same within-workspace symlink refusal as RecordStore."""
    root = Path(root).resolve()
    relative = Path(relative)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("Invalid record path")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlink in organ record path")
    if not current.is_file():
        raise ValueError("Organ record is not a regular file")
    if current.stat().st_size > MAX_BYTES:
        raise ValueError("Organ record exceeds 16 MiB bound")
    with current.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Organ record exceeds 16 MiB bound")
    return raw


def _record_paths(workspace):
    """Enumerate the declared record subtree without following directory aliases."""
    workspace = Path(workspace).resolve()
    organs = workspace / "organs"
    if organs.is_symlink():
        raise ValueError("Symlink in organ record path")
    if not organs.is_dir():
        raise ValueError("Configured organ-record directory is unavailable")
    paths = []
    for owner in sorted(organs.iterdir()):
        if owner.is_symlink():
            raise ValueError("Symlink in organ record path")
        if not owner.is_dir():
            continue
        records = owner / "records"
        if records.is_symlink():
            raise ValueError("Symlink in organ record path")
        if records.exists() and not records.is_dir():
            raise ValueError("Organ record directory is not a directory")
        if records.is_dir():
            paths.extend(records.glob("*.json"))
    return sorted(paths)


def freeze(active_file, destination):
    active_file, destination = Path(active_file), Path(destination)
    if destination.exists():
        raise ValueError("Refusing to replace an earlier private snapshot")
    active_bytes = active_file.read_bytes()
    workspace = Path(json.loads(active_bytes)["memory_workspace"]).resolve()
    paths = _record_paths(workspace)
    destination.mkdir(parents=True, mode=0o700)
    files = []
    for path in paths:
        raw = _read_record(workspace, path.relative_to(workspace))
        identity = path.parent.parent.name + ":" + path.stem
        validate_record(identity, raw)
        digest = hashlib.sha256(raw).hexdigest()
        target = destination / "records" / path.parent.parent.name / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        target.chmod(0o600)
        files.append({"node": identity, "source_relative": str(path.relative_to(workspace)),
                      "storage_path": str(target.relative_to(destination)),
                      "sha256": digest, "bytes": len(raw)})
    # A changed store is not silently accepted as one coherent observation.
    if paths != _record_paths(workspace):
        raise RuntimeError("Source file set changed during snapshot; retain failed attempt")
    for item in files:
        if hashlib.sha256(_read_record(workspace, item["source_relative"])).hexdigest() != item["sha256"]:
            raise RuntimeError("Source bytes changed during snapshot; retain failed attempt")
    if active_file.read_bytes() != active_bytes:
        raise RuntimeError("Configured workspace changed during snapshot")
    manifest = {"schema": "lodestone-private-record-snapshot/v1",
                "frozen_at": datetime.now(timezone.utc).isoformat(),
                "source_workspace": str(workspace), "active_sha256": hashlib.sha256(active_bytes).hexdigest(),
                "scope": "Complete configured memory-store history, not current seeds only",
                "private": True, "source_unchanged_during_snapshot": True, "files": files}
    (destination / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def extract(destination):
    destination = Path(destination)
    manifest = json.loads((destination / "MANIFEST.json").read_text())
    if (manifest.get("schema") != "lodestone-private-record-snapshot/v1"
            or manifest.get("private") is not True):
        raise ValueError("Unsupported private snapshot manifest")
    nodes = sorted(item["node"] for item in manifest["files"])
    if len(nodes) != len(set(nodes)):
        raise ValueError("Duplicate record identity in snapshot manifest")
    node_set = set(nodes)
    outgoing = {}
    sorted_arrays = 0
    key_order_invariant = True
    for item in manifest["files"]:
        identity = item["node"]
        if not isinstance(identity, str) or HANDLE.fullmatch(identity) is None:
            raise ValueError("Invalid snapshot record identity")
        owner, digest = identity.split(":")
        if item["storage_path"] != "records/" + owner + "/" + digest + ".json":
            raise ValueError("Snapshot path does not match record identity")
        raw = _read_record(destination, item["storage_path"])
        if len(raw) != item["bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError("Snapshot digest mismatch")
        data = validate_record(identity, raw)
        links = data["links"]
        sorted_arrays += links == sorted(links)
        # Reverse object-key order, keeping all values and arrays unchanged.
        reordered = json.loads(json.dumps(dict(reversed(list(data.items())))))
        key_order_invariant &= reordered["links"] == links
        outgoing[item["node"]] = [x if x in node_set else "unresolved:" + x for x in links]
    return {"nodes": nodes, "outgoing": outgoing,
            "direction": "citing-record -> dependency from top-level links only",
            "serialized_sorted_link_arrays": sorted_arrays,
            "json_object_key_order_invariant": key_order_invariant,
            "private": True}
