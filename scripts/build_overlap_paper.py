"""Build SPLIT-03 from saved SPLIT-02 artifacts, without fitting any model."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "research/ton_iot_overlap_impact"
PILOT = HISTORY / "pilot/results"
ERRORS = HISTORY / "error_analysis/results"
PACKAGE = ROOT / "research/ton_iot_overlap_paper"
BASE_COMMIT = "41e07533f600a2e2f2a15ac6126ee8f64d9eea95"
CONFIGURATIONS = ["fixed_A", "fixed_B"] + [f"fixed_C_{s}" for s in (601, 701, 809, 907, 1009)]
MODELS = {"logistic_regression": "LR", "random_forest": "RF"}
SUBGROUPS = ("all", "exposed", "non_exposed")
NEW_SEEDS = (1601, 1607, 1609, 1613)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(directory):
    return {p.relative_to(directory).as_posix(): sha256(p)
            for p in sorted(directory.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def text_snapshot_lf(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file()
            and (p.suffix in (".md", ".txt", ".py") or p.name == ".gitattributes")}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def write_csv(frame, path):
    frame.to_csv(path, index=False, lineterminator="\n", float_format="%.15g")


def markdown_table(frame):
    rows = [[str(value) for value in row] for row in frame.itertuples(index=False, name=None)]
    return "\n".join("| " + " | ".join(row) + " |" for row in
                     [list(frame.columns), ["---"] * len(frame.columns)] + rows)


def select_one(frame, **criteria):
    mask = pd.Series(True, index=frame.index)
    for column, value in criteria.items():
        mask &= frame[column].eq(value)
    selected = frame.loc[mask]
    require(len(selected) == 1, f"Expected one row: {criteria}; found {len(selected)}")
    return selected.iloc[0]


def summary_table(metrics, per_class):
    rows = []
    for model, short in MODELS.items():
        for configuration in CONFIGURATIONS:
            row = select_one(metrics, phase="refit", model=model,
                             configuration=configuration, subgroup="all")
            normal = select_one(per_class, model=model, subgroup="all",
                                configuration="fixed_B", **{"class": "normal"})
            # In one-vs-rest metrics for 'normal', FN are false attack alerts.
            # Use rates for every configuration; the saved class counts cross-check A/B.
            normal_support = int(normal.rows)
            require(0 < normal_support < int(row.rows), "Invalid normal/attack denominators")
            false_alarms = round(float(row.fpr) * normal_support)
            missed_attacks = round(float(row.fnr) * (int(row.rows) - normal_support))
            if configuration in ("fixed_A", "fixed_B"):
                suffix = "A" if configuration == "fixed_A" else "target"
                require(false_alarms == int(normal[f"fn_{suffix}"]), "False-alarm count mismatch")
                require(missed_attacks == int(normal[f"fp_{suffix}"]), "Missed-attack count mismatch")
            rows.append({"model": short, "configuration": configuration.removeprefix("fixed_"),
                         "test_rows": int(row.rows), "test_groups": int(row.groups),
                         "macro_f1": row.macro_f1, "balanced_accuracy": row.balanced_accuracy,
                         "fpr": row.fpr, "fnr": row.fnr,
                         "false_alarms": false_alarms, "missed_attacks": missed_attacks})
    return pd.DataFrame(rows)


def contrast_data(pairs, metrics):
    rows = []
    for model in MODELS:
        for subgroup in SUBGROUPS:
            a = select_one(metrics, phase="refit", configuration="fixed_A", model=model, subgroup=subgroup)
            b = select_one(metrics, phase="refit", configuration="fixed_B", model=model, subgroup=subgroup)
            cs = metrics[(metrics.phase == "refit") & (metrics.model == model)
                         & (metrics.subgroup == subgroup) & metrics.configuration.isin(CONFIGURATIONS[2:])]
            require(len(cs) == 5, "All five C controls are required")
            for contrast, expected in (("B_minus_A", b.macro_f1 - a.macro_f1),
                                       ("B_minus_mean_C", b.macro_f1 - cs.macro_f1.mean())):
                row = select_one(pairs, model=model, subgroup=subgroup, contrast=contrast, metric="macro_f1")
                require(np.isclose(row.estimate, expected, atol=1e-12, rtol=0), "Paired contrast mismatch")
                require(row.ci_low <= row.ci_high and 0 < row.valid_replicates <= 2000, "Invalid interval")
                rows.append({"model": MODELS[model], "subgroup": subgroup, "contrast": contrast,
                             "estimate_pp": row.estimate * 100, "ci_low_pp": row.ci_low * 100,
                             "ci_high_pp": row.ci_high * 100, "valid_replicates": int(row.valid_replicates),
                             "rows": int(a.rows), "groups": int(a.groups)})
    return pd.DataFrame(rows)


def contribution_data(changes, metrics):
    selected = changes[(changes.model == "random_forest") & (changes.subgroup == "exposed")]
    b = selected[selected.configuration == "fixed_B"].sort_values("class").copy()
    require(len(b) == 10 and b["class"].nunique() == 10, "Expected ten classes")
    result = b[["class", "rows", "groups", "f1_A", "f1_target", "macro_f1_contribution_pp"]].rename(
        columns={"f1_target": "f1_B", "macro_f1_contribution_pp": "B_minus_A_contribution_pp"})
    for configuration in CONFIGURATIONS[2:]:
        c = selected[selected.configuration == configuration].sort_values("class")
        require(len(c) == 10, "Missing per-class C control")
        require(np.array_equal(c[["class", "rows", "groups"]].to_numpy(), b[["class", "rows", "groups"]].to_numpy()),
                "Class supports differ between controls")
        result[f"{configuration.removeprefix('fixed_')}_minus_A_contribution_pp"] = c.macro_f1_contribution_pp.to_numpy()
    for configuration in CONFIGURATIONS[1:]:
        expected = (select_one(metrics, phase="refit", configuration=configuration, model="random_forest", subgroup="exposed").macro_f1
                    - select_one(metrics, phase="refit", configuration="fixed_A", model="random_forest", subgroup="exposed").macro_f1) * 100
        column = f"{configuration.removeprefix('fixed_')}_minus_A_contribution_pp"
        require(np.isclose(result[column].sum(), expected, atol=1e-11, rtol=0), "Class decomposition mismatch")
    require(np.all(result.groups <= result.rows), "Group support exceeds row support")
    return result.reset_index(drop=True)


def cost_projection(timings):
    rf = timings[timings.model == "random_forest"]
    expected = {(phase, config) for phase in ("diagnostic", "refit") for config in CONFIGURATIONS}
    require(len(rf) == 14 and set(zip(rf.phase, rf.configuration)) == expected, "RF timing coverage mismatch")
    require(np.isfinite(rf.fit_total_seconds).all() and (rf.fit_total_seconds > 0).all(), "Invalid RF timings")
    rows = []
    for phase, group in rf.groupby("phase", sort=True):
        rows.append({"phase": phase, "observed_seed": 1103, "observed_fits": len(group),
                     "observed_fit_total_seconds": group.fit_total_seconds.sum(),
                     "observed_model_fit_seconds": group.model_fit_seconds.sum(),
                     "proposed_new_seeds": len(NEW_SEEDS), "proposed_new_fits": len(group) * len(NEW_SEEDS),
                     "projected_fit_total_seconds": group.fit_total_seconds.sum() * len(NEW_SEEDS),
                     "status": "projection_only_not_executed"})
    return pd.DataFrame(rows)


def make_figures(contrasts, contributions, output):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "savefig.dpi": 220})
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.1), sharex=True, sharey=True)
    names = {"all": "All (42,209 rows)", "exposed": "Exposed (6,963 rows)",
             "non_exposed": "Non-exposed (35,246 rows)"}
    for ax, model in zip(axes, ("LR", "RF")):
        for offset, contrast, color, marker, label in [(-.11, "B_minus_A", "#176a8a", "o", "B - A"),
                                                    (.11, "B_minus_mean_C", "#b24a32", "s", "B - mean C")]:
            rows = contrasts[(contrasts.model == model) & (contrasts.contrast == contrast)].set_index("subgroup").loc[list(SUBGROUPS)]
            y = np.arange(3) + offset
            ax.hlines(y, rows.ci_low_pp, rows.ci_high_pp, color=color, linewidth=1.8)
            ax.scatter(rows.estimate_pp, y, color=color, marker=marker, label=label, zorder=3, s=32)
        ax.axvline(0, color="#777777", linewidth=.8, linestyle="--")
        ax.set_title(model, fontweight="bold")
        ax.set_yticks(range(3), [names[s] for s in SUBGROUPS])
        ax.set_xlabel("Macro-F1 difference (percentage points)")
        ax.grid(axis="x", alpha=.18)
    axes[0].invert_yaxis()
    axes[1].legend(loc="lower left", fontsize=9)
    fig.tight_layout()
    fig.savefig(output / "figure_1_contrasts.png", metadata={"Software": "Matplotlib"})
    plt.close(fig)

    fig, (ax, support) = plt.subplots(1, 2, figsize=(10, 4.8), gridspec_kw={"width_ratios": [3.5, 1]}, sharey=True)
    y = np.arange(len(contributions))
    ax.barh(y, contributions.B_minus_A_contribution_pp, height=.6, color="#176a8a", label="B - A")
    palette = ["#b24a32", "#4b7b36", "#9b6c19", "#6f4c8e", "#424242"]
    for i, (config, color) in enumerate(zip(CONFIGURATIONS[2:], palette)):
        name = config.removeprefix("fixed_")
        ax.scatter(contributions[f"{name}_minus_A_contribution_pp"], y + (i - 2) * .09,
                   marker="|", s=75, color=color, label=f"{name} - A", zorder=4)
    ax.axvline(0, color="#777777", linewidth=.8)
    ax.set_yticks(y, contributions["class"])
    ax.invert_yaxis()
    ax.set_xlabel("Contribution to exposed RF Macro-F1 change (pp)")
    ax.grid(axis="x", alpha=.15)
    ax.legend(loc="lower left", ncol=2, fontsize=8, framealpha=.95)
    support.set_xlim(0, 1)
    support.axis("off")
    support.set_title("True-class support\nRows / groups", fontsize=10)
    for pos, row in enumerate(contributions.itertuples()):
        support.text(.5, pos, f"{row.rows:,} / {row.groups:,}", ha="center", va="center", fontsize=10)
    fig.tight_layout()
    fig.savefig(output / "figure_2_class_contributions.png", metadata={"Software": "Matplotlib"})
    plt.close(fig)


def render_template(text, values):
    missing = set(re.findall(r"\{\{([a-zA-Z0-9_]+)\}\}", text)) - set(values)
    require(not missing, f"Unresolved template fields: {sorted(missing)}")
    return re.sub(r"\{\{([a-zA-Z0-9_]+)\}\}", lambda m: str(values[m.group(1)]), text)


def inline(text):
    text = escape(text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<link href="\2" color="#176a8a">\1</link>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return re.sub(r"`([^`]+)`", r'<font name="Courier" size="8">\1</font>', text)


def render_pdf(markdown, output):
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("PaperBody", fontName="Times-Roman", fontSize=10.5, leading=13.3,
                              spaceAfter=7, alignment=TA_JUSTIFY))
    styles.add(ParagraphStyle("Caption", fontName="Times-Roman", fontSize=9, leading=11, spaceAfter=9))
    styles["Title"].fontName = "Times-Bold"
    styles["Title"].fontSize = 19
    styles["Title"].leading = 22
    styles["Heading2"].fontName = "Times-Bold"
    styles["Heading2"].fontSize = 12
    styles["Heading2"].spaceBefore = 8
    story = []
    for block in markdown.strip().split("\n\n"):
        if block == "<!-- pagebreak -->":
            story.append(PageBreak())
        elif block.startswith("# "):
            story.append(Paragraph(inline(block[2:]), styles["Title"]))
        elif block.startswith("## "):
            story.append(Paragraph(inline(block[3:]), styles["Heading2"]))
        elif block.startswith("!["):
            match = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", block)
            require(match is not None, "Invalid figure directive")
            picture = Image(str(output / match[2]))
            picture.drawHeight *= 166 * mm / picture.drawWidth
            picture.drawWidth = 166 * mm
            story.extend([picture, Spacer(1, 5)])
        elif block.startswith("|"):
            rows = [[Paragraph(inline(cell.strip()), styles["Caption"]) for cell in line.strip("|").split("|")]
                    for line in block.splitlines() if not re.match(r"^\|[-:| ]+\|$", line)]
            table = Table(rows, colWidths=[17*mm, 22*mm, 23*mm, 23*mm, 24*mm, 24*mm, 33*mm], repeatRows=1)
            table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf0f3")),
                ("LINEBELOW", (0, 0), (-1, 0), .5, colors.grey),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2)]))
            story.extend([table, Spacer(1, 8)])
        else:
            style = styles["Caption"] if block.startswith("Figure ") or block.startswith("[") else styles["PaperBody"]
            story.append(Paragraph(inline(" ".join(block.splitlines())), style))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawRightString(188*mm, 12*mm, str(document.page))
        canvas.restoreState()

    document = SimpleDocTemplate(str(output / "paper.pdf"), pagesize=(210*mm, 297*mm),
        leftMargin=22*mm, rightMargin=22*mm, topMargin=18*mm, bottomMargin=19*mm,
        title="Stable Aggregate Scores, Uneven Local Effects: A Fixed-Test TON_IoT Study",
        author="Samuele Marchitelli", invariant=1)
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    pages = len(PdfReader(output / "paper.pdf").pages)
    require(4 <= pages <= 6, f"Paper must be 4-6 pages, got {pages}")
    return pages


def build(output):
    output = output.resolve()
    require(not output.exists(), "Output already exists; use a new --output directory for a comparison build")
    require(output == PACKAGE / "results" or output.is_relative_to(ROOT / "build"),
            "Output must be the paper results directory or a fresh directory inside build/")
    historical = {"audit": snapshot(ROOT / "research/ton_iot_audit"), "overlap": snapshot(HISTORY)}
    inputs = [PILOT / "metrics.csv", PILOT / "per_class_metrics.csv", PILOT / "timings.csv",
              PILOT / "analysis/paired_comparisons.csv", ERRORS / "class_changes.csv",
              PILOT / "manifest.json", PILOT / "analysis/manifest.json", ERRORS / "manifest.json"]
    metrics, pairs, changes, timings = (pd.read_csv(inputs[i]) for i in (0, 3, 4, 2))
    require(git("merge-base", BASE_COMMIT, "HEAD") == BASE_COMMIT, "Branch must descend from approved main")
    require(not git("diff", BASE_COMMIT, "--", "research/ton_iot_audit", "research/ton_iot_overlap_impact"),
            "Approved research artifacts differ from the merged baseline")
    table = summary_table(metrics, changes)
    contrasts = contrast_data(pairs, metrics)
    contributions = contribution_data(changes, metrics)
    cost = cost_projection(timings)
    output.mkdir(parents=True)
    for name, frame in [("summary_table.csv", table), ("contrast_plot_data.csv", contrasts),
                        ("class_contribution_plot_data.csv", contributions), ("rf_cost_projection.csv", cost)]:
        write_csv(frame, output / name)
    make_figures(contrasts, contributions, output)
    shown = table[["model", "configuration", "macro_f1", "balanced_accuracy", "fpr", "fnr", "false_alarms"]].copy()
    for name in ("macro_f1", "balanced_accuracy", "fpr", "fnr"):
        shown[name] = shown[name].map(lambda value: f"{value:.4f}")
    shown["false_alarms"] = [f"{a} / {b}" for a, b in zip(table.false_alarms, table.missed_attacks)]
    shown.columns = ["Model", "Pool", "Macro-F1", "Bal. acc.", "FPR", "FNR", "FP / FN"]
    values = {"summary_table": markdown_table(shown), "new_fit_count": int(cost.proposed_new_fits.sum()),
              "rf_observed_seconds": f"{cost.observed_fit_total_seconds.sum():.2f}",
              "rf_projected_seconds": f"{cost.projected_fit_total_seconds.sum():.2f}",
              "rf_projected_minutes": f"{cost.projected_fit_total_seconds.sum()/60:.2f}",
              "rf_model_seconds": f"{cost.observed_model_fit_seconds.sum():.2f}",
              "new_seeds": ", ".join(map(str, NEW_SEEDS))}
    for short in ("LR", "RF"):
        for pool in ("A", "B"):
            row = select_one(table, model=short, configuration=pool)
            for name in ("macro_f1", "fpr", "fnr"):
                values[f"{short}_{pool}_{name}"] = f"{row[name]:.6f}"
            for name in ("false_alarms", "missed_attacks"):
                values[f"{short}_{pool}_{name}"] = int(row[name])
        for subgroup in SUBGROUPS:
            for contrast, suffix in (("B_minus_A", "BA"), ("B_minus_mean_C", "BC")):
                row = select_one(contrasts, model=short, subgroup=subgroup, contrast=contrast)
                values[f"{short}_{subgroup}_{suffix}"] = f"{row.estimate_pp:+.4f}"
                values[f"{short}_{subgroup}_{suffix}_ci"] = f"[{row.ci_low_pp:.4f}, {row.ci_high_pp:.4f}]"
    rare = contributions[contributions["class"].isin(["injection", "ddos", "mitm"])].B_minus_A_contribution_pp.sum()
    values["rare_contribution_pp"] = f"{rare:.4f}"
    values["rare_share_percent"] = f"{100*rare/contributions.B_minus_A_contribution_pp.sum():.2f}"
    for template, destination in [("paper.template.md", "paper.md"),
                                  ("robustness.template.md", "robustness_protocol.md")]:
        source = PACKAGE / template
        inputs.append(source)
        rendered = render_template(source.read_text(encoding="utf-8"), values)
        (output / destination).write_text(rendered, encoding="utf-8", newline="\n")
    pages = render_pdf((output / "paper.md").read_text(encoding="utf-8"), output)
    require(historical == {"audit": snapshot(ROOT / "research/ton_iot_audit"), "overlap": snapshot(HISTORY)},
            "Historical files changed during build")
    inputs.extend([Path(__file__), ROOT / "scripts/test_overlap_paper.py", ROOT / "scripts/verify_overlap_paper.py",
                   PACKAGE / "requirements.txt", PACKAGE / "literature_update.md",
                   HISTORY / "literature_matrix.md", HISTORY / "protocol.md"])
    write_json(output / "manifest.json", {
        "stage": "SPLIT-03 paper preparation from existing results", "training_executed": False,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(), "execution_commit": git("rev-parse", "HEAD"),
        "branch": git("branch", "--show-current"), "working_tree_status": git("status", "--short"),
        "approved_main_commit": BASE_COMMIT, "python": platform.python_version(),
        "dataset_identity_from_pilot": json.loads((PILOT / "manifest.json").read_text(encoding="utf-8"))["dataset"],
        "packages": {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "matplotlib", "reportlab", "pypdf")},
        "inputs_sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in inputs},
        "text_inputs_sha256_lf": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                  for p in inputs if p.suffix in (".py", ".md", ".txt")},
        "historical_files_sha256": historical,
        "historical_text_sha256_lf": {"audit": text_snapshot_lf(ROOT / "research/ton_iot_audit"),
                                       "overlap": text_snapshot_lf(HISTORY)},
        "historical_files_unchanged": True,
        "checks": {"summary_rows": len(table), "contrasts": len(contrasts), "class_rows": len(contributions),
                   "C_controls": 5, "pdf_pages": pages, "class_decomposition": "PASS", "paired_contrasts": "PASS"},
        "artifacts_sha256": snapshot(output)})
    print(f"PASS: {pages}-page paper, 14-row table, two figures; no training. Output: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PACKAGE / "results")
    args = parser.parse_args()
    try:
        build(args.output)
    except (ValueError, FileNotFoundError) as error:
        parser.exit(1, f"Paper build stopped: {error}\n")
