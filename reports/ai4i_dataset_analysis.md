# AI4I 2020 Dataset Profile and Failure-Label Analysis

## Dataset provenance

- Official source: [UCI Machine Learning Repository, dataset 601](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
- DOI: [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C)
- License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Dataset description: synthetic industrial milling-machine predictive-maintenance
  scenario; not real machine telemetry or continuous machine histories.
- Download date (UTC): 2026-12-08T12:51:54+00:00
- Local source file: `ai4i2020.csv`
- Rows: **10,000**; columns: **14**
- pandas memory usage: 1,190,132 bytes

## Schema and data quality

Observed columns: `UDI`, `Product ID`, `Type`, `Air temperature [K]`, `Process temperature [K]`, `Rotational speed [rpm]`, `Torque [Nm]`, `Tool wear [min]`, `Machine failure`, `TWF`, `HDF`, `PWF`, `OSF`, `RNF`.

No missing or unexpected source columns were observed. Original column order also matches the ingestion mapping.

| Column | pandas dtype | Missing |
| --- | --- | ---: |
| `UDI` | `int64` | 0 |
| `Product ID` | `str` | 0 |
| `Type` | `str` | 0 |
| `Air temperature [K]` | `float64` | 0 |
| `Process temperature [K]` | `float64` | 0 |
| `Rotational speed [rpm]` | `int64` | 0 |
| `Torque [Nm]` | `float64` | 0 |
| `Tool wear [min]` | `int64` | 0 |
| `Machine failure` | `int64` | 0 |
| `TWF` | `int64` | 0 |
| `HDF` | `int64` | 0 |
| `PWF` | `int64` | 0 |
| `OSF` | `int64` | 0 |
| `RNF` | `int64` | 0 |

| check | count |
| --- | --- |
| Duplicate complete rows | 0 |
| Rows with duplicate UDI | 0 |
| Invalid UDI values (missing, non-positive, or non-integer) | 0 |
| Rows in duplicated Product ID groups | 0 |
| Invalid product type values | 0 |
| Missing values | 0 |
| Rows with missing or invalid target labels | 0 |
| Product ID first-character / Type mismatches | 0 |

Unique Product IDs: **10,000**; rows in duplicated
Product ID groups: **0**.
Product ID is an identifier, not a continuous sensor feature; do not use it as a
model input without a documented justification. Its first character matches Type in
**10,000** of
**10,000** eligible rows.
Type counts: | value | count |
| --- | --- |
| L | 6000 |
| M | 2997 |
| H | 1003 |

### Numeric checks

_No non-numeric, infinite, or physically invalid negative numeric values detected._

Summary statistics are calculated from finite, successfully parsed values; the
counts above retain missing, non-numeric, infinite, and negative-value issues rather
than silently dropping the source records. Negative values are flagged as physically
invalid for UDI and sensor fields expected to be non-negative; no observations were
modified or removed.

| column | finite_count | non_numeric_count | infinite_count | negative_count | minimum | q25 | median | mean | q75 | maximum | standard_deviation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UDI | 10000 | 0 | 0 | 0 | 1.0 | 2500.75 | 5000.5 | 5000.5 | 7500.25 | 10000.0 | 2886.8956799071675 |
| Air temperature [K] | 10000 | 0 | 0 | 0 | 295.3 | 298.3 | 300.1 | 300.00493 | 301.5 | 304.5 | 2.0002586829157516 |
| Process temperature [K] | 10000 | 0 | 0 | 0 | 305.7 | 308.8 | 310.1 | 310.00555999999995 | 311.1 | 313.8 | 1.4837342191657208 |
| Rotational speed [rpm] | 10000 | 0 | 0 | 0 | 1168.0 | 1423.0 | 1503.0 | 1538.7761 | 1612.0 | 2886.0 | 179.2840959134266 |
| Torque [Nm] | 10000 | 0 | 0 | 0 | 3.8 | 33.2 | 40.1 | 39.986909999999995 | 46.8 | 76.6 | 9.968933725121337 |
| Tool wear [min] | 10000 | 0 | 0 | 0 | 0.0 | 53.0 | 108.0 | 107.951 | 162.0 | 253.0 | 63.65414663663636 |
| Machine failure | 10000 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0339 | 0.0 | 1.0 | 0.18098084265065362 |
| TWF | 10000 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0046 | 0.0 | 1.0 | 0.06767051004531426 |
| HDF | 10000 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0115 | 0.0 | 1.0 | 0.10662498247919606 |
| PWF | 10000 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0095 | 0.0 | 1.0 | 0.09700871645943425 |
| OSF | 10000 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0098 | 0.0 | 1.0 | 0.09851360562404211 |
| RNF | 10000 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 | 0.0019 | 0.0 | 1.0 | 0.043549737748530666 |

## Failure-label distributions and co-occurrence

Rates use the valid 0/1 count for each label. Invalid and missing counts are reported
separately. Joint mode analyses use 10,000
rows with valid values for all six labels; rows not eligible are listed by UDI in the
JSON profile and are not rewritten.

| label | zero_count | one_count | negative_rate | positive_rate | missing_count | invalid_count |
| --- | --- | --- | --- | --- | --- | --- |
| Machine failure | 9661 | 339 | 0.9661 | 0.0339 | 0 | 0 |
| TWF | 9954 | 46 | 0.9954 | 0.0046 | 0 | 0 |
| HDF | 9885 | 115 | 0.9885 | 0.0115 | 0 | 0 |
| PWF | 9905 | 95 | 0.9905 | 0.0095 | 0 | 0 |
| OSF | 9902 | 98 | 0.9902 | 0.0098 | 0 | 0 |
| RNF | 9981 | 19 | 0.9981 | 0.0019 | 0 | 0 |

Mode-count groups (zero, exactly one, exactly two, and three or more modes):
| no_failure_mode | exactly_one | exactly_two | three_or_more |
| --- | --- | --- | --- |
| 9652 | 324 | 23 | 1 |

Every observed TWF/HDF/PWF/OSF/RNF combination:

| bit_pattern | combination | mode_count | row_count | row_rate |
| --- | --- | --- | --- | --- |
| 00000 | No failure-mode label | 0 | 9652 | 0.9652 |
| 00001 | RNF | 1 | 18 | 0.0018 |
| 00010 | OSF | 1 | 78 | 0.0078 |
| 00100 | PWF | 1 | 80 | 0.008 |
| 01000 | HDF | 1 | 106 | 0.0106 |
| 10000 | TWF | 1 | 42 | 0.0042 |
| 00110 | PWF + OSF | 2 | 11 | 0.0011 |
| 01010 | HDF + OSF | 2 | 6 | 0.0006 |
| 01100 | HDF + PWF | 2 | 3 | 0.0003 |
| 10001 | TWF + RNF | 2 | 1 | 0.0001 |
| 10010 | TWF + OSF | 2 | 2 | 0.0002 |
| 10110 | TWF + PWF + OSF | 3 | 1 | 0.0001 |

Pairwise positive co-occurrence and directional conditional rates:

| label_a | label_b | both_positive_count | p_b_given_a | p_a_given_b |
| --- | --- | --- | --- | --- |
| TWF | HDF | 0 | 0.0 | 0.0 |
| TWF | PWF | 1 | 0.021739130434782608 | 0.010526315789473684 |
| TWF | OSF | 3 | 0.06521739130434782 | 0.030612244897959183 |
| TWF | RNF | 1 | 0.021739130434782608 | 0.05263157894736842 |
| HDF | PWF | 3 | 0.02608695652173913 | 0.031578947368421054 |
| HDF | OSF | 6 | 0.05217391304347826 | 0.061224489795918366 |
| HDF | RNF | 0 | 0.0 | 0.0 |
| PWF | OSF | 12 | 0.12631578947368421 | 0.12244897959183673 |
| PWF | RNF | 0 | 0.0 | 0.0 |
| OSF | RNF | 0 | 0.0 | 0.0 |

### Machine failure consistency

UCI describes `Machine failure` as the overall failure indicator associated with
the mode labels. The following comparison is computed from the CSV as supplied:

- Rows where both indicate failure: 330
- Rows where both indicate no failure: 9,643
- A mode is positive while Machine failure is 0:
  18
- Machine failure is 1 while all modes are 0:
  9
- Inconsistent records: 27
- UDI values for inconsistent records: 1222, 1303, 1438, 1749, 2073, 2560, 2750, 3066, 3453, 4045, 4685, 5472, 5490, 5496, 5510, 5537, 5554, 5640, 5942, 6092, 6479, 6914, 6961, 7489, 7869, 8507, 9016
- Diagnostic rows: [ai4i_inconsistent_label_records.csv](ai4i_inconsistent_label_records.csv).

Machine failure is compared with the OR of the five original indicators. No target is
overwritten or reconciled. A diagnostic CSV is emitted only if inconsistencies exist.

## Feature distributions

The sensor-only correlation matrix is in
[`ai4i_sensor_feature_correlations.csv`](ai4i_sensor_feature_correlations.csv).
It excludes target labels and is descriptive, not causal. Sensor summaries grouped
by Machine failure:

| machine_failure | feature | count | mean | median | standard_deviation | minimum | q25 | q75 | maximum |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Air temperature [K] | 9661 | 299.9739985508746 | 300.0 | 1.9907479694438195 | 295.3 | 298.3 | 301.5 | 304.5 |
| 0 | Process temperature [K] | 9661 | 309.99556981678916 | 310.0 | 1.4868460647646986 | 305.7 | 308.8 | 311.1 | 313.8 |
| 0 | Rotational speed [rpm] | 9661 | 1540.2600144912535 | 1507.0 | 167.39473403228348 | 1168.0 | 1429.0 | 1615.0 | 2695.0 |
| 0 | Torque [Nm] | 9661 | 39.62965531518476 | 39.9 | 9.472080111077105 | 12.6 | 33.1 | 46.3 | 70.0 |
| 0 | Tool wear [min] | 9661 | 106.69371700652107 | 107.0 | 62.94579046389409 | 0.0 | 52.0 | 160.0 | 246.0 |
| 1 | Air temperature [K] | 339 | 300.88643067846607 | 301.6 | 2.071472606797602 | 295.6 | 299.1 | 302.5 | 304.4 |
| 1 | Process temperature [K] | 339 | 310.2902654867257 | 310.4 | 1.3636856993841047 | 306.1 | 309.5 | 311.2 | 313.7 |
| 1 | Rotational speed [rpm] | 339 | 1496.486725663717 | 1365.0 | 384.94354727230365 | 1181.0 | 1326.5 | 1421.5 | 2886.0 |
| 1 | Torque [Nm] | 339 | 50.16814159292036 | 53.7 | 16.374498133978197 | 3.8 | 45.95 | 61.2 | 76.6 |
| 1 | Tool wear [min] | 339 | 143.78171091445427 | 165.0 | 72.75987593568681 | 0.0 | 84.5 | 207.5 | 253.0 |

Failure-mode positive counts and rates by Type:

| product_type | label | row_count | positive_count | positive_rate |
| --- | --- | --- | --- | --- |
| H | TWF | 1003 | 7 | 0.006979062811565304 |
| H | HDF | 1003 | 8 | 0.007976071784646061 |
| H | PWF | 1003 | 5 | 0.004985044865403789 |
| H | OSF | 1003 | 2 | 0.0019940179461615153 |
| H | RNF | 1003 | 4 | 0.003988035892323031 |
| L | TWF | 6000 | 25 | 0.004166666666666667 |
| L | HDF | 6000 | 76 | 0.012666666666666666 |
| L | PWF | 6000 | 59 | 0.009833333333333333 |
| L | OSF | 6000 | 87 | 0.0145 |
| L | RNF | 6000 | 13 | 0.0021666666666666666 |
| M | TWF | 2997 | 14 | 0.004671338004671338 |
| M | HDF | 2997 | 31 | 0.010343677010343676 |
| M | PWF | 2997 | 31 | 0.010343677010343676 |
| M | OSF | 2997 | 9 | 0.003003003003003003 |
| M | RNF | 2997 | 2 | 0.000667334000667334 |

The point-wise derived variables follow the dbt mart formulas:

- `temperature_difference_k` = Process temperature [K] − Air temperature [K]
- `estimated_mechanical_power_w` = Torque [Nm] × Rotational speed [rpm] × 2π / 60

Their summary statistics are in `ai4i_derived_feature_summary.csv`; correlations
among these derived fields, tool wear, and torque are in
`ai4i_pointwise_relationship_correlations.csv`. These are point-wise descriptive
relationships, not causal findings. No temporal variables are created.

## Class imbalance and target-design implications

Accuracy alone can conceal poor detection of rare failures in an imbalanced dataset.
Later model evaluation should report precision, recall, F1, PR-AUC, and confusion
matrices, and account for each target's positive support.

- A binary `Machine failure` baseline is feasible as an independently defined target: 339 positive observations among 10,000 valid labels (3.39% positive rate when defined). 27 valid-label row(s) disagree between Machine failure and the failure-mode union; preserve and investigate these records before target reconciliation.
- Keep TWF, HDF, PWF, OSF, and RNF as separate multilabel outputs for analysis; 24 row(s) have at least two positive modes, so collapsing them into one mutually exclusive multiclass target would lose observed co-occurrence.
- Defer a two-stage design until the 27 label disagreements are investigated; do not reconstruct one target from the other. `RNF` has 19 positive observation(s), the fewest among the modes, so per-mode evaluation may be unstable. Choose stratification, metrics, and confidence intervals using these actual supports; do not infer model quality from label counts.
- Evaluate imbalanced targets with precision, recall, F1, PR-AUC, and a confusion matrix in addition to accuracy. No model metrics were computed.

These are dataset-based recommendations only. They are not model results, and the
dataset's synthetic nature limits conclusions about real industrial equipment.

## Charts

- ![label_distribution](charts/label_distribution.png)
- ![failure_mode_cooccurrence](charts/failure_mode_cooccurrence.png)
- ![failure_mode_combinations](charts/failure_mode_combinations.png)
- ![sensor_distributions](charts/sensor_distributions.png)
- ![sensor_correlation](charts/sensor_correlation.png)
- ![sensor_by_machine_failure](charts/sensor_by_machine_failure.png)
- ![failure_modes_by_type](charts/failure_modes_by_type.png)

## Reproducibility

The analysis script reads the original CSV and writes the profile, tables, report,
and charts under `reports/`. Download metadata is recorded at download time. The
official source CSV remains unchanged in the Git-ignored `data/raw/` directory.
