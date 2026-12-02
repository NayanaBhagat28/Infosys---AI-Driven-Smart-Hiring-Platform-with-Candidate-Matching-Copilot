"""Numerical tests for the existing candidate-job scoring engine.

These tests assert the current behaviour of ``matching.scoring``,
``matching.matcher`` and ``matching.evaluate``. They do not modify production
code.

Some tests intentionally document known limitations of the current engine:

- skill aliases are not resolved inside ``skill_score``;
- surrounding whitespace is not stripped;
- duplicate required skills are double-counted;
- a job with no required/preferred skills gives a zero skill score;
- the integer ``score`` uses Python's banker's rounding at recommendation
  boundaries;
- ``matcher.rank_candidates`` sorts by the integer score, while
  ``evaluate.rank_candidates`` sorts by the two-decimal hiring score, so
  near-ties can produce different orders.

Those tests should be updated only when the corresponding production behaviour
is deliberately changed.
"""
from __future__ import annotations

import unittest
from unittest import mock

import matching.evaluate as evaluate
import matching.matcher as matcher
from matching.scoring import (
    education_score,
    experience_score,
    hiring_score,
    score_candidate,
    skill_score,
)


def _candidate(**overrides):
    candidate = {
        "candidate_id": 1,
        "name": "Test Candidate",
        "skills": ["Python", "SQL"],
        "education": ["B.Sc"],
        "experience": "2 years",
        "projects": ["Built a small API"],
        "certifications": ["AWS"],
    }
    candidate.update(overrides)
    return candidate


def _job(**overrides):
    job = {
        "title": "Test Engineer",
        "description": "Build and test a small Python service.",
        "required_skills": ["Python", "Java"],
        "preferred_skills": ["SQL"],
        "education": "Bachelor",
        "experience_years": 4,
    }
    job.update(overrides)
    return job


def _ranking_candidate(candidate_id, name):
    return {
        "candidate_id": candidate_id,
        "name": name,
        "skills": [],
        "education": [],
        "experience": "0 years",
        "projects": [],
        "certifications": [],
    }


def _ranking_job():
    return {
        "title": "Ranking Job",
        "required_skills": [],
        "preferred_skills": [],
        "education": "",
        "experience_years": 0,
    }


def _matcher_result(score):
    # matcher.rank_candidates sorts on result["score"], which score_candidate
    # has already rounded to an integer.
    return {"score": round(score)}


def _evaluate_result(score):
    return {
        "hiring_score": score,
        "semantic_score": 0.0,
        "skill_score": 0.0,
    }


class SkillScoreTests(unittest.TestCase):
    def test_required_skills_receive_double_weight(self):
        # One of two required skills: 2 matched points out of 4 total points.
        self.assertEqual(skill_score(["Python"], ["Python", "Java"], []), 50.0)

    def test_preferred_skills_receive_single_weight(self):
        # One of two preferred skills: 1 matched point out of 2 total points.
        self.assertEqual(skill_score(["SQL"], [], ["SQL", "Java"]), 50.0)

    def test_required_and_preferred_weights_are_combined(self):
        # One required match (2 points) plus one preferred match (1 point)
        # out of 2*2 + 1 = 5 points.
        self.assertEqual(
            skill_score(["Python", "SQL"], ["Python", "Java"], ["SQL"]),
            60.0,
        )

    def test_matching_is_case_insensitive(self):
        self.assertEqual(skill_score(["PYTHON"], ["python"], []), 100.0)
        self.assertEqual(skill_score(["python"], ["PYTHON"], []), 100.0)

    def test_whitespace_is_not_stripped_current_behaviour(self):
        # Known limitation: the current implementation compares lowercased
        # strings without trimming whitespace.
        self.assertEqual(skill_score([" Python "], ["Python"], []), 0.0)
        self.assertEqual(skill_score(["Python"], [" Python "], []), 0.0)

    def test_duplicate_required_skills_are_double_counted_current_behaviour(self):
        # Known limitation: duplicate required entries inflate the total and
        # can give one real skill a full score.
        self.assertEqual(
            skill_score(["Python"], ["Python", "Python"], []),
            100.0,
        )

    def test_duplicate_candidate_skills_do_not_double_count(self):
        # Candidate skills are converted to a set, so duplicates there do not
        # increase the score.
        self.assertEqual(
            skill_score(["Python", "Python"], ["Python"], []),
            100.0,
        )

    def test_empty_skill_lists_return_zero(self):
        self.assertEqual(skill_score([], [], []), 0)
        self.assertEqual(skill_score([], ["Python"], []), 0.0)
        self.assertEqual(skill_score(["Python"], [], []), 0.0)

    def test_preferred_only_job_can_score_full_marks(self):
        self.assertEqual(skill_score(["SQL"], [], ["SQL"]), 100.0)

    def test_aliases_are_not_resolved_current_behaviour(self):
        # Known limitation: canonicalisation happens in the parsers, not in
        # skill_score. A manually entered alias therefore does not match the
        # canonical candidate skill.
        self.assertEqual(skill_score(["Machine Learning"], ["ML"], []), 0.0)
        self.assertEqual(skill_score(["PostgreSQL"], ["Postgres"], []), 0.0)
        self.assertEqual(skill_score(["JavaScript"], ["JS"], []), 0.0)


