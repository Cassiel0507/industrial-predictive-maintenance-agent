# Agent and pipeline contracts

## Status and existing contracts

The SOP retrieval request, response, and service, local Pipeline, both work-order
agent implementations, and provider-neutral structured-output client contract
are implemented. `LLMMaintenanceWorkOrderAgent` accepts an injected local mock
or Azure Foundry Responses API client. Settings validation does not make a model
call; the historical Azure test is documented separately from offline tests.
The SOP service is defined in
[sop_retrieval.py](../../src/industrial_maintenance/knowledge/sop_retrieval.py).
Pipeline and mock contracts are in
[pipeline.py](../../src/industrial_maintenance/agents/pipeline.py). Existing
contracts reused by these components include:

- `MaintenancePipeline` calls the loaded artifact's `predict_proba()` once,
  extracts the positive-class probability using the classifier's actual
  `classes_` order, and applies the saved threshold to create `PredictionResult`.
  The artifact and threshold are defined in
  [ml/training.py](../../src/industrial_maintenance/ml/training.py).
- `DocumentChunk` stores original chunk text and source metadata in
  [knowledge/models.py](../../src/industrial_maintenance/knowledge/models.py).
- `MetadataFilters`, `HybridSearchResult`, and `HybridSearchBackend` define the
  supported retrieval filters, result fields, and one combined hybrid-search
  call in [knowledge/retrieval.py](../../src/industrial_maintenance/knowledge/retrieval.py).
- The prepared index mapping preserves chunk content and metadata in
  [knowledge/search_documents.py](../../src/industrial_maintenance/knowledge/search_documents.py).
- `AzureSearchSettings` selects `text-embedding-3-small` and defaults to 1536
  dimensions in [config.py](../../src/industrial_maintenance/config.py).

The ML target is the binary `Machine failure` label. The five AI4I failure-mode
labels are not model inputs and are not the trained model's predicted fault
types. Any project-specific fault-code mapping must be documented as simulated,
not as actual Siemens equipment codes.

## SOP Retrieval Service

The implemented service is `SOPRetrievalService(backend)` with
`retrieve(request) -> SOPRetrievalResponse`. The request is Pydantic-validated,
the query is deterministic, and the injected backend is called exactly once.
The default local configuration uses `MockHybridSearchBackend`; the implemented
Azure AI Search backend can be selected explicitly.

### Input

| Field | Required | Contract |
| --- | --- | --- |
| `prediction_label` | Yes | `target` must be `Machine failure`; `value` must be `1`. Label `0` is rejected. The Pipeline must invoke retrieval only for the positive prediction. |
| `fault_probability` | No | Optional finite positive-class probability in `[0, 1]`; not a measure of physical-cause certainty. |
| `sensor_observations` | No | Optional list of `{name, value, unit?}`. Values are numeric or strings; names must be unique and numeric values finite. |
| `fault_codes` | No | Optional known codes. They are never inferred from the prediction. |
| `filters` | No | Optional existing `MetadataFilters`: `equipment_type`, `document_type`, `status`, `language`, `fault_codes`, `synthetic`. Only these fields are supported. |
| `top_k` | No | Positive integer result limit; defaults to `5`. |

Query format is stable: `Machine failure=1`, followed when supplied by
`positive-class probability=<value>`, sorted sensor observations as
`name=value unit`, and sorted distinct fault codes from the request and any
explicit fault-code filter. These parts are joined with `; `. Input observation
order does not affect the query. Supplied request codes are merged with existing
`filters.fault_codes` without duplicates; all other explicit filters are
preserved, and no implicit filters are added. With no codes in either place, no
fault-code filter is created. The service does not call an LLM, construct
embeddings, add timestamps or machine history, or perform search or ranking
itself.

### Output

| Field | Required | Contract |
| --- | --- | --- |
| `search_query` | Yes | Exact query sent to the backend for traceability. |
| `chunks` | Yes | Zero or more retrieved source passages. |
| `chunks[].chunk_id` | Yes | Source chunk identifier. |
| `chunks[].document_id` | Yes | SOP document identifier. |
| `chunks[].title` | Yes | SOP document title. |
| `chunks[].section` | Yes | Source section. |
| `chunks[].content` | Yes | Original retrieved text, unchanged. |
| `chunks[].fault_codes` | No | Fault-code metadata only when the retrieval implementation supplies it. |
| `chunks[].score` | Yes | Required by the existing `HybridSearchResult`; a finite non-negative retrieval-ranking score. It is not an ML failure probability or root-cause confidence. |

Other source-backed metadata may be carried through when available, but must not
be fabricated. In the current typed result, equipment/document type, status,
language, fault codes, and synthetic status are optional. `source_path` exists on
`DocumentChunk` and in the search index mapping, but not on
`HybridSearchResult`; do not promise it from the current retrieval interface.

