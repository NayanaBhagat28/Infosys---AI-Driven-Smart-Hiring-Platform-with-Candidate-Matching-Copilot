"""Human-labelled evaluation helpers for candidate-job matching.

This module does not change the production matcher. It loads a manually
labelled dataset, calls the existing ``score_candidate`` function, and reports
classification metrics. It never creates labels and rejects labels that are not
marked as human.
"""
from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

from matching.embeddings import MODEL_NAME, engine_name
from matching.scoring import score_candidate

DEFAULT_DATASET_DIR = Path(__file__).resolve().parent.parent / "dataset" / "matching_eval"
DEFAULT_THRESHOLD = 60
MIN_ACCURACY = 0.85
MIN_LABELLED_PAIRS = 30
MIN_CLASS_SHARE = 0.20
REQUIRED_CLASSES = ("fit", "not_fit")
ALLOWED_LABELS = {"fit": True, "not_fit": False}
REQUIRED_LABEL_SOURCE = "human"
DISCLAIMER = (
    "This report measures agreement with the supplied human labels. "
    "It does not provide statistical confidence or prove general real-world "
    "hiring accuracy. label_source=human is self-declared and cannot "
    "independently verify reviewer identity."
)


class EvaluationError(ValueError):
    """Raised when the evaluation dataset is missing, invalid or unlabelled."""


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise EvaluationError("Missing dataset file: " + str(path))
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise EvaluationError("Invalid JSON in " + str(path) + ": " + str(exc)) from exc
    if not isinstance(data, dict):
        raise EvaluationError(str(path) + " must contain a JSON object")
    return data


