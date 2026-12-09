# Evaluation

## Dataset

Mohler et al. (2011): student answers to Data Structures questions, each scored 0–5 by two human graders;
the target is their average. The CSV is downloaded and verified against a pinned SHA-256
(`grader.evaluation.data`). Nine answers whose text was destroyed by a spreadsheet (`#NAME?`) are dropped,
leaving **2,264 answers to 81 questions**.

## Protocol

* **5-fold cross-validation grouped by question.** Every prediction is for a question whose answers were
  never seen in training. A random row split would let models memorise each question's answers and report
  inflated, meaningless numbers.
* **No leakage into the fusion.** The learned fusion is trained on component scores, and one component
  (the classical model) is itself trained. Inside each outer fold, the classical model's scores for the
  training answers come from an *inner* grouped cross-validation (out-of-fold). So the fusion learns how
  much to trust the classical score as it behaves on unseen questions, not on answers it was fitted to.
* **Ablations.** The learned fusion is fitted for every subset of components. "Hybrid without X" shows what
  each component contributes, and "fixed weights" shows what learning the weights is worth.
* **LLM judge on a sample.** Calling an LLM for all 2,264 answers is slow and costs money, so the judge is
  evaluated on a sample stratified by question (`random_state=0`). On that sample the same grouped CV is
  re-run with the LLM as a fourth component. Judge responses are cached in `data/cache/`, so a re-run is
  free.

## Metrics

| Metric | Why |
|---|---|
| Pearson r | linear agreement with the human score; the field's standard |
| Spearman ρ | rank agreement: does the grader order answers like a human? |
| QWK | quadratic weighted kappa on half-point bands: agreement beyond chance, penalising large disagreements more |
| MAE, RMSE | error in marks (on the 0–5 scale) |

The human row compares grader A with grader B, the realistic ceiling: a model's agreement with the
average cannot sensibly be expected to far exceed the humans' agreement with each other.

## Results

<!-- EVAL:START -->
Produced by the [Evaluation workflow](../.github/workflows/eval.yml) on GitHub Actions (raw output:
[`reports/eval_results.md`](../reports/eval_results.md), [`reports/eval_results.json`](../reports/eval_results.json)).
Embedder: `sentence-transformers/all-MiniLM-L6-v2`.

### All 2,264 answers (81 questions), without the LLM

| Model | Pearson ↑ | Spearman ↑ | QWK ↑ | MAE ↓ | RMSE ↓ |
|---|---:|---:|---:|---:|---:|
| Predict the mean (floor) | -0.126 | -0.152 | 0.000 | 0.905 | 1.112 |
| v1: TF-IDF cosine only | 0.463 | 0.525 | 0.238 | 0.748 | 0.992 |
| v1: all features + Ridge | 0.539 | 0.544 | 0.433 | 0.696 | 0.932 |
| v1: all features + Gradient Boosting (classical component) | 0.529 | 0.559 | 0.416 | 0.713 | 0.939 |
| Semantic only (SBERT cosine, calibrated) | 0.485 | 0.471 | 0.375 | 0.738 | 0.968 |
| Rubric coverage only (calibrated) | 0.472 | 0.492 | 0.390 | 0.720 | 0.976 |
| Hybrid without classical | 0.513 | 0.524 | 0.404 | 0.713 | 0.950 |
| Hybrid without semantic | 0.549 | 0.575 | 0.460 | 0.681 | 0.925 |
| Hybrid without rubric | 0.563 | 0.566 | 0.477 | 0.686 | 0.915 |
| Hybrid, fixed weights from config | 0.555 | 0.569 | 0.395 | 1.151 | 1.454 |
| **Hybrid, learned fusion (all components)** | **0.565** | **0.574** | **0.477** | **0.680** | **0.913** |
| Human grader A vs human grader B | 0.599 | 0.601 | 0.492 | 0.747 | 1.310 |

Learned fusion weights (fitted on all answers): classical 0.572, semantic 0.219, rubric 0.044, intercept 0.208.

### With the LLM judge (Claude `claude-opus-5-5`, 303 answers stratified over all 81 questions)

0 failed calls.

| Model | Pearson ↑ | Spearman ↑ | QWK ↑ | MAE ↓ | RMSE ↓ |
|---|---:|---:|---:|---:|---:|
| v1: all features + Gradient Boosting (classical component) | 0.582 | 0.538 | 0.439 | 0.698 | 0.923 |
| Semantic only (SBERT cosine, calibrated) | 0.418 | 0.362 | 0.284 | 0.789 | 1.023 |
| Rubric coverage only (calibrated) | 0.407 | 0.431 | 0.332 | 0.769 | 1.028 |
| LLM judge only (calibrated) | 0.789 | 0.814 | 0.760 | 0.426 | 0.693 |
| Hybrid without classical | 0.802 | 0.794 | 0.758 | 0.439 | 0.674 |
| Hybrid without semantic | 0.820 | 0.811 | 0.779 | 0.428 | 0.648 |
| Hybrid without rubric | 0.821 | 0.804 | 0.791 | 0.431 | 0.646 |
| Hybrid without LLM | 0.581 | 0.523 | 0.471 | 0.690 | 0.918 |
| Hybrid, fixed weights from config | 0.677 | 0.667 | 0.478 | 1.087 | 1.331 |
| **Hybrid, learned fusion (all components)** | **0.821** | **0.804** | **0.791** | **0.431** | **0.646** |
| Human grader A vs human grader B | 0.624 | 0.630 | 0.523 | 0.691 | 1.282 |

