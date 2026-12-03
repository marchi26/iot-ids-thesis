"""Run the approved 56-fit RF seed check without modifying the historical pilot."""
from __future__ import annotations

import argparse
import contextlib
import gc
import hashlib
import importlib.metadata
import io
import json
import os
import platform
import time
import traceback
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from threadpoolctl import threadpool_info, threadpool_limits

from audit_ton_iot_split import INITIAL, ROOT, git, load_inputs, require, sha256
from build_overlap_partitions import exact_groups, save_csv
from run_overlap_pilot import (CONFIGURATIONS, OUTPUT as PILOT, PARTITIONS, PHASES,
                               make_preprocessor, rows_for_fit, utc_now, write_json)
from verify_overlap_partitions import verify, verify_source

SEEDS = (1601, 1607, 1609, 1613)
PAPER = ROOT / "research/ton_iot_overlap_paper"
OUTPUT = PAPER / "rf_robustness/results"
PROTOCOL = PAPER / "results/robustness_protocol.md"
APPROVAL = "https://trello.com/c/iIwsJen1#comment-6b0f4099932519cb5c345636"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def snapshot(directory):
    return {p.relative_to(directory).as_posix(): sha256(p)
            for p in sorted(directory.rglob("*")) if p.is_file()}


def protected_snapshot():
    paths = [ROOT / "research/ton_iot_audit", PARTITIONS.parent, PAPER / "results"]
    return {p.relative_to(ROOT).as_posix(): sha256(p)
            for directory in paths for p in sorted(directory.rglob("*")) if p.is_file()}


def plan():
    return [(seed, phase, configuration) for seed in SEEDS
            for phase in PHASES for configuration in CONFIGURATIONS]


def fit_directory(output, seed, phase, configuration):
    return output / "fits" / f"seed_{seed}__{phase}__{configuration}"


def model_for_seed(seed, pilot):
    require(seed in SEEDS, "Seed outside approved scope")
    params = dict(pilot["models"]["random_forest"])
    require(params["random_state"] == 1103, "Unexpected pilot seed")
    params["random_state"] = seed
    model = RandomForestClassifier(**params)
    require(model.get_params() == params, "RF parameters/defaults changed")
    return model


def preflight():
    pilot = read_json(PILOT / "manifest.json")
    require(pilot["status"] == "completed" and pilot["completed_fits"] == 28, "Pilot incomplete")
    require(sha256(PARTITIONS / "manifest.json") == pilot["partition_manifest_sha256"], "Partitions changed")
    for name, expected in pilot["artifacts_sha256"].items():
        require(sha256(PILOT / name) == expected, f"Historical pilot artifact changed: {name}")
    source_checks = {name: verify_source(ROOT / name, digest)
                     for name, digest in pilot["source_sha256"].items()}
    with contextlib.redirect_stdout(io.StringIO()):
        partitions_check = verify(PARTITIONS)
    frame, initial, tasks = load_inputs(ROOT / "data/raw/train_test_network.csv", INITIAL)
    require(initial["dataset"] == pilot["dataset"], "Pilot dataset identity differs")
    require(platform.python_version() == pilot["python"], "Python version changed")
    packages = {name: importlib.metadata.version(name) for name in pilot["packages"]}
    require(packages == pilot["packages"], "Use the pinned pilot environment")
    membership = pd.read_csv(PARTITIONS / "row_groups.csv.gz")
    indices = pd.read_csv(PARTITIONS / "partition_indices.csv.gz")
    exposure = pd.read_csv(PARTITIONS / "fixed_test_subgroups.csv.gz")
    labels = tasks["multiclass"]["labels"]
    roles = pilot["feature_roles"]
    columns = roles["source_unique"]
    require(columns == tasks["multiclass"]["paths"]["B_baseline"], "Feature contract changed")
    require(np.array_equal(membership.row_id, np.arange(len(frame))), "Row membership changed")
    require(np.array_equal(membership["class"], labels), "Membership labels changed")
    require(np.array_equal(exact_groups(frame[columns]), membership.group_id), "Feature groups changed")
    fixed_test = tasks["multiclass"]["positions"]["test"]
    require(np.array_equal(exposure.row_id, fixed_test), "Test order changed")
    pool = tasks["multiclass"]["positions"]["train"]
    expected_exposure = membership.loc[fixed_test, "group_id"].isin(membership.loc[pool, "group_id"])
    require(np.array_equal(exposure.exposed_to_A, expected_exposure), "Exposure labels changed")
    for configuration in CONFIGURATIONS:
        train, test = rows_for_fit(indices, configuration, "refit")
        require(np.array_equal(test, fixed_test), "Fixed test differs")
        if configuration == "fixed_A":
            require(np.array_equal(np.sort(train), np.sort(pool)), "Original training pool differs")
    classes = pilot["classes"]
    require(classes == initial["tasks"]["multiclass"]["class_names"], "Class order changed")
    mapping = {label: index for index, label in enumerate(classes)}
    y = np.array([mapping[label] for label in labels], dtype=np.int64)
    return (pilot, frame[columns], y, labels, membership, indices, exposure,
            {"status": "PASS", "source_checks": source_checks, "partitions": partitions_check})