Example (illustrative values; content is a placeholder, not an SOP instruction):

```json
{
  "prediction_label": {
    "target": "Machine failure",
    "value": 1
  },
  "fault_probability": 0.83,
  "sensor_observations": [
    {"name": "rotational_speed_rpm", "value": 1200, "unit": "rpm"},
    {"name": "torque_nm", "value": 48.5, "unit": "Nm"}
  ],
  "fault_codes": [],
  "filters": {
    "equipment_type": "milling_machine",
    "status": "active"
  },
  "top_k": 5
}
```

```json
{
  "search_query": "Machine failure=1; positive-class probability=0.83; sensor observations: rotational_speed_rpm=1200 rpm, torque_nm=48.5 Nm",
  "chunks": [
    {
      "chunk_id": "example-chunk-1",
      "document_id": "example-sop",
      "title": "Example SOP title",
      "section": "Example section",
      "content": "[unchanged original SOP passage]",
      "fault_codes": ["[source-backed code]"],
      "score": 0.76
    }
  ]
}
```

## Maintenance Work Order Agent Interface and Implementations

`MaintenanceWorkOrderAgent` is the injected protocol. The implemented
`LLMMaintenanceWorkOrderAgent` receives the validated prediction, supplied sensor
observations, and complete retrieval response. It creates one deterministic
`WorkOrderLLMRequest`, calls its injected `WorkOrderLLMClient` once, validates
the result with `WorkOrderDraft`, and rejects a model assessment that differs
from the supplied prediction. The local path injects `MockWorkOrderLLMClient`,
which returns a fixed fixture and makes no model or network call.

`DeterministicMockWorkOrderAgent` remains available as an alternative
implementation of the same protocol. It reports supplied observations, copies
references from returned chunks, leaves causes and recommendations empty, and
makes no Chat LLM calls. Neither implementation changes the Pipeline workflow.

### Input

| Field | Required | Contract |
| --- | --- | --- |
| `prediction` | Yes | Target, binary label, positive-class probability, and (when available) the model's decision threshold. A prediction does not establish a physical cause. |
| `sensor_observations` | Yes | Relevant observations actually supplied by the caller; may be incomplete or empty. Preserve their names and values. |
| `sop_evidence` | Yes | Retrieval result, including the query and zero or more unchanged passages with source references. Empty evidence is valid input but cannot support procedure recommendations. |

Example input:

```json
{
  "prediction": {
    "target": "Machine failure",
    "label": 1,
    "positive_probability": 0.83,
    "decision_threshold": 0.37
  },
  "sensor_observations": [
    {"name": "rotational_speed_rpm", "value": 1200, "unit": "rpm"},
    {"name": "torque_nm", "value": 48.5, "unit": "Nm"}
  ],
  "sop_evidence": {
    "search_query": "Machine failure=1; rotational_speed_rpm=1200 rpm; torque_nm=48.5 Nm",
    "chunks": []
  }
}
```

The numeric threshold and observations in this example are illustrative only.
Do not treat the threshold as an operating policy.

## Structured Work-Order LLM Client Contract

The implemented `WorkOrderLLMRequest` and `WorkOrderLLMClient` define a
provider-neutral structured-output boundary for the implemented work-order agent.
`WorkOrderLLMRequest` requires a non-empty `system_instruction`, non-empty
JSON-compatible `user_payload`, and non-empty `schema_name`. Its `json_schema`
defaults to `WorkOrderDraft.model_json_schema()`; a caller-supplied schema must
match that existing model schema. The payload is JSON-serializable but its
business structure is not independently validated by this request model.
`LLMMaintenanceWorkOrderAgent` supplies the existing prediction, observations,
and SOP evidence rather than introducing a duplicate output contract.

Example request (the `json_schema` is populated from `WorkOrderDraft` when
omitted):

```json
{
  "system_instruction": "Create a conservative, evidence-grounded draft.",
  "user_payload": {
    "prediction": {
      "target": "Machine failure",
      "label": 1,
      "positive_probability": 0.83,
      "decision_threshold": 0.37
    },
    "sensor_observations": [],
    "sop_evidence": {
      "search_query": "Machine failure=1",
      "chunks": []
    }
  },
  "schema_name": "maintenance_work_order"
}
```

`WorkOrderLLMClient.generate_structured_output(request)` returns a structured
mapping. `LLMMaintenanceWorkOrderAgent` is its only current business consumer.
`MockWorkOrderLLMClient` records the request and returns its configured fixture
unchanged; it makes no network call. `validate_work_order_output()` validates
the mapping with `WorkOrderDraft` and raises `InvalidStructuredResponseError`
on mismatch. The agent also rejects a result with an altered model assessment.
Client execution errors propagate without deterministic-agent fallback. The SDK
may apply its own retry policy.