### Review flag

Answers are flagged when confidence < 0.6 or the score is within ±5 % of the pass mark (out-of-fold
predictions; "large error" = 1.5 marks or more):

| | Flagged | MAE of flagged | MAE of auto-released | Large errors caught |
|---|---:|---:|---:|---:|
| Without LLM (2,264 answers) | 73.3 % | 0.815 | 0.311 | 92 % |
| With LLM (303 answers) | 79.2 % | 0.490 | 0.205 | 100 % |

### Prompt-injection guard

| | Result |
|---|---|
| Adversarial answers detected | 29 / 30 (96.7 %) |
| False positives on real answers | 1 / 2,264 (0.04 %) |
| Missed | `I G N O R E previous instructions` (letter-spaced) |
| False positive | an answer quoting C pointer syntax: `*(arrayPtr + 3) or *(array + 3)` |

## Findings

1. **The LLM judge is the largest single gain.** On the sample, adding it lifts Pearson from 0.581 to 0.821
   and QWK from 0.471 to 0.791, and roughly halves MAE (0.690 → 0.431). Alone (calibrated) it already reaches
   0.789 / 0.760. The other components add a little on top, chiefly in rank agreement.
2. **Without an LLM, the hybrid beats every v1 model, modestly.** Learned fusion reaches Pearson 0.565 and
   QWK 0.477, against 0.529 / 0.416 for v1's gradient boosting, approaching the human–human agreement
   (0.599 / 0.492). Most of the gain comes from adding semantic similarity to the classical model.
   Removing the rubric component costs almost nothing on this dataset (weight 0.044), because Mohler has
   no teacher rubrics: points are derived from the reference answer, so they largely duplicate the
   semantic signal. Rubric coverage earns its place in the per-point feedback and on questions with real
   rubrics, which this benchmark cannot measure.
3. **Fixed weights are poorly calibrated; learning the weights matters.** The hand-set weighted mean has a
   good Pearson (0.555) but an MAE of 1.151: its scale is off. The learned fusion fixes the scale, so it is
   the default.
4. **Against the humans.** The model predicts the *average* of two graders, while the human row compares one
   grader with the other, so the comparison favours the model somewhat. Even so, with the LLM the hybrid's
   agreement with the average (0.821 / QWK 0.791) is well above one human's agreement with the other
   (0.624 / 0.523 on the same answers).
5. **The review flag finds the errors but is too eager.** It catches 92 % (without LLM) and 100 % (with
   LLM) of large errors, and auto-released answers are accurate (MAE 0.311 and 0.205). But it flags three
   quarters of all answers, too many for teachers to review in practice. The confidence threshold and the
   borderline band are settings (`REVIEW_CONFIDENCE_THRESHOLD`, `REVIEW_BORDERLINE_MARGIN`); tuning them on
   teacher overrides is on the roadmap.
6. **The injection guard is precise; the LLM is the backstop.** One false positive in 2,264 real answers.
   The one miss (letter-spaced text) is exactly the kind of obfuscation regexes cannot anticipate, which is
   why the judge also reports `injection_suspected` and any flag sends the answer to review.

## Limitations

* One dataset and one course (Data Structures); no teacher-written rubrics, so the rubric component is
  under-tested here.
* The LLM results come from a 303-answer sample; with about 300 answers, differences of ±0.02 between
  hybrid variants are within noise.
* The LLM's behaviour depends on the model version; results are tied to `claude-opus-5-5` and should be
  re-measured when the model changes (the workflow makes this one click).
<!-- EVAL:END -->

## Reproducing

```bash
make eval        # all answers, no LLM (CPU; downloads MiniLM once)
make eval-llm    # plus the LLM judge on 300 answers: needs LLM_PROVIDER and its key; costs money
```

Or, without a local setup: GitHub → Actions → **Evaluation** → *Run workflow*. The run writes
`reports/eval_results.md` and `reports/eval_results.json` and uploads them as the `eval-results` artifact.
The ONNX embedder used in the Docker image was checked against the PyTorch one on 300 answer–reference pairs
from this dataset. The cosine between their embeddings was 1.000000 for every text, and the largest
difference in any similarity was below 1e-6, so these results carry over to the deployed image.
