"""Tests for the human-labelled matching evaluation tooling.

These tests use temporary dataset copies and a deterministic stand-in for the
production scorer. They do not load an embedding model and they do not touch
the real dataset in ``dataset/matching_eval``.
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import evaluate_matching
from matching.evaluation import (
    MIN_LABELLED_PAIRS,
    EvaluationError,
    compute_metrics,
    evaluate_dataset,
    load_dataset,
)

TODAY = date.today()
JOB = {
    "job_id": "job-001",
    "title": "Test Engineer",
    "description": "Build and test a small Python service.",
    "required_skills": ["Python"],
    "preferred_skills": ["SQL"],
    "experience_years": 2,
    "education": "Bachelor",
}


def _candidate(index: int, predicted_fit: bool) -> dict:
    return {
        "candidate_id": "cand-%03d" % index,
        "name": "Candidate %d" % index,
        "headline": "Test candidate headline",
        "skills": ["Python"],
        "education": ["B.Sc Computer Science"],
        "experience": "2 years",
        "projects": ["Built a small Python service."],
        "_predicted_fit": predicted_fit,
    }


def _fake_score(candidate: dict, job: dict) -> dict:
    score = 100 if candidate.get("_predicted_fit") else 0
    return {
        "score": score,
        "hiring_score": score,
        "skill_score": score,
        "semantic_score": score,
        "experience_score": score,
        "education_score": score,
    }


@contextlib.contextmanager
def _patched_scorer():
    with mock.patch("matching.evaluation.score_candidate", side_effect=_fake_score), mock.patch(
        "matching.evaluation.engine_name", return_value="test-engine"
    ):
        yield


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _make_dataset(directory: Path, predicted: list[bool]) -> None:
    """Create a valid 30-pair-style dataset with blank labels."""
    candidates = [_candidate(index, predicted[index]) for index in range(len(predicted))]
    pairs = [
        {
            "pair_id": "pair-%03d" % index,
            "candidate_id": candidate["candidate_id"],
            "job_id": JOB["job_id"],
        }
        for index, candidate in enumerate(candidates)
    ]
    _write_json(directory / "candidates.json", {"schema_version": 1, "candidates": candidates})
    _write_json(directory / "jobs.json", {"schema_version": 1, "jobs": [JOB]})
    _write_json(
        directory / "pairs.json",
        {
            "schema_version": 1,
            "dataset_version": "test",
            "label_status": "pending",
            "pairs": pairs,
        },
    )
    _write_labels(directory, [])


def _write_labels(directory: Path, specs: list[dict]) -> None:
    columns = ["pair_id", "label", "label_source", "labeler", "labelled_at", "notes"]
    with (directory / "labels.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for spec in specs:
            writer.writerow(
                {
                    "pair_id": spec["pair_id"],
                    "label": spec.get("label", ""),
                    "label_source": spec.get("label_source", "human"),
                    "labeler": spec.get("labeler", "Tester"),
                    "labelled_at": spec.get("labelled_at", TODAY.isoformat()),
                    "notes": spec.get("notes", "test label"),
                }
            )


def _label_specs(labels: list[str], **overrides) -> list[dict]:
    specs = []
    for index, label in enumerate(labels):
        if not label:
            continue
        spec = {
            "pair_id": "pair-%03d" % index,
            "label": label,
            "label_source": "human",
            "labeler": "Tester",
            "labelled_at": TODAY.isoformat(),
            "notes": "test label",
        }
        spec.update(overrides)
        specs.append(spec)
    return specs


def _predictions(labels: list[str], correct: int) -> list[bool]:
    """Return predictions with exactly ``correct`` matches against ``labels``."""
    predicted = [label == "fit" for label in labels]
    remaining = len(labels) - correct
    index = 0
    while remaining > 0:
        if index >= len(predicted):
            raise ValueError("cannot make more predictions incorrect")
        predicted[index] = not predicted[index]
        remaining -= 1
        index += 1
    return predicted


class F1Tests(unittest.TestCase):
    def test_f1_normal_case(self) -> None:
        metrics = compute_metrics(tp=8, fp=2, tn=5, fn=2)
        self.assertAlmostEqual(metrics["f1"], 16 / 20)
        self.assertAlmostEqual(metrics["precision"], 0.8)
        self.assertAlmostEqual(metrics["recall"], 0.8)

    def test_f1_is_zero_when_tp_is_zero_and_fp_positive(self) -> None:
        metrics = compute_metrics(tp=0, fp=5, tn=10, fn=0)
        self.assertEqual(metrics["f1"], 0.0)

    def test_f1_is_zero_when_tp_is_zero_and_fn_positive(self) -> None:
        metrics = compute_metrics(tp=0, fp=0, tn=10, fn=5)
        self.assertEqual(metrics["f1"], 0.0)

    def test_f1_is_zero_when_tp_is_zero_and_both_errors_exist(self) -> None:
        metrics = compute_metrics(tp=0, fp=5, tn=10, fn=5)
        self.assertEqual(metrics["f1"], 0.0)

    def test_f1_is_one_for_perfect_predictions(self) -> None:
        metrics = compute_metrics(tp=5, fp=0, tn=5, fn=0)
        self.assertEqual(metrics["f1"], 1.0)

    def test_f1_is_none_for_empty_matrix(self) -> None:
        metrics = compute_metrics(tp=0, fp=0, tn=0, fn=0)
        self.assertIsNone(metrics["f1"])


class LabelCountAndGatingTests(unittest.TestCase):
    def _run(self, labels: list[str], predicted: list[bool], **overrides):
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            _make_dataset(directory, predicted)
            _write_labels(directory, _label_specs(labels, **overrides))
            with _patched_scorer():
                return evaluate_dataset(directory)

    def test_zero_labels_is_pending_and_does_not_compute_metrics(self) -> None:
        report = self._run([""] * 30, [True] * 30)
        self.assertEqual(report["status"], "pending_labels")
        self.assertEqual(report["labelled_pairs"], 0)
        self.assertEqual(report["pending_pairs"], 30)
        self.assertEqual(report["required_labelled_pairs"], MIN_LABELLED_PAIRS)
        self.assertFalse(report["threshold_enforced"])
        self.assertIsNone(report["meets_min_accuracy"])
        self.assertFalse(report["evaluation_failure"])
        self.assertNotIn("metrics", report)
        self.assertTrue(report["warnings"])

    def test_one_label_is_incomplete(self) -> None:
        labels = ["fit"] + [""] * 29
        report = self._run(labels, [True] * 30)
        self.assertEqual(report["status"], "incomplete_labels")
        self.assertEqual(report["labelled_pairs"], 1)
        self.assertEqual(report["pending_pairs"], 29)
        self.assertFalse(report["threshold_enforced"])
        self.assertIsNone(report["meets_min_accuracy"])
        self.assertTrue(any("1 of 30" in warning for warning in report["warnings"]))

    def test_twenty_nine_labels_is_incomplete_even_with_both_classes(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 14 + [""]
        report = self._run(labels, [True] * 30)
        self.assertEqual(report["status"], "incomplete_labels")
        self.assertEqual(report["labelled_pairs"], 29)
        self.assertFalse(report["threshold_enforced"])
        self.assertIsNone(report["meets_min_accuracy"])
        self.assertTrue(any("29 of 30" in warning for warning in report["warnings"]))

    def test_thirty_balanced_labels_are_evaluated_and_pass(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        predicted = _predictions(labels, correct=26)
        report = self._run(labels, predicted)
        self.assertEqual(report["status"], "evaluated")
        self.assertEqual(report["labelled_pairs"], 30)
        self.assertTrue(report["threshold_enforced"])
        self.assertTrue(report["meets_min_accuracy"])
        self.assertFalse(report["evaluation_failure"])
        self.assertEqual(report["label_counts"], {"fit": 15, "not_fit": 15})

    def test_thirty_balanced_labels_below_target_fail(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        predicted = _predictions(labels, correct=25)
        report = self._run(labels, predicted)
        self.assertEqual(report["status"], "evaluated")
        self.assertTrue(report["threshold_enforced"])
        self.assertFalse(report["meets_min_accuracy"])
        self.assertTrue(report["evaluation_failure"])
        self.assertAlmostEqual(report["metrics"]["accuracy"], 25 / 30, places=4)

    def test_incomplete_set_never_enforces_threshold_even_if_accuracy_is_low(self) -> None:
        labels = ["fit"] * 5 + ["not_fit"] * 5
        predicted = _predictions(labels, correct=0)
        report = self._run(labels, predicted)
        self.assertEqual(report["status"], "incomplete_labels")
        self.assertFalse(report["threshold_enforced"])
        self.assertIsNone(report["meets_min_accuracy"])
        self.assertFalse(report["evaluation_failure"])
        self.assertEqual(report["metrics"]["accuracy"], 0.0)

    def test_missing_class_is_incomplete(self) -> None:
        labels = ["fit"] * 30
        report = self._run(labels, [True] * 30)
        self.assertEqual(report["status"], "incomplete_labels")
        self.assertEqual(report["missing_classes"], ["not_fit"])
        self.assertFalse(report["threshold_enforced"])
        self.assertTrue(any("not_fit" in warning for warning in report["warnings"]))

    def test_imbalanced_but_complete_set_warns_and_is_evaluated(self) -> None:
        labels = ["fit"] * 28 + ["not_fit"] * 2
        predicted = _predictions(labels, correct=30)
        report = self._run(labels, predicted)
        self.assertEqual(report["status"], "evaluated")
        self.assertTrue(report["threshold_enforced"])
        self.assertAlmostEqual(report["minority_class_share"], 2 / 30, places=4)
        self.assertTrue(any("Class imbalance" in warning for warning in report["warnings"]))

    def test_balanced_set_has_no_class_imbalance_warning(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        predicted = _predictions(labels, correct=30)
        report = self._run(labels, predicted)
        self.assertEqual(report["status"], "evaluated")
        self.assertFalse(any("Class imbalance" in warning for warning in report["warnings"]))

    def test_synthetic_labels_are_rejected(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        with self.assertRaises(EvaluationError) as caught:
            self._run(labels, [True] * 30, label_source="synthetic")
        self.assertIn("label_source=human", str(caught.exception))

    def test_invalid_date_is_rejected(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        with self.assertRaises(EvaluationError) as caught:
            self._run(labels, [True] * 30, labelled_at="2026-13-40")
        self.assertIn("invalid labelled_at", str(caught.exception))

    def test_future_date_is_rejected(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        future = (TODAY + timedelta(days=1)).isoformat()
        with self.assertRaises(EvaluationError) as caught:
            self._run(labels, [True] * 30, labelled_at=future)
        self.assertIn("future labelled_at", str(caught.exception))

    def test_today_is_accepted(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        report = self._run(labels, [True] * 30, labelled_at=TODAY.isoformat())
        self.assertEqual(report["status"], "evaluated")


class DatasetValidationTests(unittest.TestCase):
    def _valid_dataset(self, directory: Path) -> None:
        _make_dataset(directory, [True] * 30)

    def test_missing_candidate_projects_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            self._valid_dataset(directory)
            document = json.loads((directory / "candidates.json").read_text(encoding="utf-8"))
            del document["candidates"][0]["projects"]
            _write_json(directory / "candidates.json", document)
            with self.assertRaises(EvaluationError) as caught:
                load_dataset(directory)
            self.assertIn("projects", str(caught.exception))

    def test_missing_candidate_headline_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            self._valid_dataset(directory)
            document = json.loads((directory / "candidates.json").read_text(encoding="utf-8"))
            del document["candidates"][0]["headline"]
            _write_json(directory / "candidates.json", document)
            with self.assertRaises(EvaluationError) as caught:
                load_dataset(directory)
            self.assertIn("headline", str(caught.exception))

    def test_missing_job_description_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            self._valid_dataset(directory)
            document = json.loads((directory / "jobs.json").read_text(encoding="utf-8"))
            del document["jobs"][0]["description"]
            _write_json(directory / "jobs.json", document)
            with self.assertRaises(EvaluationError) as caught:
                load_dataset(directory)
            self.assertIn("description", str(caught.exception))

    def test_missing_required_skills_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            self._valid_dataset(directory)
            document = json.loads((directory / "jobs.json").read_text(encoding="utf-8"))
            document["jobs"][0]["required_skills"] = []
            _write_json(directory / "jobs.json", document)
            with self.assertRaises(EvaluationError) as caught:
                load_dataset(directory)
            self.assertIn("required_skills", str(caught.exception))

    def test_scenario_tags_are_loaded_from_a_separate_file(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            self._valid_dataset(directory)
            _write_json(directory / "scenario_tags.json", {"pairs": {"pair-000": ["direct_overlap"]}})
            data = load_dataset(directory)
            self.assertEqual(data["scenario_tags"]["pair-000"], ["direct_overlap"])
            self.assertEqual(data["pairs"][0]["scenario_tags"], ["direct_overlap"])
            raw_pairs = json.loads((directory / "pairs.json").read_text(encoding="utf-8"))
            self.assertNotIn("scenario_tags", raw_pairs["pairs"][0])

    def test_scenario_tags_for_unknown_pair_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            self._valid_dataset(directory)
            _write_json(directory / "scenario_tags.json", {"pairs": {"pair-999": ["unknown"]}})
            with self.assertRaises(EvaluationError):
                load_dataset(directory)


class CommandLineExitCodeTests(unittest.TestCase):
    def _run_cli(self, labels: list[str], predicted: list[bool], extra: list[str] | None = None) -> int:
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            _make_dataset(directory, predicted)
            _write_labels(directory, _label_specs(labels))
            argv = ["--dataset", str(directory), "--json"] + (extra or [])
            stdout = io.StringIO()
            stderr = io.StringIO()
            with _patched_scorer(), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                return evaluate_matching.main(argv)

    def test_pending_exits_2(self) -> None:
        self.assertEqual(self._run_cli([""] * 30, [True] * 30), 2)

    def test_pending_with_allow_pending_exits_0(self) -> None:
        self.assertEqual(self._run_cli([""] * 30, [True] * 30, ["--allow-pending"]), 0)

    def test_incomplete_exits_3(self) -> None:
        labels = ["fit"] * 5 + ["not_fit"] * 5
        self.assertEqual(self._run_cli(labels, [True] * 30), 3)

    def test_incomplete_with_allow_incomplete_exits_0(self) -> None:
        labels = ["fit"] * 5 + ["not_fit"] * 5
        self.assertEqual(self._run_cli(labels, [True] * 30, ["--allow-incomplete"]), 0)

    def test_valid_pass_exits_0(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        predicted = _predictions(labels, correct=30)
        self.assertEqual(self._run_cli(labels, predicted), 0)

    def test_valid_failure_exits_1(self) -> None:
        labels = ["fit"] * 15 + ["not_fit"] * 15
        predicted = _predictions(labels, correct=25)
        self.assertEqual(self._run_cli(labels, predicted), 1)


if __name__ == "__main__":
    unittest.main()