class ExperienceScoreTests(unittest.TestCase):
    def test_zero_experience(self):
        self.assertEqual(experience_score(0, 4), 0.0)

    def test_partial_experience(self):
        self.assertEqual(experience_score(2, 4), 50.0)

    def test_exact_experience(self):
        self.assertEqual(experience_score(4, 4), 100)

    def test_over_qualified_candidate_is_capped_at_100(self):
        self.assertEqual(experience_score(6, 4), 100)

    def test_zero_required_experience_is_full_marks(self):
        self.assertEqual(experience_score(0, 0), 100)
        self.assertEqual(experience_score(2, 0), 100)

    def test_fractional_years(self):
        self.assertEqual(experience_score(1.5, 3), 50.0)
        self.assertEqual(experience_score(0.5, 1), 50.0)


class EducationScoreTests(unittest.TestCase):
    def test_diploma_does_not_meet_bachelor_requirement(self):
        self.assertEqual(education_score(["Diploma"], "Bachelor"), 50)

    def test_bachelor_meets_bachelor_requirement(self):
        self.assertEqual(education_score(["Bachelor"], "Bachelor"), 100)

    def test_master_exceeds_bachelor_requirement(self):
        self.assertEqual(education_score(["Master"], "Bachelor"), 100)

    def test_phd_exceeds_master_requirement(self):
        self.assertEqual(education_score(["PhD"], "Master"), 100)

    def test_bachelor_does_not_meet_master_requirement(self):
        self.assertEqual(education_score(["Bachelor"], "Master"), 50)

    def test_missing_education_against_required_degree(self):
        # Known policy: a candidate with no education still receives 50, not 0.
        self.assertEqual(education_score([], "Bachelor"), 50)

    def test_missing_education_without_required_degree(self):
        self.assertEqual(education_score([], ""), 50)

    def test_bsc_versus_btech_without_required_degree(self):
        # Known policy: B.Tech is in PREFERRED_DEGREES, B.Sc is not, so they
        # differ when the job specifies no required education.
        self.assertEqual(education_score(["B.Sc"], ""), 50)
        self.assertEqual(education_score(["B.Tech"], ""), 100)

    def test_phd_without_required_degree(self):
        self.assertEqual(education_score(["PhD"], ""), 100)


class HiringScoreTests(unittest.TestCase):
    def test_exact_40_30_20_10_arithmetic(self):
        self.assertEqual(hiring_score(60, 80, 50, 100), 68.0)

    def test_individual_weights(self):
        self.assertEqual(hiring_score(100, 0, 0, 0), 40.0)
        self.assertEqual(hiring_score(0, 100, 0, 0), 30.0)
        self.assertEqual(hiring_score(0, 0, 100, 0), 20.0)
        self.assertEqual(hiring_score(0, 0, 0, 100), 10.0)

    def test_all_zero(self):
        self.assertEqual(hiring_score(0, 0, 0, 0), 0)

    def test_all_hundred(self):
        self.assertEqual(hiring_score(100, 100, 100, 100), 100)

    def test_rounds_to_two_decimal_places(self):
        self.assertEqual(hiring_score(33.33, 66.67, 50, 100), 53.33)

    def test_rounds_small_values_down_to_zero(self):
        self.assertEqual(hiring_score(0.01, 0, 0, 0), 0.0)

    def test_rounds_small_values_up_to_one_hundredth(self):
        self.assertAlmostEqual(hiring_score(0.02, 0, 0, 0), 0.01, places=2)

    def test_rounds_near_integer_result(self):
        self.assertEqual(hiring_score(79.99, 100, 100, 100), 92.0)