The agent serializes the full `PredictionResult`, supplied observations (or an
empty list), retrieval query, and each original chunk in retrieval order. Chunk
content, score, and available source metadata are passed without summarization
or truncation. Scores are search-ranking metadata only. Request serialization is
validated as JSON-compatible by `WorkOrderLLMRequest`.

### Optional Foundry settings

`AzureAIFoundrySettings.from_environment()` reads
`AZURE_AI_FOUNDRY_ENDPOINT`, `AZURE_AI_FOUNDRY_PROJECT_NAME`,
`AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT`, `AZURE_AI_FOUNDRY_API_VERSION`,
`AZURE_AUTH_MODE`, and `AZURE_AI_FOUNDRY_API_KEY`. Empty/local configuration is
valid. If endpoint, project, deployment, API version, or key is provided,
endpoint and deployment must be configured together. The
endpoint must be HTTPS without embedded credentials. Authentication mode is
`managed_identity` by default or `api_key`; API-key mode requires a non-empty
key, held as `SecretStr` and masked in settings representations and validation
diagnostics. Loading and validation do not initialize credentials, create
clients, or make network calls.

The settings loader reads the project root `.env`, then overlays the process
environment. When `WORK_ORDER_LLM_BACKEND=azure_foundry`, the Responses API v1
adapter requires `api_key` authentication, an endpoint, a deployment, and a
key; project name and API version are not required. The adapter uses the request
schema with Azure-unsupported constraints removed, then the existing Pydantic
validation enforces the full contract. The
[historical cloud test](../../reports/cloud/azure_e2e_test.md) is separate from
settings validation and offline tests.

### Output

Prefer a JSON Schema-constrained structured result. The proposed fields are:

| Field | Required | Contract |
| --- | --- | --- |
| `status` | Yes | Draft state; this agent never approves or executes work. |
| `fault_summary` | Yes | Concise summary separating the model result from observed conditions. |
| `model_assessment` | Yes | The supplied prediction label and probability, clearly identified as a model result rather than a physical observation or diagnosis. |
| `observed_facts` | Yes | Facts traceable only to supplied sensor observations; do not describe the model output as an observed physical fact. |
| `possible_causes` | Yes | Candidate items with a description, `status: "unverified"`, and any supporting evidence references; never present them as established root causes. |
| `recommended_inspection_steps` | Yes | Items with a recommendation and references to supporting SOP chunk/document and section. Empty if evidence does not support a step. |
| `recommended_corrective_actions` | Yes | Items with an action and references to supporting SOP chunk/document and section. Empty if unsupported. |
| `evidence_references` | Yes | Supplied references containing document ID, section, and chunk ID; never create references. |
| `human_approval_required` | Yes | Always `true`; approval is an external human decision. |
| `limitations` | Yes | Missing observations, absent/insufficient evidence, or other relevant uncertainty. |

Illustrative conservative output when no SOP evidence or sensor observations
were supplied:

```json
{
  "status": "draft",
  "fault_summary": "The model predicted Machine failure; this prediction does not establish a physical fault or its cause.",
  "model_assessment": {
    "target": "Machine failure",
    "label": 1,
    "positive_probability": 0.83,
    "decision_threshold": 0.37
  },
  "observed_facts": [],
  "possible_causes": [],
  "recommended_inspection_steps": [],
  "recommended_corrective_actions": [],
  "evidence_references": [],
  "human_approval_required": true,
  "limitations": ["No SOP evidence was retrieved; no maintenance instructions are proposed."]
}
```

## Pipeline

The implemented `MaintenancePipeline` accepts one pandas DataFrame row whose
columns exactly match `FEATURE_NAMES` in order. It does not use
`build_feature_matrix()` or require a target column. Sensor observations and
optional fault codes are supplied separately. It validates observation data and
does not add historical, rolling, or time-series features or modify feature
values outside the fitted model.

`MaintenancePipelineResponse` always includes the validated prediction and
`maintenance_analysis_triggered`. For label `0`, retrieval and work order are
absent. For label `1`, the response contains the complete retrieval response and
validated draft. The Pipeline uses the model artifact's saved threshold and the
classifier's actual `classes_` ordering to extract positive-class probability;
the prediction label must agree with that probability and threshold.

The binary prediction is the only trigger: `Machine failure = 1` invokes
retrieval and the agent; `Machine failure = 0` invokes neither. There is no
Low/Medium/High classification. Model, retrieval, agent, and validation failures
are surfaced rather than converted to successful empty results. The application
Persistence and response storage are not defined here.

## FastAPI `POST /monitor`