def run_fit(output, seed, phase, configuration, pilot, X, y, labels, membership, indices, exposure):
    train, evaluation = rows_for_fit(indices, configuration, phase)
    classes = pilot["classes"]
    require(set(y[train]) == set(range(len(classes))), "Training class missing")
    directory = fit_directory(output, seed, phase, configuration)
    directory.mkdir(parents=True, exist_ok=False)
    model = model_for_seed(seed, pilot)
    roles = pilot["feature_roles"]
    processor = make_preprocessor(roles["numeric"], roles["categorical"])
    timing = {}
    started = time.perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        tick = time.perf_counter()
        encoded = processor.fit_transform(X.iloc[train])
        timing["preprocessing_fit_seconds"] = time.perf_counter() - tick
        require(np.isfinite(encoded).all(), "Non-finite training features")
        tick = time.perf_counter()
        model.fit(encoded, y[train])
        timing["model_fit_seconds"] = time.perf_counter() - tick
        feature_count = encoded.shape[1]
        del encoded
        tick = time.perf_counter()
        encoded = processor.transform(X.iloc[evaluation])
        timing["evaluation_transform_seconds"] = time.perf_counter() - tick
        require(np.isfinite(encoded).all(), "Non-finite evaluation features")
        tick = time.perf_counter()
        probabilities = model.predict_proba(encoded)
        predicted = model.classes_[np.argmax(probabilities, axis=1)]
        timing["inference_seconds"] = time.perf_counter() - tick
        del encoded
    require(np.array_equal(model.classes_, np.arange(len(classes))), "Model class order changed")
    predictions = pd.DataFrame({"row_id": evaluation,
                                "group_id": membership.loc[evaluation, "group_id"].to_numpy(),
                                "y_true": labels[evaluation], "y_pred": np.asarray(classes)[predicted]})
    if phase == "refit":
        predictions["exposed_to_A"] = exposure.exposed_to_A.to_numpy()
    for index, label in enumerate(classes):
        predictions[f"probability_{label}"] = probabilities[:, index]
    save_csv(predictions, directory / "predictions.csv.gz")
    numeric = processor.named_transformers_["num"]
    categorical = processor.named_transformers_["cat"]
    preprocessing = {
        "fit_row_ids_sha256": hashlib.sha256(train.astype("<i8").tobytes()).hexdigest(),
        "numeric_imputation": numeric["imputer"].statistics_.tolist(),
        "numeric_mean": numeric["scaler"].mean_.tolist(),
        "numeric_scale": numeric["scaler"].scale_.tolist(),
        "categorical_imputation": [str(v) for v in categorical["imputer"].statistics_],
        "categories": [[str(v) for v in values] for values in categorical["onehot"].categories_],
        "encoded_feature_names": processor.get_feature_names_out().tolist()}
    write_json(directory / "preprocessing.json", preprocessing)
    historical = PILOT / "fits" / f"{phase}__{configuration}__random_forest" / "preprocessing.json"
    require(preprocessing == read_json(historical), "Fitted preprocessing differs from the pilot")
    timing["fit_total_seconds"] = time.perf_counter() - started
    records = [{"category": item.category.__name__, "message": str(item.message)} for item in caught]
    fit = {"seed": seed, "phase": phase, "configuration": configuration, "model": "random_forest",
           "params": model.get_params(), "train_rows": len(train), "evaluation_rows": len(evaluation),
           "encoded_features": feature_count, "timings": timing, "warnings": records,
           "preprocessing_sha256": sha256(directory / "preprocessing.json"),
           "predictions_sha256": sha256(directory / "predictions.csv.gz")}
    write_json(directory / "fit.json", fit)
    return fit