class ScoreCandidateTests(unittest.TestCase):
    def test_exact_components_final_score_and_recommendation(self):
        with mock.patch("matching.scoring.text_similarity", return_value=0.80):
            result = score_candidate(_candidate(), _job())

        self.assertEqual(result["skill_score"], 60.0)
        self.assertEqual(result["semantic_score"], 80.0)
        self.assertEqual(result["semantic"], 80)
        self.assertEqual(result["experience_score"], 50.0)
        self.assertEqual(result["education_score"], 100)
        self.assertEqual(result["hiring_score"], 68.0)
        self.assertEqual(result["score"], 68)
        self.assertEqual(result["recommendation"], "Recommend")

        self.assertEqual(result["matched_required"], ["Python"])
        self.assertEqual(result["missing_required"], ["Java"])
        self.assertEqual(result["matched_preferred"], ["SQL"])
        self.assertEqual(result["missing_preferred"], [])
        self.assertEqual(result["years"], 2)
        self.assertFalse(result["experience_ok"])
        self.assertTrue(result["education_ok"])

    def test_perfect_candidate(self):
        candidate = _candidate(
            skills=["Python"],
            education=["PhD"],
            experience="5 years",
        )
        job = _job(
            required_skills=["Python"],
            preferred_skills=[],
            education="Bachelor",
            experience_years=3,
        )
        with mock.patch("matching.scoring.text_similarity", return_value=1.0):
            result = score_candidate(candidate, job)

        self.assertEqual(result["skill_score"], 100.0)
        self.assertEqual(result["semantic_score"], 100.0)
        self.assertEqual(result["experience_score"], 100.0)
        self.assertEqual(result["education_score"], 100)
        self.assertEqual(result["hiring_score"], 100.0)
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["recommendation"], "Highly recommend")

    def test_rounding_boundary_can_promote_recommendation_current_behaviour(self):
        # Known boundary defect: hiring_score is 79.5, but Python's round()
        # gives 80, so the recommendation becomes "Highly recommend".
        candidate = _candidate(
            skills=["A", "B", "C"],
            education=["B.Sc"],
            experience="2 years",
        )
        job = _job(
            required_skills=["A", "B", "C", "D"],
            preferred_skills=[],
            education="Bachelor",
            experience_years=4,
        )
        with mock.patch("matching.scoring.text_similarity", return_value=0.98333):
            result = score_candidate(candidate, job)

        self.assertEqual(result["skill_score"], 75.0)
        self.assertEqual(result["semantic_score"], 98.33)
        self.assertEqual(result["experience_score"], 50.0)
        self.assertEqual(result["education_score"], 100)
        self.assertEqual(result["hiring_score"], 79.5)
        self.assertEqual(result["score"], 80)
        self.assertEqual(result["recommendation"], "Highly recommend")

    def test_empty_skill_requirement_penalises_final_score_current_behaviour(self):
        # Known limitation: when a job has no required or preferred skills,
        # skill_score returns 0 instead of neutral/full marks.
        candidate = _candidate(
            skills=[],
            education=["PhD"],
            experience="5 years",
        )
        job = _job(
            required_skills=[],
            preferred_skills=[],
            education="Bachelor",
            experience_years=0,
        )
        with mock.patch("matching.scoring.text_similarity", return_value=1.0):
            result = score_candidate(candidate, job)

        self.assertEqual(result["skill_score"], 0)
        self.assertEqual(result["hiring_score"], 60.0)
        self.assertEqual(result["score"], 60)
        self.assertEqual(result["recommendation"], "Consider")

    def test_missing_candidate_skills_raises_key_error_current_behaviour(self):
        candidate = _candidate()
        del candidate["skills"]
        with self.assertRaises(KeyError):
            score_candidate(candidate, _job())

    def test_none_candidate_skills_raises_type_error_current_behaviour(self):
        with self.assertRaises(TypeError):
            score_candidate(_candidate(skills=None), _job())

    def test_missing_job_required_skills_raises_key_error_current_behaviour(self):
        job = _job()
        del job["required_skills"]
        with self.assertRaises(KeyError):
            score_candidate(_candidate(), job)

    def test_string_experience_years_raises_type_error_current_behaviour(self):
        job = _job(experience_years="4")
        with mock.patch("matching.scoring.text_similarity", return_value=0.5):
            with self.assertRaises(TypeError):
                score_candidate(_candidate(), job)


