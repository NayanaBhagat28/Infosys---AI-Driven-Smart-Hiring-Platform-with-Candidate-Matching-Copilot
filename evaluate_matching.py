"""Run the human-labelled candidate-job matching evaluation.

This command never creates labels. If the manual dataset has no human labels,
it prints a pending report instead of inventing an accuracy figure.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from matching.evaluation import (
    DEFAULT_DATASET_DIR,
    DEFAULT_THRESHOLD,
    EvaluationError,
    evaluate_dataset,
    format_text_report,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate matching against human labels.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_DIR,
        help="Folder containing candidates.json, jobs.json, pairs.json and labels.csv.",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=DEFAULT_THRESHOLD,
        help="Score at or above this value is predicted as fit.",
    )
    parser.add_argument("--output", type=Path, help="Optional path for a JSON report.")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full JSON report instead of the text summary.",
    )
    parser.add_argument(
        "--allow-pending",
        action="store_true",
        help="Exit 0 when no human labels exist.",
    )
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help="Exit 0 when fewer than 30 labels or a missing class makes the evaluation incomplete.",
    )
    args = parser.parse_args(argv)

    try:
        report = evaluate_dataset(args.dataset, args.threshold)
    except EvaluationError as exc:
        print("Evaluation error: " + str(exc), file=sys.stderr)
        return 1

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_text_report(report))

    if report["status"] == "pending_labels":
        if args.allow_pending:
            return 0
        print(
            "No human labels are available. Fill dataset/matching_eval/labels.csv "
            "or pass --allow-pending.",
            file=sys.stderr,
        )
        return 2

    if report["status"] == "incomplete_labels":
        if args.allow_incomplete:
            return 0
        print(
            "Evaluation is INCOMPLETE: at least %d labelled pairs and both fit/not_fit "
            "classes are required. The 85%% target was not enforced. "
            "Pass --allow-incomplete to exit 0."
            % report["required_labelled_pairs"],
            file=sys.stderr,
        )
        return 3

    if not report["threshold_enforced"]:
        print(
            "Evaluation requirements are not met; the 85% target was not enforced.",
            file=sys.stderr,
        )
        return 3

    if report["evaluation_failure"]:
        print(
            "FAIL: accuracy is below the %.0f%% target."
            % (report["min_accuracy"] * 100),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
