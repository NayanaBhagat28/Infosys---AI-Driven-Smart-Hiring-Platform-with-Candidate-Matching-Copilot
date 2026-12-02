# Milestone 2 - Matching and Skill-Gap Report

## How the hiring score works
This follows the formula in the Milestone 2 document. Each candidate gets a score from 0 to 100 for each job.

| Part | Weight | How it is measured |
|---|---|---|
| Skill score | 40% | Share of the job's skills the candidate has. Required skills count double and preferred skills count once. |
| Semantic score | 30% | Cosine similarity between the candidate text and the job text, times 100 |
| Experience score | 20% | 100 if the candidate has the years needed, otherwise years divided by years needed |
| Education score | 10% | 100 if the candidate meets the education needed (or has B.Tech, B.E, M.Tech, M.E, MCA or PhD when none is set), otherwise 50 |

`hiring score = skill x 0.40 + semantic x 0.30 + experience x 0.20 + education x 0.10`

The three worked examples in the document give the same numbers in this code: hiring score 86.4, skill score 75 and experience score 50.

The score also gives a hiring recommendation: 80 or more = Highly recommend, 65 to 79 = Recommend, 50 to 64 = Consider, below 50 = Not recommended. Candidates are ranked by this score.

## Semantic similarity
- With `sentence-transformers` installed, the job text and the candidate text are turned into embeddings with the model `all-MiniLM-L6-v2`, and their cosine similarity is used. The raw cosine value is used as it is, as in the document.
- Without it, the app uses scikit-learn TF-IDF cosine similarity. Nothing needs to be downloaded.
- Short names and spellings such as `ML` are also handled by the skill list aliases from Milestone 1.

## Skill-gap report
For every required and preferred skill the report shows a level: None, Basic, Intermediate or Advanced.
- None: the skill is not on the resume.
- Basic: the skill is listed.
- Intermediate: it also appears in a project or certification, or the candidate has 1 or more years of experience.
- Advanced: it appears in a project or certification and the candidate has 3 or more years of experience.

The levels are estimated from the resume. They are a rule of thumb, not a skills test. The report also lists missing skills, suggested courses and an estimated learning time (2 weeks per missing required skill and 1 week per missing preferred skill).

## Synthetic benchmark (generated, not human-labelled)
`python test_matching.py` builds 6 jobs and 60 candidates (10 per job role). It compares 120 candidate-job pairs: 60 where the candidate belongs to the job's role and 60 where they do not. A pair counts as a fit when the score is 60 or more.

| Run | Matching accuracy | Confusion matrix (TP / FP / TN / FN) | Skill-gap reports |
|---|---|---|---|
| TF-IDF engine | 100.0% | 60 / 0 / 60 / 0 | 120 of 120 |
| Stand-in embedding model (a simple word-count vector, used to test the embedding code path) | 94.2% | 60 / 7 / 53 / 0 | 120 of 120 |
| Real `all-MiniLM-L6-v2` model (run on the project owner's computer) | 91.7% (precision 85.7%, recall 100.0%) | 60 / 10 / 50 / 0 | 120 of 120 |

With the real model, all 60 same-role pairs were found (recall 100%), and 10 of the 60 different-role pairs also scored 60 or more (precision 85.7%). So the 91.7% comes from those 10 false fits. This is above the 85% target, but it was measured on generated data.

The fit label in this benchmark is `candidate["role"] == job["title"]`, not a human hiring decision. The benchmark is easy because same-role candidates are generated from the job's own skill pool. The 91.7% figure must not be presented as real-world hiring accuracy.

Targets from the milestone document: matching accuracy of at least 85%, and skill-gap analysis generated for all evaluated candidates.

## Human-labelled evaluation (pending)
A separate manual evaluation dataset now exists at `dataset/matching_eval/`.

- **Status: LABELLING PENDING.** No human fit / not-fit labels are stored yet (0 labelled, 30 pending, 30 required).
- It contains 14 candidate profiles, 7 jobs and 30 candidate-job pairs across data, software, DevOps, marketing and mechanical-design roles. The pairs cover direct domain overlap, adjacent roles, overlapping skills, missing required skills, experience gaps, education gaps, seniority mismatches and cross-domain cases.
- `labels.csv` is blank. A person must read each candidate and job and write `fit` or `not_fit`, with `label_source=human`, a labeler name and an ISO date. Future dates are rejected. Labels must not come from role equality, skill-overlap rules or the engine score. The `scenario_tags.json` coverage file is evaluator-only and must not be used while labelling.
- `python evaluate_matching.py` refuses to compute metrics while labels are pending. It exits with code 2, or 0 with `--allow-pending`.
- A valid evaluation requires at least **30** human-labelled pairs and **both** `fit` and `not_fit` classes. Until then the status is `incomplete_labels`, metrics are shown for the labelled subset only, the 85% target is **not enforced**, and the command exits with code 3 (or 0 with `--allow-incomplete`).
- Warnings are separate from failures. The evaluator warns when fewer than 30 labels exist, when a class is missing, and when the minority class is below 20% of labelled pairs. Only a complete evaluation below 85% is reported as an evaluation failure (exit code 1).
- Once a valid evaluation exists, the evaluator reports accuracy, precision, recall, F1, specificity, the confusion matrix, the engine/model and the threshold. F1 is computed from counts as `2TP / (2TP + FP + FN)`, so it is `0` when `TP=0` and `FP+FN>0`.
- The matching engine and scoring formula are unchanged. The evaluator only calls the existing `score_candidate`.
- A small manually labelled set measures agreement with its labelers. It does not provide statistical confidence or prove general real-world hiring accuracy. `label_source=human` is self-declared and cannot independently verify reviewer identity.

## Limits (say this clearly in the viva)
- The synthetic test data is generated, and its fit label means "same role". That is easy for the engine, because it works from skills. Real hiring decisions are less clear.
- The human-labelled dataset is still pending. Until at least 30 pairs are labelled with both classes, there is no human-reviewed accuracy figure and the 85% target is not enforced.
- With the real model, unrelated texts can still get a semantic score of 20 to 30. Check this with real resumes and adjust the recommendation levels if needed.
- Fill all 30 rows in `dataset/matching_eval/labels.csv` with honest `fit` / `not_fit` decisions (both classes required), then run `python evaluate_matching.py`. More than 30 pairs can be added later.
- Skills not in the 579-skill list are not matched by name.
- The skill-gap report is calculated when it is opened. It is not saved in a database table.
- No large language model is used yet.
