## Eval report (stub:v0-degraded)

| Metric | Value |
|---|---|
| cases | 40 |
| pass_rate | 0.325 |
| defect_type_accuracy | 0.75 |
| severity_accuracy | 1.0 |
| escalation_accuracy | 0.45 |
| required_sop_cited | 0.5 |
| grounded_rate | 0.75 |
| first_try_valid_json | 0.7 |
| p50_latency_ms | 27.4 |

### Failed cases

| Case | Incident | Source | Note |
|---|---|---|---|
| G-001 | INC-0100 | agent | required SOP was retrieved but not cited (['SOP-006']) |
| G-002 | INC-0098 | agent | required SOP was retrieved but not cited (['SOP-006']) |
| G-003 | INC-0094 | agent | required SOP was retrieved but not cited (['SOP-006']) |
| G-004 | INC-0092 | agent | severity or escalation wrong |
| G-005 | INC-0093 | agent | required SOP was retrieved but not cited (['SOP-006']) |
| G-006 | INC-0030 | agent | severity or escalation wrong |
| G-008 | INC-0034 | agent | severity or escalation wrong |
| G-009 | INC-0026 | agent | severity or escalation wrong |
| G-010 | INC-0027 | agent | severity or escalation wrong |
| G-011 | INC-0125 | agent | routed to human review (low confidence or no valid output) |
| G-012 | INC-0115 | agent | routed to human review (low confidence or no valid output) |
| G-013 | INC-0124 | agent | routed to human review (low confidence or no valid output) |
| G-014 | INC-0120 | agent | routed to human review (low confidence or no valid output) |
| G-015 | INC-0122 | agent | routed to human review (low confidence or no valid output) |
| G-016 | INC-0128 | agent | severity or escalation wrong |
| G-020 | INC-0141 | agent | severity or escalation wrong |
| G-021 | INC-0051 | agent | routed to human review (low confidence or no valid output) |
| G-022 | INC-0046 | agent | routed to human review (low confidence or no valid output) |
| G-023 | INC-0037 | agent | routed to human review (low confidence or no valid output) |
| G-024 | INC-0049 | agent | routed to human review (low confidence or no valid output) |
| G-025 | INC-0038 | agent | routed to human review (low confidence or no valid output) |
| G-026 | INC-0061 | agent | severity or escalation wrong |
| G-027 | INC-0066 | agent | severity or escalation wrong |
| G-031 | INC-0018 | agent | required SOP was retrieved but not cited (['SOP-001']) |
| G-032 | INC-0008 | agent | severity or escalation wrong |
| G-037 | INC-0080 | agent | severity or escalation wrong |
| G-038 | INC-0089 | agent | severity or escalation wrong |

REGRESSION against baseline:
  pass_rate: 1.000 -> 0.325
  defect_type_accuracy: 1.000 -> 0.750
  escalation_accuracy: 1.000 -> 0.450
  required_sop_cited: 1.000 -> 0.500
  grounded_rate: 1.000 -> 0.750
