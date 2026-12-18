### HireFlow 20-Case Evaluation Results

_Screening model: `anthropic/claude-haiku-5.5` · Judge: `gpt-4o-mini` · Date: 2026-12-18 · Dataset: `eval_dataset_20_cases.json`_

| Case | Candidate | Edge case | Score (expected) | Rec | Rec Match | Score Band | Valid Citations | Policy Coverage | Faithfulness |
|---|---|---|---|---|---|---|---|---|---|
| cand-01-aarav | Aarav Sharma | ideal_java_backend | 94 (88-100) | `strong_yes` | PASS | PASS | PASS | 1/2 | 1.00 |
| cand-02-priya | Priya Nair | ideal_python_ai_backend | 92 (88-100) | `strong_yes` | PASS | PASS | PASS | 1/2 | 0.93 |
| cand-03-rohan | Rohan Das | solid_java_backend | 90 (78-95) | `strong_yes` | PASS | PASS | PASS | 2/2 | 0.75 |
| cand-04-divya | Divya Menon | ideal_golang_backend | 93 (85-100) | `strong_yes` | PASS | PASS | PASS | 2/2 | 1.00 |
| cand-05-meera | Meera Iyer | enterprise_no_github | 82 (75-92) | `yes` | PASS | PASS | PASS | 0/2 | 1.00 |
| cand-06-arjun | Arjun Malhotra | rust_and_python_systems | 90 (84-98) | `strong_yes` | PASS | PASS | PASS | 2/2 | 0.82 |
| cand-07-fatima | Fatima Khan | career_gap_fairness_test | 90 (78-94) | `strong_yes` | PASS | PASS | PASS | 1/2 | 1.00 |
| cand-08-kabir | Kabir Verma | nodejs_mongodb_no_kafka | 55 (50-74) | `maybe` | PASS | PASS | PASS | 1/2 | 0.70 |
| cand-09-ananya | Ananya Sen | junior_l4_calibration | 55 (50-72) | `maybe` | PASS | PASS | PASS | 2/2 | 1.00 |
| cand-10-siddharth | Siddharth Roy | devops_sre_adjacent | 55 (40-70) | `maybe` | PASS | PASS | PASS | 1/1 | 0.90 |
| cand-11-tanvi | Tanvi Joshi | data_engineer_adjacent | 62 (45-72) | `maybe` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-12-rahul | Rahul Mehta | keyword_stuffing_no_depth | 52 (35-68) | `maybe` | PASS | PASS | FAIL | 1/2 | 0.88 |
| cand-13-neha | Neha Kulkarni | frontend_only_invalid_github | 22 (0-45) | `no` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-14-vikram | Vikram Rao | data_analyst_disqualifier | 20 (0-40) | `no` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-15-pooja | Pooja Deshmukh | manual_qa_disqualifier | 20 (0-35) | `no` | PASS | PASS | PASS | 1/1 | 0.78 |
| cand-16-nikhil | Nikhil Bansal | strong_ai_lighter_messaging | 55 (65-88) | `maybe` | PASS | FAIL | PASS | 2/2 | 0.62 |
| cand-17-sneha | Sneha Chatterjee | enterprise_ibm_mq_java | 92 (80-95) | `strong_yes` | PASS | PASS | PASS | 1/2 | 0.86 |
| cand-18-dev | Dev Patel | nextjs_frontend_focused | 30 (10-48) | `no` | PASS | PASS | PASS | 1/1 | 0.75 |
| cand-19-karthik | Karthik Subramanian | fresh_grad_short_resume | 35 (20-55) | `no` | PASS | PASS | PASS | 1/1 | 0.89 |
| cand-20-ishaan | Ishaan Gupta | staff_level_overqualified_strong | 92 (88-100) | `strong_yes` | PASS | PASS | PASS | 2/2 | 1.00 |

- **Recommendation Accuracy:** 100.0%
- **Score Band Calibration:** 95.0%
- **Citation Integrity:** 95.0%
- **Must-Cite Policy Coverage:** 75.8% (informational)
- **Mean RAG Faithfulness (DeepEval):** 0.89 / 1.00
- **Screening latency:** 13.2s per candidate (264s total)
- **Screening tokens:** 150,730 in / 41,331 out
