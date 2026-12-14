# Training Pipeline: Snowflake and dbt

## 1. Overview

The training pipeline develops a binary machine-failure prediction model from
AI4I 2020 observations and produces a local artifact and evaluation reports.
It is separate from the inference pipeline, which loads an existing artifact to
serve predictions.

Two training inputs are supported:

- The existing local CSV workflow.
- The optional Snowflake + dbt workflow, which reads already-engineered MART
  features into the same local training workflow; it does not use a separate
  modeling algorithm.

## 2. Architecture

```text
AI4I 2020 CSV
  -> Python validation and column mapping
  -> Snowflake RAW
  -> dbt STAGING
  -> dbt MART
  -> pandas DataFrame
  -> Existing ML training workflow
  -> Model artifact and evaluation reports
```

- **RAW:** stores validated source sensor observations and failure labels.
- **STAGING:** casts types without filtering rows; invalid numeric casts become
  `NULL` and are exposed by data tests rather than silently discarded.
- **MART:** adds point-wise temperature difference and estimated mechanical power.
- **Python training:** reads the MART feature columns and target into pandas,
  then uses the shared training workflow without recomputing MART features.

The eight model inputs, in `FEATURE_NAMES` order, are:

1. `product_type`
2. `air_temperature_k`
3. `process_temperature_k`
4. `rotational_speed_rpm`
5. `torque_nm`
6. `tool_wear_min`
7. `temperature_difference_k`
8. `estimated_mechanical_power_w`

UDI, Product ID, the `machine_failure` target, and failure-mode labels are not
model inputs. UDI identifies a dataset observation, not a physical machine.

## 3. Prerequisites and Configuration

Use Python 3.11+, an accessible Snowflake account, an existing or self-configured
warehouse, and the `INDUSTRIAL_MAINTENANCE` database with `RAW`, `STAGING`, and
`MART` schemas. Create the RAW table separately as described below. Configure a
suitable auto-suspend to limit idle compute costs. The 2026-12-14 validation
used a 60-second auto-suspend.

