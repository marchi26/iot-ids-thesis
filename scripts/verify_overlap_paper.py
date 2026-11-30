"""Verify SPLIT-03, replay existing analyses and compare a fresh build; no fits."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from build_overlap_paper import (ERRORS, HISTORY, PACKAGE, ROOT, build, require, sha256,
                                 snapshot, write_json)
from explain_overlap_errors import analyze
from verify_overlap_pilot import verify_pilot


def equivalent_text(path, expected, expected_lf=None):
    actual = sha256(path)
    if actual == expected:
        return "exact"
    if expected_lf is not None:
        import hashlib
        normal = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        require(normal == expected_lf, f"Source content changed: {path.name}")
        return "LF_CRLF_only"
    raise ValueError(f"Artifact changed: {path}")


def check_history(manifest):
    for key, folder in (("audit", ROOT / "research/ton_iot_audit"), ("overlap", HISTORY)):
        expected = manifest["historical_files_sha256"][key]
        require(set(snapshot(folder)) == set(expected), f"Historical file inventory changed: {key}")
        for name, digest in expected.items():
            equivalent_text(folder / name, digest, manifest["historical_text_sha256_lf"][key].get(name))


def verify(directory):
    destination = directory / "verification.json"
    require(not destination.exists(), "Verification already exists; do not overwrite a historical verification")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    require(manifest["training_executed"] is False, "Unexpected training in paper manifest")
    source_checks = {}
    for name, expected in manifest["inputs_sha256"].items():
        source_checks[name] = equivalent_text(ROOT / name, expected, manifest["text_inputs_sha256_lf"].get(name))
    for name, expected in manifest["artifacts_sha256"].items():
        equivalent_text(directory / name, expected)
    check_history(manifest)
    before = {"audit": snapshot(ROOT / "research/ton_iot_audit"), "overlap": snapshot(HISTORY)}

    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        pilot = verify_pilot(HISTORY / "pilot/results", include_analysis=True)
    tests = []
    for name in ("test_overlap_errors.py", "test_overlap_paper.py"):
        process = subprocess.run([sys.executable, str(ROOT / "scripts" / name)], cwd=ROOT,
                                 text=True, capture_output=True)
        require(process.returncode == 0, f"Tests failed: {name}\n{process.stdout}\n{process.stderr}")
        tests.append({"script": name, "sha256": sha256(ROOT / "scripts" / name),
                      "exit_code": process.returncode, "output": process.stdout + process.stderr})
    (ROOT / "build").mkdir(exist_ok=True)
    # Only temporary, generated material is removed by TemporaryDirectory.
    with tempfile.TemporaryDirectory(prefix="split03-verify-", dir=ROOT / "build") as temporary:
        temporary = Path(temporary)
        with contextlib.redirect_stdout(log):
            analyze(HISTORY / "pilot/results", temporary / "errors")
        error_files = ("class_changes.csv", "error_transitions.csv", "prediction_transitions.csv", "report.md")
        for name in error_files:
            require((temporary / "errors" / name).read_bytes() == (ERRORS / name).read_bytes(),
                    f"Error-analysis replay differs: {name}")
        with contextlib.redirect_stdout(log):
            build(temporary / "paper")
        for name in manifest["artifacts_sha256"]:
            require((temporary / "paper" / name).read_bytes() == (directory / name).read_bytes(),
                    f"Paper replay differs: {name}")
    require(before == {
        "audit": snapshot(ROOT / "research/ton_iot_audit"), "overlap": snapshot(HISTORY)}, "Historical artifact changed after verification")
    report = {"status": "PASS", "training_executed": False,
              "finished_at_utc": datetime.now(timezone.utc).isoformat(),
              "paper_manifest_sha256": sha256(directory / "manifest.json"),
              "verifier_sha256": sha256(Path(__file__)), "source_checks": source_checks,
              "historical_files_unchanged": True,
              "pilot": pilot, "additional_tests": tests,
              "error_analysis_rebuilt_byte_identical": list(error_files),
              "paper_rebuilt_byte_identical": list(manifest["artifacts_sha256"])}
    write_json(destination, report)
    print("PASS: saved pilot predictions/metrics, error-analysis replay, paper replay and tests; no new fits.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=PACKAGE / "results")
    args = parser.parse_args()
    try:
        verify(args.directory.resolve())
    except (ValueError, FileNotFoundError) as error:
        parser.exit(1, f"Paper verification stopped: {error}\n")
