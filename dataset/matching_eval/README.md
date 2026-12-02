# Human-labelled matching evaluation

## Status: LABELLING PENDING

No human fit / not-fit labels have been supplied for this dataset yet.

The candidate and job profiles are fictional but realistic. They were written to
exercise the situations the Milestone 2 evaluation needs to cover:

- direct domain overlap;
- adjacent roles with overlapping skills;
- missing required skills;
- experience gaps and over-qualification;
- education gaps;
- cross-domain pairs.

The files do **not** contain expected answers. `labels.csv` is intentionally
blank. No label in this folder was produced from a role name, a skill-overlap
rule, or the matching engine's score.

## Files

| File | Purpose |
|---|---|
| `candidates.json` | Candidate profiles used by the evaluation pairs. |
| `jobs.json` | Job descriptions used by the evaluation pairs. |
| `pairs.json` | Candidate-job pairs to be judged by a human. |
| `labels.csv` | Human-label template. One row per pair. |
| `scenario_tags.json` | **Evaluator-only** scenario coverage. Do not open this while labelling. |

The human labelling view is `candidates.json`, `jobs.json`, `pairs.json` and
`labels.csv`. `pairs.json` deliberately does not contain scenario tags.

## Labelling rubric

Use the same standard for every pair. A **fit** means the candidate has a
reasonable alignment with the job requirements. It does **not** mean a
guaranteed hire, a guaranteed interview, or a formal shortlist decision.

### Required skills

- Judge whether the candidate demonstrates enough of the job's core required
  skills, using the skills list, headline, projects and certifications.
- Missing one required skill can still be a fit when the candidate has strong,
  relevant adjacent evidence and the rest of the profile is strong.
- Missing several core required skills is normally a `not_fit`, unless the
  projects or experience clearly demonstrate equivalent capability.
- Do not mechanically count skills. Read the evidence.

### Preferred skills

- Preferred skills strengthen a fit but are not required.
- Missing preferred skills alone should not turn an otherwise suitable
  candidate into `not_fit`.

### Experience

- Compare the candidate's experience with the job's required years.
- A candidate near the requirement with relevant work is normally a fit.
- A candidate far below the requirement is normally a `not_fit` unless the
  projects or other evidence clearly compensate.
- A candidate who is much more senior than the role requires still needs a
  judgement call. Do not reject automatically for being overqualified.

### Education

- A candidate who meets the required degree level is normally a fit on this
  dimension.
- A candidate below the required degree level can still be a fit if their
  experience and projects provide strong equivalent evidence.
- Do not treat the degree alone as the whole decision.

### Overall

- Weigh skills, experience, education and evidence together.
- Write a short reason in `notes` for every label. This makes disagreements
  easier to review.
- If you are genuinely unsure, do not guess. Leave the label blank and note the
  ambiguity.

## How to label

For each row in `labels.csv`:

1. Read the referenced candidate in `candidates.json` and job in `jobs.json`.
2. Apply the rubric above.
3. Write one of these values in the `label` column:
   - `fit` — reasonable alignment with the job requirements;
   - `not_fit` — not a reasonable alignment.
4. Set `label_source` to `human`.
5. Fill in `labeler` (your name or initials) and `labelled_at` (ISO date,
   for example `2026-11-29`). Future dates are rejected.
6. Add a short reason in `notes`.

Do **not**:

- copy labels from `test_matching.py`;
- label by checking whether the candidate's role equals the job title;
- label by running `score_candidate` and using its score;
- use `scenario_tags.json` while labelling;
- mark a synthetic or engine-derived label as `human`.

`label_source=human` is **self-declared**. It records what the labeler entered;
it cannot independently prove the reviewer's identity or that a human actually
made the judgement.

## Minimum valid evaluation

The evaluator will report **INCOMPLETE** until all of these are true:

- at least **30** valid human-labelled pairs;
- at least one `fit` label;
- at least one `not_fit` label.

Pending labels are excluded from all metrics. Until the minimum is met, the
evaluator still shows metrics for the labelled subset, but it labels them as
incomplete and does **not** enforce the 85% target.

Warnings are reported separately from failures:

- fewer than 30 valid labels → small-sample warning;
- a missing class → missing-class warning;
- minority class below 20% of labelled pairs → class-imbalance warning;
- accuracy below 85% only after a valid evaluation → evaluation failure.

The evaluator does not calculate confidence intervals and does not claim
general real-world hiring accuracy.

## Run the evaluation

```bash
python evaluate_matching.py
```

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Valid evaluation and accuracy is at least 85% |
| `1` | Valid evaluation and accuracy is below 85%, or the dataset is invalid |
| `2` | No human labels yet |
| `3` | Labels exist but the evaluation is incomplete |

To run a pending or incomplete check without a non-zero exit code:

```bash
python evaluate_matching.py --allow-pending
python evaluate_matching.py --allow-incomplete
```

Once the minimum is met, the evaluator prints accuracy, precision, recall, F1,
specificity, the confusion matrix, the engine/model, the threshold, and whether
the 85% target is met.

## Important limits

- A small manually labelled set is **not** proof of general real-world hiring
  accuracy. It measures agreement with the people who labelled these pairs.
- The profiles are fictional. They are realistic enough to exercise the engine,
  but they are not real applicants or real hiring decisions.
- Human hiring judgement is subjective. This dataset has no inter-rater
  reliability study and no confidence intervals.
- The matching engine and scoring formula are unchanged. This folder only adds
  an evaluation dataset and a separate evaluation path.

## Relationship to the existing benchmark

`test_matching.py` remains the existing **synthetic** benchmark. Its labels mean
"candidate role equals job title", not "a human would hire this person". Its
results are reported separately and must not be presented as human-reviewed
accuracy.