class MatcherRankingTests(unittest.TestCase):
    def _candidates(self):
        return [
            _ranking_candidate(1, "A"),
            _ranking_candidate(2, "B"),
            _ranking_candidate(3, "C"),
        ]

    def _order(self, candidates, scores):
        def fake_score(candidate, job):
            return _matcher_result(scores[candidate["candidate_id"]])

        with mock.patch("matching.matcher.score_candidate", side_effect=fake_score):
            ranked = matcher.rank_candidates(candidates, _ranking_job())
        return [item["candidate"]["candidate_id"] for item in ranked]

    def test_normal_ordering(self):
        self.assertEqual(
            self._order(self._candidates(), {1: 90.0, 2: 70.0, 3: 50.0}),
            [1, 2, 3],
        )

    def test_near_tie_depends_on_input_order_current_behaviour(self):
        # The matcher sorts by the integer score. 70.10 and 70.40 both round
        # to 70, so their relative order is the input order.
        self.assertEqual(
            self._order(self._candidates(), {1: 70.10, 2: 70.40, 3: 70.60}),
            [3, 1, 2],
        )
        reversed_candidates = list(reversed(self._candidates()))
        self.assertEqual(
            self._order(reversed_candidates, {1: 70.10, 2: 70.40, 3: 70.60}),
            [3, 2, 1],
        )

    def test_exact_tie_preserves_input_order(self):
        candidates = [
            _ranking_candidate(2, "B"),
            _ranking_candidate(1, "A"),
            _ranking_candidate(3, "C"),
        ]
        self.assertEqual(
            self._order(candidates, {1: 70.0, 2: 70.0, 3: 70.0}),
            [2, 1, 3],
        )


class EvaluateRankingTests(unittest.TestCase):
    def _candidates(self):
        return [
            _ranking_candidate(1, "A"),
            _ranking_candidate(2, "B"),
            _ranking_candidate(3, "C"),
        ]

    def _order(self, candidates, scores):
        def fake_score(candidate, job):
            return _evaluate_result(scores[candidate["candidate_id"]])

        with mock.patch("matching.evaluate.score_candidate", side_effect=fake_score):
            ranked = evaluate.rank_candidates(candidates, _ranking_job())
        return [item["candidate"] for item in ranked]

    def test_normal_ordering(self):
        self.assertEqual(
            self._order(self._candidates(), {1: 90.0, 2: 70.0, 3: 50.0}),
            ["A", "B", "C"],
        )

    def test_near_tie_uses_two_decimal_score(self):
        # Unlike the matcher, this helper sorts by the two-decimal hiring
        # score, so the near-tie is resolved by the actual score values.
        self.assertEqual(
            self._order(self._candidates(), {1: 70.10, 2: 70.40, 3: 70.60}),
            ["C", "B", "A"],
        )
        reversed_candidates = list(reversed(self._candidates()))
        self.assertEqual(
            self._order(reversed_candidates, {1: 70.10, 2: 70.40, 3: 70.60}),
            ["C", "B", "A"],
        )

    def test_exact_tie_preserves_input_order(self):
        candidates = [
            _ranking_candidate(2, "B"),
            _ranking_candidate(1, "A"),
            _ranking_candidate(3, "C"),
        ]
        self.assertEqual(
            self._order(candidates, {1: 70.0, 2: 70.0, 3: 70.0}),
            ["B", "A", "C"],
        )


class RankingDifferenceTests(unittest.TestCase):
    def test_matcher_and_evaluate_disagree_on_near_tie_current_behaviour(self):
        # Known inconsistency: the same controlled scores produce different
        # orders because the two ranking functions use different sort keys.
        candidates = [
            _ranking_candidate(1, "A"),
            _ranking_candidate(2, "B"),
            _ranking_candidate(3, "C"),
        ]
        scores = {1: 70.10, 2: 70.40, 3: 70.60}

        def matcher_score(candidate, job):
            return _matcher_result(scores[candidate["candidate_id"]])

        def evaluate_score(candidate, job):
            return _evaluate_result(scores[candidate["candidate_id"]])

        with mock.patch("matching.matcher.score_candidate", side_effect=matcher_score):
            matcher_order = [
                item["candidate"]["candidate_id"]
                for item in matcher.rank_candidates(candidates, _ranking_job())
            ]
        with mock.patch("matching.evaluate.score_candidate", side_effect=evaluate_score):
            evaluate_order = [
                item["candidate"]
                for item in evaluate.rank_candidates(candidates, _ranking_job())
            ]

        self.assertEqual(matcher_order, [3, 1, 2])
        self.assertEqual(evaluate_order, ["C", "B", "A"])
        self.assertNotEqual(matcher_order, evaluate_order)


if __name__ == "__main__":
    unittest.main()
