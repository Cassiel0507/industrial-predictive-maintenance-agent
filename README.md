# Industrial Predictive Maintenance Agent

An industrial AI portfolio application scaffold using AI4I 2020, Snowflake/dbt,
machine learning, document retrieval, agents, and Azure services. The repository
contains an offline-first implementation of its data engineering, machine-learning,
and local SOP document-processing foundations. Snowflake + dbt training was
validated on 2026-12-14; the warehouse is not currently available.

The agent workflow and its contracts are documented in
[agent architecture](docs/architecture/agent_architecture.md) and
[agent contracts](docs/architecture/agent_contracts.md). The local deterministic
SOP retrieval service, Pipeline, and mock work-order agent are implemented.
The provider-neutral structured-output client contract, Azure AI Search backend,
and optional Azure Foundry Responses API adapter are also implemented. Real
Foundry endpoint compatibility is not verified by the offline tests; a real
Azure end-to-end test has been completed separately.

## Dataset & Model

The [UCI AI4I 2020 Predictive Maintenance Dataset](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
(dataset ID 601, DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C),
license [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) contains
10,000 rows and 14 columns. It is a synthetic benchmark, not real telemetry;
test metrics do not establish generalization to industrial production.

The binary target is `Machine failure`. The
[download script](scripts/download_ai4i_dataset.py) obtains the dataset, and the
[training script](scripts/train_ai4i_model.py) produces the selected machine-failure
classification model artifact at `reports/ml/machine_failure_pipeline.joblib`.
Training uses an 85%
development / 15% holdout split, five-fold stratified cross-validation, and
out-of-fold (OOF) threshold selection on the development data. See the
[model evaluation](reports/ml/model_evaluation.md) for details.

Training and inference are separate:

```text
Training:  AI4I Dataset -> Validation -> Feature Engineering -> Training
           -> Evaluation -> Model Artifact
Inference: Container Apps -> FastAPI -> Load Model -> Prediction
           Positive prediction -> Azure AI Search -> Azure AI Foundry
           -> Maintenance Work Order Draft
```

The API loads the artifact during startup; it does not train the model. A normal
prediction returns without Search or Foundry calls. A positive prediction is not
proof of a physical fault or root cause, and its work order requires human approval.

## Data engineering

The flow is **AI4I CSV → Python validation and column mapping → Snowflake
`INDUSTRIAL_MAINTENANCE.RAW.RAW_SENSOR_DATA` → dbt
`STAGING.STG_SENSOR_CLEANED` → dbt `MART.MART_MACHINE_FEATURES`**.
`load_ai4i_csv()` validates locally. The separate
`scripts/load_ai4i_to_snowflake.py` entry point reuses the validated append-only
loader. Before writing, it rejects the entire load if any input UDI already exists
in RAW; it does not skip, merge, overwrite, or clean rows. The preflight is not a
concurrency lock, and partial loads require manual reconciliation. Failed loads and
connector-reported row-count mismatches are surfaced.

| AI4I CSV column | Snowflake column |
| --- | --- |
| `UDI` | `udi` |
| `Product ID` | `product_id` |
| `Type` | `product_type` |
| `Air temperature [K]` | `air_temperature_k` |
| `Process temperature [K]` | `process_temperature_k` |
| `Rotational speed [rpm]` | `rotational_speed_rpm` |
| `Torque [Nm]` | `torque_nm` |
| `Tool wear [min]` | `tool_wear_min` |
| `Machine failure` | `machine_failure` |
| `TWF`, `HDF`, `PWF`, `OSF`, `RNF` | `twf`, `hdf`, `pwf`, `osf`, `rnf` |

`dbt_project/setup/raw_sensor_data.sql` creates the fully-qualified RAW table.
`dbt_project/profiles.yml.example` uses environment variables and can be copied to
`~/.dbt/profiles.yml`. The dbt staging model casts values without filtering rows;
invalid casts become `NULL` and are surfaced by tests. The mart adds only point-wise
temperature difference and estimated mechanical power. The separate local
Snowflake-training entry point reads MART's existing feature values directly and
uses the same model workflow as CSV training.

On 2026-12-14, the Snowflake path was validated with 10,000 rows, 22/22 STAGING
tests, 2/2 MART tests, and one passing read-only integration test. Random Forest
was selected from the MART data, with 92.25% holdout Average Precision on the
synthetic AI4I benchmark. See the [Snowflake training pipeline guide](docs/training_pipeline_snowflake.md)
for the workflow, results, and limitations.

## Dataset and limitations

The official AI4I CSV is not tracked in the repository. Download the
[AI4I 2020 dataset](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
and place its CSV at `data/raw/ai4i2020.csv`. Files under `data/raw/` are ignored by
Git. UDI is a dataset-row identifier, not a machine identifier; rows are independent
observations without genuine timestamps or machine histories. Do not infer temporal
features from row order. The small CSV in `tests/fixtures/` is synthetic test data,
not a sample of the official records. Failure labels are preserved independently;
they are not assumed mutually exclusive.

## Official AI4I dataset analysis

The analysis uses the official [UCI AI4I 2020 dataset (ID 601)](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset),
DOI [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). UCI describes it as a
synthetic milling-machine scenario, not real telemetry or a continuous machine time
series. The downloader is explicit; tests never download data:

```powershell
python -m pip install -e ".[analysis]"
python scripts\download_ai4i_dataset.py
python scripts\analyze_ai4i_dataset.py
```

The original CSV and download metadata go to Git-ignored `data/raw/`. The report,
JSON profile, label/co-occurrence/feature CSVs, optional inconsistent-label
diagnostic, and PNG charts are generated under `reports/`. The analysis compares
`Machine failure` against the union of TWF/HDF/PWF/OSF/RNF without changing either
target. UDI is a row identifier; no machine histories or temporal features are
inferred. This profiling step does not train a model.

## Binary machine-failure modeling

The offline training workflow predicts the original `Machine failure` target and
keeps TWF/HDF/PWF/OSF/RNF, identifiers, and product IDs out of the model inputs.
It adds only point-wise temperature difference and estimated mechanical power. Rows
are independent observations; no temporal history or rolling features are inferred.

The workflow first reserves a stratified 15% final test set. It compares a
most-frequent dummy baseline, balanced logistic regression, balanced random forest,
and XGBoost using five-fold stratified cross-validation on the remaining 85%. Each
fold fits preprocessing within its own scikit-learn pipeline. XGBoost's
`scale_pos_weight` is calculated from that fold's training labels. Mean and
standard-deviation metrics, individual fold scores, and the development-only
out-of-fold threshold analysis are reported. The highest mean Average Precision
(PR-AUC) selects the model; the final threshold is selected from development
out-of-fold predictions. The chosen pipeline is then fit on all development rows
and evaluated once on the untouched test set.

Install the optional ML and chart dependencies, ensure the official CSV is in
`data/raw/ai4i2020.csv`, then run:

```powershell
python -m pip install -e ".[ml,analysis]"
python scripts\train_ai4i_model.py
```

Outputs are written under `reports/ml/`: cross-validation comparison and fold CSVs,
threshold-analysis CSV, model metadata JSON, evaluation Markdown, diagnostic charts,
and the fitted joblib artifact. The fitted pipeline and its selected decision threshold
are stored together in the joblib artifact; the metadata JSON also records the threshold
for inspection. The workflow is local/offline and makes no service calls. This is a
binary target baseline; it does not reconcile the previously observed disagreements
between `Machine failure` and the failure-mode labels.

## Offline evaluation

The evaluation framework uses the 20 manually curated document-level cases in
`data/evaluation/sop_relevance.json`. Judgments are grounded in the ten
fictional documents in `documents/sop/`; they are not vendor documentation,
industrial ground truth, or evidence that AI4I labels identify physical causes.
The evaluation loader validates referenced document IDs, simulated fault codes,
and section names against the actual SOP metadata.

Run the local evaluation without cloud credentials or network access:

```powershell
python scripts\run_offline_evaluation.py
```

Machine-readable results and a Markdown summary are written to
`reports/evaluation/`. The runner copies Task 3.2 development cross-validation
and untouched holdout results from `reports/ml/model_metadata.json` when that
file exists. When it is absent, those metrics, model identity, and saved
threshold are reported as unavailable; the runner does not retrain the model
or calculate substitute metrics. The existing offline report records the
availability at the time it was generated.

Document-level Recall@1, Recall@3, and Recall@5 utilities operate on actual
ranked results and deduplicate document IDs. The local mock preserves fixture
order rather than searching or ranking, so retrieval performance is
**NOT EVALUATED** by that offline run. Deterministic
work-order checks cover the existing structured contract, evidence provenance,
approval state, expected topic/section text, selected unsupported-cause wording,
and direct contradictions of explicit SOP prohibitions. These limited lexical
checks do not establish semantic correctness; manual content review and real
LLM quality evaluation remain pending. End-to-end runner checks exercise the
existing Pipeline with fixed local fixtures, not a trained model or real LLM.
No Azure AI Search, Azure AI Foundry, Snowflake, or external service is called.

## Local SOP parsing and semantic chunking

The local knowledge pipeline reads UTF-8 Markdown SOPs from `documents/sop/`,
excluding the catalogue `README.md`. It separates YAML front matter with
PyYAML's safe loader, validates the required metadata and unique document IDs,
then extracts the eight required sections without including front matter in
section text. Text before the first section is preserved as a document preamble.
Unexpected headings and malformed or incomplete documents raise explicit errors.

Chunking is deterministic and section-aware. The default target is 300 words with
up to 50 words of overlap. Paragraphs are grouped before splitting; long
paragraphs are split at sentence boundaries where possible and at whitespace
only as a fallback. Overlap is drawn only from the preceding chunk in the same
section. Chunks preserve source wording and carry document metadata, section
title, stable IDs, overlap count, and a portable source-relative path. The
unsectioned document title and synthetic notice are emitted separately under
the `Preamble` section label rather than joined to an SOP section.

Run the local pipeline to write JSON chunks to the ignored
`data/processed/sop_chunks.json` file:

```powershell
python scripts\chunk_sop_documents.py
```

The chunker supports `--source-dir`, `--output`, `--target-words`, and
`--overlap-words`. Run its offline tests with:

```powershell
python -m pytest tests\unit\test_document_loader.py tests\unit\test_document_parser.py tests\unit\test_chunking.py tests\unit\test_knowledge_pipeline.py
```

PyYAML is a direct project dependency because front matter is required for local
document ingestion. The deterministic retrieval service
described below provides a local orchestration layer over an injected backend; it
does not search documents itself.

## Local deterministic SOP retrieval service

`SOPRetrievalService` validates a positive `Machine failure = 1` request,
constructs a stable query from supplied probability, observations, and fault
codes, then delegates one hybrid-search call to its injected backend. It
preserves result content, metadata, ordering, and scores. The current local
backend is `MockHybridSearchBackend`, which returns fixture records without
similarity search, embeddings, or RRF. The service can instead use the implemented
Azure AI Search backend; the injected backend performs the network call.

## Local Pipeline and work-order agents

`MaintenancePipeline` accepts exactly one already-engineered feature row in
`FEATURE_NAMES` order and an injected loaded model artifact, retrieval service,
and work-order agent. A negative prediction returns only its prediction; a
positive prediction retrieves SOP evidence and returns a validated draft that
always requires human approval. `LLMMaintenanceWorkOrderAgent` builds a
deterministic request using the existing `WorkOrderDraft` schema, calls its
injected `WorkOrderLLMClient` once, and validates the returned draft and model
assessment. Local execution uses `MockWorkOrderLLMClient` with a configured
fixture; it does not call a real LLM. Pipeline evidence-provenance validation
rejects references not present in the retrieved SOP chunks. The existing
`DeterministicMockWorkOrderAgent` remains available as a no-client alternative
that produces no causes or recommendations.

The API defaults to `WORK_ORDER_LLM_BACKEND=mock`. Setting it to `azure_foundry`
uses the optional OpenAI SDK and the Responses API v1 with `AZURE_AUTH_MODE=api_key`,
the Foundry resource endpoint, deployment name, and API key. Configuration loads
the project root `.env` with process environment values taking precedence.
The adapter sends a schema adapted to the Azure-supported subset; the existing
Pydantic contract still validates the complete response. The historical Azure
test is documented separately; compatibility of another endpoint or deployment
requires its own verification.

## Local FastAPI backend

Install the optional API and ML dependencies:

```powershell
python -m pip install -e ".[api,ml]"
```

The API reuses the saved model-artifact loader and never trains during startup.
The default model path is `reports/ml/machine_failure_pipeline.joblib` relative
to the process working directory. Start the server from the project root, or
set `INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT` to an existing artifact path to
override the default. An explicitly configured missing artifact fails startup;
when only the default is missing, the app starts but `POST /monitor` returns
HTTP 503 rather than using a fabricated model. The `ml` extra pins
scikit-learn to 1.8.0 to match the existing artifact.

Start the local server from the project root:

```powershell
python -m uvicorn industrial_maintenance.api.app:app --reload
```

The endpoint is `POST /monitor`. It accepts one observation with the eight
model features:

```json
{
  "Type": "M",
  "Air temperature [K]": 300.0,
  "Process temperature [K]": 310.0,
  "Rotational speed [rpm]": 1200,
  "Torque [Nm]": 45.0,
  "Tool wear [min]": 100,
  "temperature_difference_k": 10.0,
  "estimated_mechanical_power_w": 5654.866776461628
}
```

A normal prediction returns no retrieval evidence or work order:

```json
{
  "prediction": {
    "target": "Machine failure",
    "label": 0,
    "positive_probability": 0.2,
    "decision_threshold": 0.5
  },
  "work_order_generated": false,
  "retrieval_evidence": null,
  "work_order": null
}
```

For `Machine failure = 1`, the local default uses an empty mock retrieval
backend and returns a conservative, unapproved draft. This illustrative response
shows the no-evidence case; an injected mock backend with fixtures returns its
original chunks and metadata:

```json
{
  "prediction": {
    "target": "Machine failure",
    "label": 1,
    "positive_probability": 0.83,
    "decision_threshold": 0.37
  },
  "work_order_generated": true,
  "retrieval_evidence": {
    "search_query": "Machine failure=1; positive-class probability=0.83; sensor observations: air_temperature_k=300.0 K, process_temperature_k=310.0 K, rotational_speed_rpm=1200 rpm, torque_nm=45.0 Nm, tool_wear_min=100 min",
    "chunks": []
  },
  "work_order": {
    "status": "draft",
    "fault_summary": "The model predicted Machine failure with positive-class probability 0.83. This prediction does not prove a physical fault or root cause.",
    "model_assessment": {
      "target": "Machine failure",
      "label": 1,
      "positive_probability": 0.83,
      "decision_threshold": 0.37
    },
    "observed_facts": [
      "air_temperature_k=300.0 K",
      "process_temperature_k=310.0 K",
      "rotational_speed_rpm=1200 rpm",
      "torque_nm=45.0 Nm",
      "tool_wear_min=100 min"
    ],
    "possible_causes": [],
    "recommended_inspection_steps": [],
    "recommended_corrective_actions": [],
    "evidence_references": [],
    "human_approval_required": true,
    "limitations": [
      "No SOP evidence was retrieved; no SOP-based recommendations are available."
    ]
  }
}
```

Interactive API documentation is available at
`http://127.0.0.1:8000/docs` (Swagger UI). The default API has no Azure
credentials or external-service dependency.

## Local Docker container

Docker Desktop (or another Docker Engine) is required to build and run the
container. Before building, ensure `reports/ml/machine_failure_pipeline.joblib`
exists. Build from the project root:

```powershell
docker build -t industrial-predictive-maintenance-agent:local .
```

The image uses the official `python:3.11-slim` base and installs the existing
`api`, `ml`, and `azure` optional dependency groups, including scikit-learn 1.8.0.
Its working directory is `/app`, so the default artifact path is
`/app/reports/ml/machine_failure_pipeline.joblib`. The image contains this model
file; other reports and model files, datasets, and `.env` files are excluded
from the build context. Uvicorn runs as a non-root user on port `8000` and can
read the bundled model. Rebuild the image after updating the model file.

Run the container without a model mount:

```powershell
docker run --rm -d --name maintenance-api -p 8000:8000 industrial-predictive-maintenance-agent:local
Invoke-RestMethod http://127.0.0.1:8000/health
# GET /health returns {"status":"healthy"}.
docker stop maintenance-api
```

`INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT`, if set, still overrides the default
and fails startup if the specified file is absent.
Azure AI Search, Azure AI Foundry, and Snowflake variables are not required for
the default local mock configuration. Inject any credentials at runtime, never
as build arguments or image files. The same image can use Azure backends when
explicitly configured. `GET /health` does not test model readiness. The API
endpoint is `POST /monitor`, and Swagger UI is at
`http://127.0.0.1:8000/docs`.

## Azure Container Apps deployment

The image was deployed and ran on Azure Container Apps. Real Azure end-to-end
tests completed for both normal and failure predictions. See the
[deployment record](docs/deployment/azure_container_apps.md) and
[cloud test record](reports/cloud/azure_e2e_test.md). These historical results
are separate from the offline mock evaluation and do not establish production
readiness.

## Azure AI Search hybrid retrieval

The current retrieval preparation reuses Task 4.2 `DocumentChunk` objects. An
offline mapper preserves chunk IDs, source content, SOP metadata, and source paths;
it deliberately does not create or populate `content_vector`. A JSON-compatible
index schema defines the content and filterable metadata fields, a 1536-dimensional
vector field, an HNSW cosine profile, and an Azure OpenAI vectorizer for
`text-embedding-3-small`. The deployment name and service endpoints are supplied
through optional validated settings in `.env.example`; local startup does not
require them.

The cloud indexing flow maps the existing chunks into the index and uses Azure
AI Search integrated vectorization with the configured Azure OpenAI
embedding deployment. At query time, the application-level `hybrid_search()`
contract represents one combined keyword-and-vector request. Azure AI Search
performs Reciprocal Rank Fusion (RRF) on the keyword and vector result lists;
optional filters are restricted to source-backed SOP metadata. The offline mock
preserves supplied fixture order and scores and is only a contract-test adapter; it
does not perform similarity search or RRF.

The Azure Search backend and resource-configuration script are implemented.
`SOP_RETRIEVAL_BACKEND` selects either the local `mock` or `azure` backend;
the latter sends a hybrid keyword-and-vector query to Azure AI Search. Integrated
vectorization uses Azure OpenAI `text-embedding-3-small` with 1536 dimensions.
Azure AI Search and Azure OpenAI are separate services with separate costs.
Semantic Ranker, Agentic Retrieval, query rewriting, and additional embedding
models are outside this architecture.

## Local checks and Snowflake setup

Requires Python 3.11+. Install the offline test dependencies and run tests:

```powershell
python -m pip install -e ".[api,dev,ml]"
python -m pytest
ruff check .
```

Set the `SNOWFLAKE_*` variables in your runtime environment (see `.env.example`);
never commit a populated `.env` or `profiles.yml`. Required settings are
`SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_WAREHOUSE`,
`SNOWFLAKE_DATABASE=INDUSTRIAL_MAINTENANCE`, and `SNOWFLAKE_SCHEMA=RAW`, plus
`SNOWFLAKE_PASSWORD` or `SNOWFLAKE_AUTHENTICATOR`. The example dbt profile also
requires `SNOWFLAKE_ROLE`, although it is optional for the Python connector.
Use an existing or self-configured Snowflake warehouse and configure a suitable
auto-suspend to limit idle compute costs. The 2026-12-14 validation used a
60-second auto-suspend. Install the local
dependencies with `.\.venv\Scripts\python.exe -m pip install -e ".[warehouse,ml,analysis]"`.

Copy the dbt profile example to `~/.dbt/profiles.yml`. It shows password
authentication; for authenticator-only login, set `SNOWFLAKE_AUTHENTICATOR` and
remove the profile's `password` entry. Create the RAW table by running
`dbt_project/setup/raw_sensor_data.sql` in Snowflake. From the project root, load
`.env` into the current PowerShell process without displaying its values, then load
the CSV and run dbt in the same PowerShell session:

```powershell
$dotenvJson = & .\.venv\Scripts\python.exe -c "import json; from dotenv import dotenv_values; print(json.dumps({k: v for k, v in dotenv_values('.env').items() if v is not None}))"
if ($LASTEXITCODE -ne 0) { throw "Failed to load .env" }
$dotenvValues = $dotenvJson | ConvertFrom-Json -ErrorAction Stop
$dotenvValues.PSObject.Properties | ForEach-Object {
    [Environment]::SetEnvironmentVariable($_.Name, [string]$_.Value, 'Process')
}
Remove-Variable dotenvJson, dotenvValues

.\.venv\Scripts\python.exe scripts\load_ai4i_to_snowflake.py --input data\raw\ai4i2020.csv
.\.venv\Scripts\dbt.exe debug --project-dir dbt_project
.\.venv\Scripts\dbt.exe run --project-dir dbt_project --select stg_sensor_cleaned
.\.venv\Scripts\dbt.exe test --project-dir dbt_project --select stg_sensor_cleaned
.\.venv\Scripts\dbt.exe run --project-dir dbt_project --select mart_machine_features
.\.venv\Scripts\dbt.exe test --project-dir dbt_project --select mart_machine_features
```

The dbt profile keeps the RAW source in its target schema and configures dbt models
to materialize in exactly `STAGING` and `MART`. Before training, verify row counts,
distinct/non-null/unique UDI, machine-failure class counts, and UDI-set equality
between the local CSV and all three warehouse layers. Compare source sensor values
between CSV, RAW, and STAGING; compare MART base features and both derived features
against the CSV joined by UDI. The opt-in integration test performs these read-only
checks:

```powershell
$env:RUN_SNOWFLAKE_INTEGRATION_TESTS = "true"
.\.venv\Scripts\python.exe -m pytest -m integration tests/integration/test_snowflake_training_data.py
```

Train locally from the dbt MART relation and save the artifact and reports in
`reports/ml/snowflake/`, separate from the existing CSV output:

```powershell
.\.venv\Scripts\python.exe scripts\train_ai4i_snowflake_model.py
```

The integration test is excluded from normal offline pytest and never modifies or
cleans up Snowflake data. The historical validation results do not imply that the
closed Snowflake environment is currently available.