def _index_records(records: Any, key: str, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(records, list) or not records:
        raise EvaluationError("Dataset must contain a non-empty list of " + label + " records")
    index: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise EvaluationError("Every " + label + " record must be a JSON object")
        value = record.get(key)
        if not isinstance(value, str) or not value.strip():
            raise EvaluationError("Every " + label + " record needs a non-empty " + key)
        if value in index:
            raise EvaluationError("Duplicate " + key + ": " + value)
        index[value] = record
    return index


def _require_text(record: dict[str, Any], field: str, label: str) -> None:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise EvaluationError(label + " " + str(record.get(label.lower() + "_id", "?")) + " needs a non-empty " + field)


def _require_text_list(record: dict[str, Any], field: str, label: str, allow_empty: bool = False) -> None:
    value = record.get(field)
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise EvaluationError(label + " " + str(record.get(label.lower() + "_id", "?")) + " has an invalid " + field + " list")
    if not allow_empty and not value:
        raise EvaluationError(label + " " + str(record.get(label.lower() + "_id", "?")) + " needs at least one " + field)


def _validate_candidate(candidate: dict[str, Any]) -> None:
    for field in ("candidate_id", "name", "headline", "skills", "education", "experience", "projects"):
        if field not in candidate:
            raise EvaluationError("Candidate " + candidate.get("candidate_id", "?") + " is missing " + field)
    _require_text(candidate, "name", "Candidate")
    _require_text(candidate, "headline", "Candidate")
    _require_text(candidate, "experience", "Candidate")
    _require_text_list(candidate, "skills", "Candidate")
    _require_text_list(candidate, "education", "Candidate")
    _require_text_list(candidate, "projects", "Candidate")


def _validate_job(job: dict[str, Any]) -> None:
    for field in ("job_id", "title", "description", "required_skills", "preferred_skills", "experience_years", "education"):
        if field not in job:
            raise EvaluationError("Job " + job.get("job_id", "?") + " is missing " + field)
    _require_text(job, "title", "Job")
    _require_text(job, "description", "Job")
    _require_text_list(job, "required_skills", "Job")
    _require_text_list(job, "preferred_skills", "Job", allow_empty=True)
    if not isinstance(job["experience_years"], int) or job["experience_years"] < 0:
        raise EvaluationError("Job " + job["job_id"] + " experience_years must be a non-negative integer")
    if not isinstance(job["education"], str):
        raise EvaluationError("Job " + job["job_id"] + " education must be a string")


def _normalise_label(value: str) -> str:
    return value.strip().lower().replace(" ", "_").replace("-", "_")


def _load_labels(path: Path, pair_ids: set[str]) -> dict[str, dict[str, Any]]:
    labels: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return labels

    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"pair_id", "label", "label_source", "labeler", "labelled_at", "notes"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise EvaluationError("labels.csv is missing columns: " + ", ".join(sorted(missing)))

        for line_number, row in enumerate(reader, start=2):
            pair_id = (row.get("pair_id") or "").strip()
            if not pair_id:
                continue
            if pair_id not in pair_ids:
                raise EvaluationError("labels.csv line " + str(line_number) + " references unknown pair " + pair_id)
            if pair_id in labels:
                raise EvaluationError("Duplicate label row for " + pair_id)

            raw_label = _normalise_label(row.get("label") or "")
            notes = (row.get("notes") or "").strip()
            if not raw_label:
                labels[pair_id] = {
                    "label": None,
                    "label_source": "",
                    "labeler": "",
                    "labelled_at": "",
                    "notes": notes,
                }
                continue

            if raw_label not in ALLOWED_LABELS:
                raise EvaluationError(
                    "Invalid label for " + pair_id + ": " + raw_label + " (use fit or not_fit)"
                )

            source = (row.get("label_source") or "").strip().lower()
            if source != REQUIRED_LABEL_SOURCE:
                raise EvaluationError(
                    "Label for " + pair_id + " must have label_source=human; synthetic or engine-derived labels are not allowed"
                )

            labeler = (row.get("labeler") or "").strip()
            labelled_at = (row.get("labelled_at") or "").strip()
            if not labeler:
                raise EvaluationError("Label for " + pair_id + " is missing labeler")
            if not labelled_at:
                raise EvaluationError("Label for " + pair_id + " is missing labelled_at")
            try:
                labelled_date = date.fromisoformat(labelled_at)
            except ValueError as exc:
                raise EvaluationError(
                    "Label for " + pair_id + " has an invalid labelled_at date: " + labelled_at
                ) from exc
            if labelled_date > date.today():
                raise EvaluationError(
                    "Label for " + pair_id + " has a future labelled_at date: " + labelled_at
                )

            labels[pair_id] = {
                "label": raw_label,
                "label_source": source,
                "labeler": labeler,
                "labelled_at": labelled_at,
                "notes": notes,
            }

    return labels


def _load_scenario_tags(path: Path, pair_ids: set[str]) -> dict[str, list[str]]:
    """Load evaluator-only scenario tags. They are never part of the label view."""
    if not path.exists():
        return {}
    doc = _load_json(path)
    raw_tags = doc.get("pairs")
    if not isinstance(raw_tags, dict):
        raise EvaluationError("scenario_tags.json must contain a pairs object")
    tags: dict[str, list[str]] = {}
    for pair_id, values in raw_tags.items():
        if pair_id not in pair_ids:
            raise EvaluationError("scenario_tags.json references unknown pair " + pair_id)
        if not isinstance(values, list) or not all(isinstance(value, str) and value.strip() for value in values):
            raise EvaluationError("scenario_tags.json has invalid tags for " + pair_id)
        tags[pair_id] = list(values)
    return tags


def load_dataset(dataset_dir: Path | str = DEFAULT_DATASET_DIR) -> dict[str, Any]:
    """Load and validate the manual evaluation dataset."""
    dataset_dir = Path(dataset_dir)
    candidates_doc = _load_json(dataset_dir / "candidates.json")
    jobs_doc = _load_json(dataset_dir / "jobs.json")
    pairs_doc = _load_json(dataset_dir / "pairs.json")

    candidates = _index_records(candidates_doc.get("candidates"), "candidate_id", "candidate")
    jobs = _index_records(jobs_doc.get("jobs"), "job_id", "job")
    for candidate in candidates.values():
        _validate_candidate(candidate)
    for job in jobs.values():
        _validate_job(job)

    raw_pairs = pairs_doc.get("pairs")
    if not isinstance(raw_pairs, list) or not raw_pairs:
        raise EvaluationError("pairs.json must contain a non-empty list of pairs")

    pairs: list[dict[str, Any]] = []
    seen_pair_ids: set[str] = set()
    for raw_pair in raw_pairs:
        if not isinstance(raw_pair, dict):
            raise EvaluationError("Every pair must be a JSON object")
        pair_id = raw_pair.get("pair_id")
        candidate_id = raw_pair.get("candidate_id")
        job_id = raw_pair.get("job_id")
        if not isinstance(pair_id, str) or not pair_id:
            raise EvaluationError("Every pair needs a non-empty pair_id")
        if pair_id in seen_pair_ids:
            raise EvaluationError("Duplicate pair_id: " + pair_id)
        if candidate_id not in candidates:
            raise EvaluationError("Pair " + pair_id + " references unknown candidate " + str(candidate_id))
        if job_id not in jobs:
            raise EvaluationError("Pair " + pair_id + " references unknown job " + str(job_id))
        seen_pair_ids.add(pair_id)
        pairs.append(
            {
                "pair_id": pair_id,
                "candidate_id": candidate_id,
                "job_id": job_id,
            }
        )

    scenario_tags = _load_scenario_tags(dataset_dir / "scenario_tags.json", seen_pair_ids)
    for pair in pairs:
        pair["scenario_tags"] = scenario_tags.get(pair["pair_id"], [])

    labels = _load_labels(dataset_dir / "labels.csv", seen_pair_ids)
    return {
        "dataset_dir": dataset_dir,
        "dataset_version": pairs_doc.get("dataset_version"),
        "candidates": candidates,
        "jobs": jobs,
        "pairs": pairs,
        "scenario_tags": scenario_tags,
        "labels": labels,
    }


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _rounded(value: float | None) -> float | None:
    return round(value, 4) if value is not None else None


def compute_metrics(tp: int, fp: int, tn: int, fn: int) -> dict[str, Any]:
    """Return classification metrics for a binary confusion matrix."""
    total = tp + fp + tn + fn
    accuracy = _ratio(tp + tn, total)
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    specificity = _ratio(tn, tn + fp)
    f1_denominator = 2 * tp + fp + fn
    f1 = _ratio(2 * tp, f1_denominator)
    return {
        "accuracy": _rounded(accuracy),
        "precision": _rounded(precision),
        "recall": _rounded(recall),
        "f1": _rounded(f1),
        "specificity": _rounded(specificity),
        "confusion_matrix": {
            "true_positive": tp,
            "false_positive": fp,
            "true_negative": tn,
            "false_negative": fn,
        },
        "total": total,
    }


def evaluate_dataset(
    dataset_dir: Path | str = DEFAULT_DATASET_DIR,
    threshold: int = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """Evaluate the existing matcher against human labels.

    Metrics are computed from labelled pairs only. The 85% target is enforced
    only when at least ``MIN_LABELLED_PAIRS`` pairs are labelled and both
    ``fit`` and ``not_fit`` are present.
    """
    data = load_dataset(dataset_dir)
    labels = data["labels"]
    labelled_pairs = [
        pair for pair in data["pairs"] if labels.get(pair["pair_id"], {}).get("label") is not None
    ]
    pending_pairs = [
        pair for pair in data["pairs"] if labels.get(pair["pair_id"], {}).get("label") is None
    ]
    label_sources = sorted(
        {
            row["label_source"]
            for row in labels.values()
            if row.get("label") is not None and row.get("label_source")
        }
    )

    labelled_count = len(labelled_pairs)
    fit_count = sum(
        1
        for pair in labelled_pairs
        if labels[pair["pair_id"]]["label"] == "fit"
    )
    not_fit_count = labelled_count - fit_count
    class_counts = {"fit": fit_count, "not_fit": not_fit_count}
    missing_classes = [name for name in REQUIRED_CLASSES if class_counts[name] == 0]
    minority_count = min(fit_count, not_fit_count)
    class_share = (minority_count / labelled_count) if labelled_count else None
    has_minimum = labelled_count >= MIN_LABELLED_PAIRS
    has_both_classes = fit_count > 0 and not_fit_count > 0

    if labelled_count == 0:
        status = "pending_labels"
    elif has_minimum and has_both_classes:
        status = "evaluated"
    else:
        status = "incomplete_labels"
    threshold_enforced = status == "evaluated"

    warnings: list[str] = []
    if labelled_count == 0:
        warnings.append("No human labels are available. Metrics were not computed.")
    elif labelled_count < MIN_LABELLED_PAIRS:
        warnings.append(
            "Only %d of %d required human-labelled pairs are available; "
            "the evaluation is incomplete and the 85%% target is not enforced."
            % (labelled_count, MIN_LABELLED_PAIRS)
        )
    if labelled_count and missing_classes:
        warnings.append(
            "Both fit and not_fit classes are required; missing: "
            + ", ".join(missing_classes)
            + "."
        )
    if (
        labelled_count
        and fit_count
        and not_fit_count
        and class_share is not None
        and class_share < MIN_CLASS_SHARE
    ):
        warnings.append(
            "Class imbalance: the minority class is %.1f%% of labelled pairs "
            "(below %.0f%%). Metrics may be unstable."
            % (class_share * 100, MIN_CLASS_SHARE * 100)
        )

    engine = engine_name()
    active_model = MODEL_NAME if engine.startswith("sentence-transformers") else "scikit-learn TF-IDF"
    report: dict[str, Any] = {
        "status": status,
        "dataset": str(Path(dataset_dir).resolve()),
        "dataset_version": data.get("dataset_version"),
        "engine": engine,
        "model": active_model,
        "configured_model": MODEL_NAME,
        "threshold": threshold,
        "total_pairs": len(data["pairs"]),
        "labelled_pairs": labelled_count,
        "pending_pairs": len(pending_pairs),
        "required_labelled_pairs": MIN_LABELLED_PAIRS,
        "label_counts": {"fit": fit_count, "not_fit": not_fit_count},
        "minority_class_share": _rounded(class_share),
        "minimum_class_share": MIN_CLASS_SHARE,
        "missing_classes": missing_classes,
        "label_sources": label_sources,
        "labels_are_human": all(source == REQUIRED_LABEL_SOURCE for source in label_sources)
        if label_sources
        else None,
        "threshold_enforced": threshold_enforced,
        "meets_min_accuracy": None,
        "evaluation_failure": False,
        "min_accuracy": MIN_ACCURACY,
        "warnings": warnings,
        "disclaimer": DISCLAIMER,
        "label_provenance_note": (
            "label_source=human is self-declared and cannot independently "
            "verify reviewer identity."
        ),
    }

    if status == "pending_labels":
        report["message"] = "No human labels found. Metrics were not computed."
        return report

    tp = fp = tn = fn = 0
    rows: list[dict[str, Any]] = []
    for pair in data["pairs"]:
        label_row = labels.get(pair["pair_id"], {})
        if label_row.get("label") is None:
            continue

        candidate = data["candidates"][pair["candidate_id"]]
        job = data["jobs"][pair["job_id"]]
        result = score_candidate(candidate, job)
        actual_fit = label_row["label"] == "fit"
        predicted_fit = result["score"] >= threshold

        if actual_fit and predicted_fit:
            tp += 1
        elif actual_fit and not predicted_fit:
            fn += 1
        elif not actual_fit and predicted_fit:
            fp += 1
        else:
            tn += 1

        rows.append(
            {
                "pair_id": pair["pair_id"],
                "candidate_id": pair["candidate_id"],
                "candidate": candidate["name"],
                "job_id": pair["job_id"],
                "job": job["title"],
                "scenario_tags": pair.get("scenario_tags", []),
                "label": label_row["label"],
                "label_source": label_row["label_source"],
                "labeler": label_row["labeler"],
                "labelled_at": label_row["labelled_at"],
                "predicted": "fit" if predicted_fit else "not_fit",
                "score": result["score"],
                "hiring_score": result["hiring_score"],
                "skill_score": result["skill_score"],
                "semantic_score": result["semantic_score"],
                "experience_score": result["experience_score"],
                "education_score": result["education_score"],
                "correct": actual_fit == predicted_fit,
            }
        )

    metrics = compute_metrics(tp, fp, tn, fn)
    report["metrics"] = metrics
    report["confusion_matrix"] = metrics["confusion_matrix"]
    report["pairs"] = rows
    total = tp + fp + tn + fn
    if threshold_enforced and total:
        report["meets_min_accuracy"] = (tp + tn) / total >= MIN_ACCURACY
        report["evaluation_failure"] = not report["meets_min_accuracy"]
        report["message"] = "Evaluation requirements met; metrics use human labels only."
    else:
        report["message"] = (
            "Evaluation is incomplete. Metrics are shown for labelled pairs only; "
            "the 85% target is not enforced."
        )
    return report


def _percent(value: float | None) -> str:
    return "n/a" if value is None else format(value * 100, ".1f") + "%"


def format_text_report(report: dict[str, Any]) -> str:
    """Render the evaluation report as readable text."""
    lines = [
        "HUMAN-LABELLED MATCHING EVALUATION",
        "  dataset: " + str(report["dataset"]),
        "  dataset version: " + str(report["dataset_version"]),
        "  engine: " + str(report["engine"]),
        "  model: " + str(report["model"]),
        "  threshold: " + str(report["threshold"]),
        "  pairs: %d total, %d labelled, %d pending (minimum labelled: %d)"
        % (
            report["total_pairs"],
            report["labelled_pairs"],
            report["pending_pairs"],
            report["required_labelled_pairs"],
        ),
        "  label counts: fit=%d, not_fit=%d"
        % (report["label_counts"]["fit"], report["label_counts"]["not_fit"]),
    ]

    if report["label_sources"]:
        lines.append("  label sources: " + ", ".join(report["label_sources"]))
    else:
        lines.append("  label sources: none")

    if report["status"] == "pending_labels":
        lines.extend(
            [
                "  status: PENDING - no human labels found",
                "  metrics: not computed (human labels are required)",
                "  threshold: not enforced",
            ]
        )
    elif report["status"] == "incomplete_labels":
        metrics = report["metrics"]
        confusion = report["confusion_matrix"]
        lines.extend(
            [
                "  status: INCOMPLETE - minimum valid labelled set not met",
                "  metrics (labelled subset only; not a valid evaluation):",
                "    accuracy: " + _percent(metrics["accuracy"]),
                "    precision: " + _percent(metrics["precision"]),
                "    recall: " + _percent(metrics["recall"]),
                "    f1: " + _percent(metrics["f1"]),
                "    specificity: " + _percent(metrics["specificity"]),
                "    confusion matrix:",
                "      TP=%d  FP=%d"
                % (confusion["true_positive"], confusion["false_positive"]),
                "      FN=%d  TN=%d"
                % (confusion["false_negative"], confusion["true_negative"]),
                "  threshold: not enforced",
            ]
        )
    else:
        metrics = report["metrics"]
        confusion = report["confusion_matrix"]
        lines.extend(
            [
                "  status: EVALUATED",
                "  metrics:",
                "    accuracy: " + _percent(metrics["accuracy"]),
                "    precision: " + _percent(metrics["precision"]),
                "    recall: " + _percent(metrics["recall"]),
                "    f1: " + _percent(metrics["f1"]),
                "    specificity: " + _percent(metrics["specificity"]),
                "    confusion matrix:",
                "      TP=%d  FP=%d"
                % (confusion["true_positive"], confusion["false_positive"]),
                "      FN=%d  TN=%d"
                % (confusion["false_negative"], confusion["true_negative"]),
                "  threshold: enforced",
                "  meets >=%.0f%% target: %s"
                % (
                    report["min_accuracy"] * 100,
                    "YES" if report["meets_min_accuracy"] else "NO",
                ),
            ]
        )

    if report["minority_class_share"] is not None:
        lines.append(
            "  minority class share: " + _percent(report["minority_class_share"])
        )
    if report["warnings"]:
        lines.append("  warnings:")
        lines.extend("    - " + warning for warning in report["warnings"])
    if report["evaluation_failure"]:
        lines.append("  evaluation failure: accuracy is below the 85% target.")
    lines.append("  note: " + report["disclaimer"])
    return "\n".join(lines)
