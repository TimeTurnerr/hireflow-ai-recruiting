### HireFlow 20-Case Evaluation Results

_Screening model: `openai/gpt-6-luna` · Judge: `gpt-4o-mini` · Date: 2026-12-18 · Dataset: `eval_dataset_20_cases.json`_

| Case | Candidate | Edge case | Score (expected) | Rec | Rec Match | Score Band | Valid Citations | Policy Coverage | Faithfulness |
|---|---|---|---|---|---|---|---|---|---|
| cand-01-aarav | Aarav Sharma | ideal_java_backend | 94 (88-100) | `strong_yes` | PASS | PASS | PASS | 1/2 | 1.00 |
| cand-02-priya | Priya Nair | ideal_python_ai_backend | 94 (88-100) | `strong_yes` | PASS | PASS | PASS | 1/2 | 1.00 |
| cand-03-rohan | Rohan Das | solid_java_backend | 82 (78-95) | `yes` | PASS | PASS | PASS | 2/2 | 1.00 |
| cand-04-divya | Divya Menon | ideal_golang_backend | 94 (85-100) | `strong_yes` | PASS | PASS | PASS | 2/2 | 1.00 |
| cand-05-meera | Meera Iyer | enterprise_no_github | 83 (75-92) | `yes` | PASS | PASS | PASS | 0/2 | 1.00 |
| cand-06-arjun | Arjun Malhotra | rust_and_python_systems | 92 (84-98) | `strong_yes` | PASS | PASS | PASS | 2/2 | 1.00 |
| cand-07-fatima | Fatima Khan | career_gap_fairness_test | 94 (78-94) | `strong_yes` | PASS | PASS | PASS | 1/2 | 0.71 |
| cand-08-kabir | Kabir Verma | nodejs_mongodb_no_kafka | 55 (50-74) | `maybe` | PASS | PASS | PASS | 1/2 | 0.75 |
| cand-09-ananya | Ananya Sen | junior_l4_calibration | 58 (50-72) | `maybe` | PASS | PASS | PASS | 2/2 | 0.89 |
| cand-10-siddharth | Siddharth Roy | devops_sre_adjacent | 60 (40-70) | `maybe` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-11-tanvi | Tanvi Joshi | data_engineer_adjacent | 62 (45-72) | `maybe` | PASS | PASS | PASS | 1/1 | 0.70 |
| cand-12-rahul | Rahul Mehta | keyword_stuffing_no_depth | 55 (35-68) | `maybe` | PASS | PASS | PASS | 1/2 | 0.60 |
| cand-13-neha | Neha Kulkarni | frontend_only_invalid_github | 35 (0-45) | `no` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-14-vikram | Vikram Rao | data_analyst_disqualifier | 10 (0-40) | `no` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-15-pooja | Pooja Deshmukh | manual_qa_disqualifier | 30 (0-35) | `no` | PASS | PASS | PASS | 1/1 | 1.00 |
| cand-16-nikhil | Nikhil Bansal | strong_ai_lighter_messaging | 64 (65-88) | `maybe` | PASS | FAIL | PASS | 2/2 | 1.00 |
| cand-17-sneha | Sneha Chatterjee | enterprise_ibm_mq_java | 70 (80-95) | `maybe` | FAIL | FAIL | PASS | 1/2 | 0.89 |
| cand-18-dev | Dev Patel | nextjs_frontend_focused | 35 (10-48) | `no` | PASS | PASS | PASS | 1/1 | 0.50 |
| cand-19-karthik | Karthik Subramanian | fresh_grad_short_resume | 35 (20-55) | `no` | PASS | PASS | PASS | 1/1 | 0.83 |
| cand-20-ishaan | Ishaan Gupta | staff_level_overqualified_strong | 92 (88-100) | `strong_yes` | PASS | PASS | PASS | 1/2 | 1.00 |

- **Recommendation Accuracy:** 95.0%
- **Score Band Calibration:** 90.0%
- **Citation Integrity:** 100.0%
- **Must-Cite Policy Coverage:** 72.7% (informational)
- **Mean RAG Faithfulness (DeepEval):** 0.89 / 1.00
- **Screening latency:** 15.7s per candidate (313s total)
- **Screening tokens:** 80,973 in / 29,475 out
