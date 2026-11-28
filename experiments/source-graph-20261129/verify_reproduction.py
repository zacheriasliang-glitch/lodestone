"""Re-extract and reproduce public study results using only the bundled snapshot."""
from pathlib import Path
import hashlib
import gzip
import json
import tempfile

from extract_graph import extract_arm, ARMS
from run_study import run_arm


def verify(root):
    root = Path(root)
    manifest = json.loads((root / "public-snapshot/manifest.json").read_text())
    for item in manifest["files"]:
        raw = (root / "public-snapshot" / item["storage_path"]).read_bytes()
        actual_blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if actual_blob != item["blob_id"]:
            raise AssertionError("Git blob identity mismatch: " + item["path"])
    with tempfile.TemporaryDirectory(prefix="lodestone-graph-reproduction-") as temporary:
        temporary = Path(temporary)
        for arm in ARMS:
            extracted = extract_arm(root / "public-snapshot", manifest, arm)
            stored_graph = json.loads((root / (arm + ".json")).read_text())
            if extracted != stored_graph:
                raise AssertionError("Extraction differs: " + arm)
            graph = temporary / (arm + ".json")
            graph.write_text(json.dumps(extracted, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
            result = run_arm(graph, temporary / arm)
            expected = json.loads((root / "results" / arm / "RESULT.json").read_text())
            for data in (result, expected):
                data.pop("computed_at")
            if result != expected:
                raise AssertionError("Study metrics/provenance differ: " + arm)
            for name in ["first.json", "last.json", "random-pairs.json", "random-runs.json.gz"]:
                actual = (temporary / arm / name).read_bytes()
                original = (root / "results" / arm / name).read_bytes()
                # gzip header OS bytes may differ across Python versions.
                # The retained uncompressed outcome bytes must be identical.
                if name.endswith(".gz"):
                    actual, original = gzip.decompress(actual), gzip.decompress(original)
                if actual != original:
                    raise AssertionError("Raw outcomes differ: " + arm + "/" + name)
    return {"status": "REPRODUCED", "public_arms": len(ARMS),
            "frozen_files": len(manifest["files"]), "random_replicates_per_arm": 200,
            "excluded_from_comparison": ["computed_at"], "model_calls": 0}


if __name__ == "__main__":
    print(json.dumps(verify(Path(__file__).resolve().parent), indent=2))
