## Main results (all answers)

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
| **Hybrid, learned fusion (all components)** | 0.565 | 0.574 | 0.477 | 0.680 | 0.913 |
| Human grader A vs human grader B | 0.599 | 0.601 | 0.492 | 0.747 | 1.310 |

## With the LLM judge (claude-opus-5-5, stratified sample of 303 answers)

| Model | Pearson ↑ | Spearman ↑ | QWK ↑ | MAE ↓ | RMSE ↓ |
|---|---:|---:|---:|---:|---:|
| v1: all features + Gradient Boosting (classical component) | 0.582 | 0.538 | 0.439 | 0.698 | 0.923 |
| Semantic only (SBERT cosine, calibrated) | 0.418 | 0.362 | 0.284 | 0.789 | 1.023 |
| Rubric coverage only (calibrated) | 0.407 | 0.431 | 0.332 | 0.769 | 1.028 |
| LLM judge only (calibrated) | 0.789 | 0.814 | 0.760 | 0.426 | 0.693 |
| Hybrid without classical | 0.802 | 0.794 | 0.758 | 0.439 | 0.674 |
| Hybrid without semantic | 0.820 | 0.811 | 0.779 | 0.428 | 0.648 |
| Hybrid without rubric | 0.821 | 0.804 | 0.791 | 0.431 | 0.646 |
| Hybrid without llm | 0.581 | 0.523 | 0.471 | 0.690 | 0.918 |
| Hybrid, fixed weights from config | 0.677 | 0.667 | 0.478 | 1.087 | 1.331 |
| **Hybrid, learned fusion (all components)** | 0.821 | 0.804 | 0.791 | 0.431 | 0.646 |
| Human grader A vs human grader B | 0.624 | 0.630 | 0.523 | 0.691 | 1.282 |