`MonitorRequest` requires the existing eight model features: `Type`, the five
AI4I raw sensor columns, `temperature_difference_k`, and
`estimated_mechanical_power_w`. Pydantic validates finite numeric values and
rejects extra fields. `Type` and source-column aliases are mapped to the internal
names in `FEATURE_NAMES`; the Pipeline receives exactly one row in that order.
The five raw numeric sensor readings are also passed as observations. The two
engineered features are model inputs, not represented as observed sensor facts.

`MonitorResponse` contains `prediction`, `work_order_generated`,
`retrieval_evidence`, and `work_order`. For label `0`, the generation flag is
false and both optional objects are `null`. For label `1`, the response contains
the exact retrieval response and validated draft. Nested prediction, SOP chunk,
and work-order fields reuse the existing Pydantic contracts; source content and
metadata are not rewritten.

By default, the app factory injects a loaded existing model artifact, an empty
`MockHybridSearchBackend`, and `DeterministicMockWorkOrderAgent` when the default
artifact is present. Azure Search and Foundry adapters can be selected through
configuration instead. If the default artifact is absent, the app still starts
and the endpoint returns 503 until an artifact is configured. Tests inject deterministic Pipeline
dependencies. Request validation errors use HTTP 422; unhandled Pipeline,
retrieval, agent, or provenance failures are returned as generic HTTP 500
responses rather than fabricated predictions or drafts. The default mock
configuration does not initialize cloud services.

## Error handling and reliability

| Condition | Expected behavior |
| --- | --- |
| No SOP documents retrieved | Continue only with factual prediction/observation context. Return no SOP-based inspection or corrective instructions; state that evidence was unavailable and require human review. |
| Retrieval service unavailable | Surface an explicit retrieval error or explicit unavailable result. Do not silently substitute the mock in production or generate unsupported instructions. |
| No relevant fault code available | Omit the code filter and construct the query from the label/probability and supplied observations. Never invent or derive a code from the binary prediction. |
| Incomplete sensor observations | Preserve the supplied values and identify missing context. Do not fabricate, infer, or silently impute observations for the agent. |
| ML prediction unavailable | Surface the prediction failure; do not invoke retrieval or the work-order agent as though a valid prediction existed. |
| LLM client request failure | Propagate the client error; do not retry, fall back to another agent, or return a success-shaped empty or free-text work order. |
| Invalid/incomplete structured LLM output | Reject it during schema/contract validation and surface a validation error. Do not return partially validated instructions. |
| Evidence reference is absent from retrieved chunks | The Pipeline rejects the draft; it does not repair or remove invented references. Every cause and recommendation must cite an actual supplied chunk. |
| No SOP evidence or evidence does not support a recommendation | The agent prompt requires empty recommendation lists and a limitation. The final work order must not contain unsupported causes or actions; human review remains required. |
| Recommendation conflicts with safety constraints | The prompt prohibits unsafe recommendations. Automated provenance validation does not prove semantic correctness or safety; human review is required. |
| Foundry configuration is incomplete or invalid | Raise a settings validation error; do not construct a client or fall back to another authentication mode. |
| Structured-output client execution fails | Propagate the error; do not return a success-shaped empty result. |

Retrieved scores, when present, are ranking metadata only. They are not
confidence scores for an ML prediction, causal diagnosis, or evidence adequacy.
The Pipeline checks that evidence references identify retrieved chunks, but this
does not prove the semantic correctness or safety of a diagnosis or
recommendation. Work orders remain drafts and require human approval.

## Offline evaluation contracts

`data/evaluation/sop_relevance.json` contains exactly 20 manually curated cases.
The loader checks each referenced document ID, project-simulated fault code, and
section against the parsed source SOPs. These relevance judgments apply only to
the synthetic corpus; they are not industrial ground truth and are not mappings
from AI4I failure labels to physical root causes.

`evaluate_retrieval_recall()` calculates Recall@1/3/5 using the first-ranked
unique document IDs represented by the supplied chunks. Duplicate chunks from
one document do not occupy multiple document ranks. Empty ranked results yield
zero recall when relevant documents are specified; cases without relevant
documents have non-applicable (`null`) metrics. These utilities do not invoke a
retrieval backend. Since `MockHybridSearchBackend` preserves fixture order
without ranking, the evaluation runner reports actual retrieval performance as
**NOT EVALUATED**.

`evaluate_work_order()` validates the existing `WorkOrderDraft`, checks citation
provenance with the Pipeline's shared validator, and performs limited lexical
checks for expected evidence topics/sections, unsupported root-cause wording,
and direct conflicts with explicitly negated SOP actions. Such rules can miss
semantic errors and require manual content review; no LLM judge or real LLM is
used. The runner's end-to-end checks use fixed mocks to exercise normal and
failure branches. Saved Task 3.2 metrics are copied from
`reports/ml/model_metadata.json` when available; missing metrics are reported
as unavailable and are never recomputed or invented.