def run(output):
    require(not output.exists(), f"Output exists; refusing to overwrite or retry fits: {output}")
    protected = protected_snapshot()
    require(not any(output == ROOT / name or output in (ROOT / name).parents for name in protected),
            "Output would contain historical artifacts")
    started, started_at = time.perf_counter(), utc_now()
    print("Checking frozen dataset, environment, sources and all 17 partition configurations...", flush=True)
    pilot, X, y, labels, membership, indices, exposure, checks = preflight()
    source_paths = [Path(__file__), ROOT / "scripts/run_overlap_pilot.py",
                    ROOT / "scripts/audit_ton_iot_split.py", ROOT / "scripts/build_overlap_partitions.py",
                    ROOT / "scripts/verify_overlap_partitions.py", ROOT / "scripts/test_rf_robustness.py",
                    ROOT / "src/data/preprocess.py", ROOT / "src/utils/paths.py", ROOT / "config/config.yaml"]
    source_hashes = {p.relative_to(ROOT).as_posix(): sha256(p) for p in source_paths}
    manifest = {
        "stage": "SPLIT-03 approved RF model-seed robustness", "status": "running",
        "approval_url": APPROVAL, "approval_date": "2026-12-01T22:48:00+01:00",
        "started_at_utc": started_at, "execution_commit": git("rev-parse", "HEAD"),
        "working_tree_status_at_start": git("status", "--porcelain=v1", "--untracked-files=all"),
        "branch": git("branch", "--show-current"), "source_sha256": source_hashes,
        "protocol_sha256": sha256(PROTOCOL), "pilot_manifest_sha256": sha256(PILOT / "manifest.json"),
        "partition_manifest_sha256": sha256(PARTITIONS / "manifest.json"),
        "protected_files_sha256": protected, "dataset": pilot["dataset"], "classes": pilot["classes"],
        "feature_roles": pilot["feature_roles"], "python": platform.python_version(),
        "platform": platform.platform(), "processor": platform.processor(), "logical_cpus": os.cpu_count(),
        "machine_load": "Not measured; sequential execution on the local workstation",
        "packages": {name: importlib.metadata.version(name) for name in pilot["packages"]},
        "seeds": list(SEEDS), "configurations": CONFIGURATIONS, "phases": PHASES,
        "models_by_seed": {str(seed): model_for_seed(seed, pilot).get_params() for seed in SEEDS},
        "native_threads": 1, "planned_fits": 56, "completed_fits": 0,
        "warning_policy": "Stop after saving any warned fit; no automatic retries or parameter changes",
        "peak_memory": "Not measured"}
    output.mkdir(parents=True)
    write_json(output / "manifest.json", manifest)
    write_json(output / "preflight.json", checks)

    def event(kind, **values):
        record = {"time_utc": utc_now(), "event": kind, **values}
        with (output / "events.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(record) + "\n")
        print(json.dumps(record), flush=True)

    try:
        with threadpool_limits(limits=1):
            manifest["threadpools"] = threadpool_info()
            for seed, phase, configuration in plan():
                event("fit_started", seed=seed, phase=phase, configuration=configuration)
                fit = run_fit(output, seed, phase, configuration, pilot, X, y, labels, membership, indices, exposure)
                manifest["completed_fits"] += 1
                write_json(output / "manifest.json", manifest)
                event("fit_completed", seed=seed, phase=phase, configuration=configuration,
                      completed_fits=manifest["completed_fits"], timings=fit["timings"], warnings=fit["warnings"])
                require(not fit["warnings"], "Fit warning recorded; stop for supervisor review")
                gc.collect()
        require(manifest["completed_fits"] == 56, "Incomplete RF check")
        require(protected_snapshot() == protected, "Historical artifact changed during execution")
        require(all(sha256(ROOT / name) == digest for name, digest in source_hashes.items()),
                "Execution source changed during training")
        manifest["historical_files_unchanged"] = True
        manifest["status"] = "completed"
        event("campaign_completed", completed_fits=56)
    except Exception as error:
        manifest["status"] = "failed"
        manifest["error"] = f"{type(error).__name__}: {error}"
        event("campaign_failed", error=manifest["error"], traceback=traceback.format_exc())
        raise
    finally:
        manifest["finished_at_utc"] = utc_now()
        manifest["elapsed_seconds_including_preflight"] = time.perf_counter() - started
        manifest["artifacts_sha256"] = {name: digest for name, digest in snapshot(output).items()
                                         if name != "manifest.json"}
        write_json(output / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    run(args.output.resolve())