From the project root, install the training, warehouse, reporting, and test
dependencies into the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[warehouse,ml,analysis,dev]"
```

Copy [profiles.yml.example](../dbt_project/profiles.yml.example) to
`~/.dbt/profiles.yml`. The profile supplies dbt's Snowflake connection and its
target schema; use `RAW` as that target. The following environment variables
configure the connection:

| Variable | Purpose |
| --- | --- |
| `SNOWFLAKE_ACCOUNT` | Snowflake account identifier |
| `SNOWFLAKE_USER` | Login user |
| `SNOWFLAKE_PASSWORD` | Password authentication, when used |
| `SNOWFLAKE_AUTHENTICATOR` | Authentication method, when used |
| `SNOWFLAKE_ROLE` | Role for dbt and optionally the Python connector |
| `SNOWFLAKE_WAREHOUSE` | Existing compute warehouse |
| `SNOWFLAKE_DATABASE` | Database containing the three schemas |
| `SNOWFLAKE_SCHEMA` | Profile target and Python loader schema, `RAW` |

Python requires a password or authenticator; the example dbt profile references
both `SNOWFLAKE_PASSWORD` and `SNOWFLAKE_ROLE`. For authenticator-only login,
remove the profile's `password` entry and set `SNOWFLAKE_AUTHENTICATOR`. The
profile defaults the authenticator to Snowflake authentication if it is unset.
The Python connector does not require a role, but the example dbt profile expects
the role variable. Never commit a populated `.env` or `profiles.yml`.

From the project root, load local `.env` values into the current PowerShell
process without displaying them. Run the commands in the following sections in
the same PowerShell session:

```powershell
$dotenvJson = & .\.venv\Scripts\python.exe -c "import json; from dotenv import dotenv_values; print(json.dumps({k: v for k, v in dotenv_values('.env').items() if v is not None}))"
if ($LASTEXITCODE -ne 0) { throw "Failed to load .env" }
$dotenvValues = $dotenvJson | ConvertFrom-Json -ErrorAction Stop
$dotenvValues.PSObject.Properties | ForEach-Object {
    [Environment]::SetEnvironmentVariable($_.Name, [string]$_.Value, 'Process')
}
Remove-Variable dotenvJson, dotenvValues
```

Download the official AI4I dataset from the project root:

```powershell
.\.venv\Scripts\python.exe scripts\download_ai4i_dataset.py
```

Confirm the CSV is located at `data/raw/ai4i2020.csv`.

## 4. Data Ingestion

Run [raw_sensor_data.sql](../dbt_project/setup/raw_sensor_data.sql) manually in
Snowflake to create `INDUSTRIAL_MAINTENANCE.RAW.RAW_SENSOR_DATA` if it does not
already exist. With the local AI4I CSV in place, run:

```powershell
.\.venv\Scripts\python.exe scripts\load_ai4i_to_snowflake.py --input data\raw\ai4i2020.csv
```

The loader validates and maps the CSV, checks for existing input UDIs, and appends
to RAW. It rejects the complete load if any input UDI already exists; it does not
skip, merge, or overwrite records. Do not re-import a dataset already loaded:
the duplicate check will reject it. This preflight is not a concurrency lock.
After a partial load or reported failure, reconcile RAW manually before retrying;
the loader does not recover automatically.

## 5. dbt Transformations and Tests

The RAW source resolves to the profile target schema, `RAW`. The dbt project
configures `stg_sensor_cleaned` in `STAGING` and `mart_machine_features` in
`MART`. [generate_schema_name.sql](../dbt_project/macros/generate_schema_name.sql)
uses the configured model schema exactly instead of prefixing it with the target
schema. The validated run materialized both models as SQL views, not physical
tables.

From the project root, with the environment loaded as above:

```powershell
.\.venv\Scripts\dbt.exe debug --project-dir dbt_project
.\.venv\Scripts\dbt.exe run --project-dir dbt_project --select stg_sensor_cleaned
.\.venv\Scripts\dbt.exe test --project-dir dbt_project --select stg_sensor_cleaned
.\.venv\Scripts\dbt.exe run --project-dir dbt_project --select mart_machine_features
.\.venv\Scripts\dbt.exe test --project-dir dbt_project --select mart_machine_features
```

STAGING tests check UDI uniqueness and non-null values, required fields, and
accepted product types and binary labels. MART tests check UDI uniqueness and
non-nullness. These tests do not replace the cross-layer parity check.

## 6. Integration Validation

The opt-in [Snowflake parity test](../tests/integration/test_snowflake_training_data.py)
is read-only: it does not write or clean up Snowflake data. It compares the local
CSV with RAW, STAGING, and MART for row counts, non-null and unique UDIs, UDI set
equality, and `machine_failure` class counts. It also compares RAW/STAGING source
fields and MART base and derived features against the local CSV by UDI. The
mechanical-power comparison uses an absolute tolerance of `1e-8`.

With an available warehouse, environment loaded, and the models built:

```powershell
$env:RUN_SNOWFLAKE_INTEGRATION_TESTS = "true"
.\.venv\Scripts\python.exe -m pytest -m integration tests/integration/test_snowflake_training_data.py
```

Normal offline pytest excludes the real-service integration test.

## 7. Model Training from Snowflake MART

```powershell
.\.venv\Scripts\python.exe scripts\train_ai4i_snowflake_model.py
```

The script reads `MART.MART_MACHINE_FEATURES` in UDI order into pandas and passes
the eight precomputed features and binary target to the shared local workflow.
Training compares Dummy, Logistic Regression, Random Forest, and XGBoost using
five-fold stratified development-set cross-validation. It selects by mean CV
Average Precision, chooses the threshold using development out-of-fold
probabilities, and evaluates the final model once on the untouched holdout.

Artifacts and reports default to `reports/ml/snowflake/`, separate from the
existing CSV workflow's `reports/ml/` outputs. The CSV entry point remains:

```powershell
.\.venv\Scripts\python.exe scripts\train_ai4i_model.py
```

## 8. Actual End-to-End Validation Results

The following are historical results from the 2026-12-14 real-service run, as
reported by the project owner. The locally generated Snowflake training report
also records the model selection, CV scores, and holdout metrics below. The
Snowflake environment used for that run is now closed; these results were not
rerun for this documentation.

**Snowflake RAW**

| Check | Result |
| --- | ---: |
| Imported rows | 10,000 |
| Distinct UDI | 10,000 |
| NULL UDI / NULL `machine_failure` | 0 / 0 |
| Failure / normal rows | 339 / 9,661 |

**dbt and feature validation**

- STAGING: 22/22 tests passed; the model materialized as a view in `STAGING`.
- MART: 2/2 tests passed; the model materialized as a view in `MART`.
- MART: 10,000 rows and 10,000 distinct UDIs.
- Temperature-difference mismatches: 0; mechanical-power mismatches: 0.
  Maximum reported feature calculation errors: 0.
- Read-only `test_snowflake_training_layers_match_local_ai4i_csv`: 1 passed,
  1 deselected.

**Training from MART**

The run read 10,000 ordered MART rows and selected Random Forest at a threshold
of 0.40. Mean development CV Average Precision was:

| Candidate | CV Average Precision |
| --- | ---: |
| Dummy | 0.0339 |
| Logistic Regression | 0.4828 |
| Random Forest | 0.8618 |
| XGBoost | 0.8477 |

| Holdout metric | Result |
| --- | ---: |
| Precision | 90.20% |
| Recall | 90.20% |
| F1 | 90.20% |
| Average Precision | 92.25% |
| ROC-AUC | 96.97% |
| Accuracy | 99.33% |

These are results on the synthetic AI4I 2020 benchmark, not evidence of
generalization to real industrial equipment.

## 9. Reproducibility and Limitations

The repository retains the implementation and operating instructions. To repeat
the Snowflake + dbt path, provide your own accessible Snowflake account,
warehouse, schemas, credentials, and configuration. A closed Snowflake
environment cannot run the real warehouse integration directly. The local CSV
training workflow remains independently usable without Snowflake credentials.

AI4I observations are synthetic and independent; they are not real telemetry or
machine histories. The benchmark results must not be presented as validation in
an industrial production environment.
