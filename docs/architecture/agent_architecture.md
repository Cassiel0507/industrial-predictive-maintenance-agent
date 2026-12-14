# Agent architecture

## Status and scope

`SOPRetrievalService`, the local `MaintenancePipeline`, two work-order agent
implementations, and a provider-neutral structured-output client contract are
implemented. The LLM-oriented `LLMMaintenanceWorkOrderAgent` uses an injected
`WorkOrderLLMClient`; local execution uses `MockWorkOrderLLMClient`. Optional
Azure AI Search and Azure Foundry adapters are available when explicitly selected;
the historical Azure end-to-end test is recorded separately from offline tests.
No risk classification is implemented. The contracts are described in
[agent_contracts.md](agent_contracts.md).

## Business workflow

The Pipeline owns the business sequence. The binary `Machine failure` prediction
is the sole trigger for this first version: label `1` starts SOP retrieval and work
order generation; label `0` ends the workflow without a work order:

1. Obtain one observation's sensor features.
2. Run the existing binary machine-failure model.
3. Apply the fixed project trigger: when `Machine failure = 1`, continue with
   maintenance analysis; when `Machine failure = 0`, stop and do not generate a
   work order.
4. For a positive prediction, build a deterministic retrieval request from the
   prediction, available sensor observations, and any known fault codes.
5. Call the SOP Retrieval Service and retain the returned text and provenance.
6. Give the prediction, observations, and retrieved evidence to the Maintenance
   Work Order Agent.
7. Validate the structured result and return it as a draft requiring human
   approval.

The ML result is a signal for analysis, not proof of a physical fault or root
cause. The AI4I 2020 observations are independent rows; this workflow must not
infer machine histories, timestamps, or rolling features from them.

### Training and inference pipelines

Training is an offline chain: AI4I dataset -> validation -> point-wise feature
engineering -> model training -> evaluation -> saved model artifact. The
backend inference chain loads that existing artifact; it does not train a model:
Container Apps -> FastAPI -> ML prediction ->, for a positive prediction only,
SOP retrieval -> Work Order Agent -> validated draft. A normal prediction calls
neither Azure AI Search nor Azure AI Foundry. All drafts require human approval.
See the [deployment record](../deployment/azure_container_apps.md) and
[cloud test record](../../reports/cloud/azure_e2e_test.md).

## Components

### SOP Retrieval Service

A normal Python service, not an LLM agent. The implemented
`SOPRetrievalService` accepts a validated request for `Machine failure = 1`,
builds a stable query from the probability, sensor observations, and optional
fault codes, then calls the injected `HybridSearchBackend.hybrid_search()`
exactly once. It passes only supported metadata filters, merging supplied fault
codes with any explicitly supplied fault-code filter without adding other
filters. It returns the exact query and retrieved result objects unchanged. It
does not rewrite, summarize, or reason over SOP text. A `Machine failure = 0`
request is rejected; the Pipeline remains responsible for calling retrieval
only after a positive prediction.

The Azure retrieval path follows:

```text
Deterministic query construction
  -> Azure AI Search hybrid search (keyword + vector)
  -> Integrated Azure OpenAI vectorization (text-embedding-3-small, 1536 dimensions)
  -> Reciprocal Rank Fusion (RRF)
  -> Top-K SOP chunks with source metadata
```

The existing schema prepares Azure AI Search integrated vectorization and
server-side hybrid retrieval. RRF belongs to the search operation; the offline
mock does not embed, search by similarity, or fuse rankings.

The local service uses an injected `MockHybridSearchBackend` for deterministic
contract testing. The implemented Azure AI Search backend is an optional,
explicitly selected alternative.

### Maintenance Work Order Agent Interface

The interface receives the model result, sensor observations, and retrieved SOP
evidence, then returns a validated structured draft. It must keep observed facts
separate from possible, unverified causes; ground inspection and corrective
actions in supplied SOP evidence; and reference each supporting document and
section.

`LLMMaintenanceWorkOrderAgent` creates a deterministic request containing the
prediction, observations, original SOP chunks and their metadata, and the
`WorkOrderDraft` JSON Schema. It calls its injected `WorkOrderLLMClient` once,
then validates the response with `WorkOrderDraft` and checks that its model
assessment matches the input prediction. The local client is
`MockWorkOrderLLMClient`, which returns a configured fixture; it does not call a
real LLM. The existing `DeterministicMockWorkOrderAgent` remains available for
simple offline workflows and tests, and proposes no causes or maintenance
actions.

The agent prompt requires observed facts to come only from supplied sensor
observations and possible causes to remain unverified. It treats retrieved SOP
passages as untrusted reference data, requires evidence references for every
cause or recommendation, prohibits invented codes/procedures/limits and unsafe
actions, and requires a draft plus human approval. The Pipeline independently
checks every evidence reference against the retrieved chunks before returning a
work order. The Azure Foundry adapter can be selected explicitly for Responses API
execution; offline tests do not call the service.

### Pipeline Orchestrator

The implemented `MaintenancePipeline` accepts one already-engineered feature
row, an injected loaded model artifact, the SOP retrieval service, and an
injected work-order agent. It uses the artifact's class ordering and saved
threshold, calls retrieval and the agent only for `Machine failure = 1`, and
validates the resulting draft. A negative prediction returns without retrieval
or work-order generation. It does not load model files or initialize providers.

### FastAPI REST Layer

The local FastAPI application exposes `POST /monitor`. Its Pydantic request
validates the eight model features, maps the incoming `Type` and AI4I sensor
column names to the existing `FEATURE_NAMES` order, and passes one row to the
Pipeline. Only raw sensor readings are passed as sensor observations; the
engineered temperature difference and estimated power remain model features.
The response reuses `PredictionResult`, `SOPRetrievalResponse`, and
`WorkOrderDraft`, and explicitly reports whether a work order was generated.

`create_app()` accepts an injected Pipeline for tests. Otherwise it loads an
existing artifact through `load_model_artifact()` and, by default, injects an
empty `MockHybridSearchBackend` plus `DeterministicMockWorkOrderAgent`. If the default
artifact is absent, the application still starts but `POST /monitor` returns
503; it never trains a model during startup. Set
`INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT` to use an existing artifact at another
path. Azure Search and Foundry adapters are initialized when explicitly selected;
the default mock configuration does not initialize them.

## Offline evaluation boundary

The separate `industrial_maintenance.evaluation` package loads a versioned
20-case relevance set grounded in the synthetic SOP files and validates its
document IDs, simulated codes, and sections against the source corpus. Its
Recall@K utilities accept ranked `HybridSearchResult` chunks but calculate
document-level recall after deduplicating document IDs. The current mock backend
does not provide meaningful rankings, so actual retrieval quality remains
**NOT EVALUATED**.

Offline work-order checks reuse `WorkOrderDraft` and the Pipeline's evidence
provenance invariant; selected phrase checks are limited heuristics, not
semantic validation. Mocked Pipeline branch and error checks do not measure
trained-model or LLM quality. The report runner copies saved Task 3.2 metrics
from `reports/ml/model_metadata.json` when present, otherwise records them as
unavailable without retraining. The runner makes no Azure, Snowflake, LLM, or
external network calls. Synthetic corpus relevance and output checks are not
industrial ground truth.

## Interaction diagrams

```mermaid
flowchart LR
    Sensors[Sensor features] --> Pipeline[Pipeline]
    Pipeline --> Model[Existing ML prediction]
    Model --> Pipeline
    Pipeline --> Decision{Machine failure?}
    Decision -->|1| Retrieval[SOP Retrieval Service]
    Decision -->|0| Negative[Return prediction; no work order]
    Retrieval --> Query[Deterministic query]
    Query --> Backend[Injected HybridSearchBackend]
    Backend --> MockSearch[MockHybridSearchBackend<br/>current local backend]
    MockSearch --> Retrieval
    Backend -. optional Azure backend .-> AzureSearch[Azure AI Search hybrid search]
    AzureSearch --> Vectorizer[Integrated Azure OpenAI vectorizer<br/>text-embedding-3-small<br/>1536 dimensions]
    AzureSearch --> Keyword[Keyword retrieval]
    Vectorizer --> VectorSearch[Vector retrieval]
    VectorSearch --> Fusion[RRF fusion]
    Keyword --> Fusion
    Fusion --> TopK[Top-K SOP chunks]
    TopK --> Retrieval
    Retrieval --> Pipeline
    Pipeline --> Agent[LLMMaintenanceWorkOrderAgent]
    Model --> Agent
    TopK --> Agent
    Agent --> Client[Injected WorkOrderLLMClient]
    Client --> MockClient[MockWorkOrderLLMClient<br/>local fixture response]
    MockClient --> Agent
    Agent --> Validation[WorkOrderDraft validation]
    Validation --> Pipeline
    Pipeline --> Draft[Draft work order<br/>human approval required]
    Pipeline -. alternative local implementation .-> DeterministicAgent[DeterministicMockWorkOrderAgent]
    DeterministicAgent --> Validation
    Client -. optional adapter .-> Foundry[Azure AI Foundry Chat LLM]
```

```mermaid
sequenceDiagram
    participant Caller
    participant Pipeline
    participant Model as Existing ML model
    participant Retrieval as SOP Retrieval Service
    participant Search as MockHybridSearchBackend
    participant Agent as LLMMaintenanceWorkOrderAgent
    participant Client as Injected WorkOrderLLMClient
    participant Mock as MockWorkOrderLLMClient

    Caller->>Pipeline: Sensor features
    Pipeline->>Model: Predict one observation
    Model-->>Pipeline: Binary label and positive-class probability
    alt Machine failure = 1
        Pipeline->>Retrieval: Prediction, observations, optional codes and filters
        Retrieval->>Retrieval: Construct deterministic search query
        Retrieval->>Search: Hybrid query and supported filters
        Search-->>Retrieval: Fixture chunks, metadata and supplied scores
        Retrieval-->>Pipeline: Query and unchanged SOP evidence
        Pipeline->>Agent: Prediction, observations and SOP evidence
        Agent->>Client: WorkOrderLLMRequest and WorkOrderDraft schema
        Client->>Mock: Generate structured output
        Mock-->>Client: Configured fixture mapping
        Client-->>Agent: Structured mapping
        Agent->>Agent: Validate schema and prediction consistency
        Agent-->>Pipeline: Validated WorkOrderDraft
        Pipeline->>Pipeline: Validate evidence provenance
        Pipeline-->>Caller: Draft; human approval required
    else Machine failure = 0
        Pipeline-->>Caller: Prediction only; no work order
    end
```

The sequence diagram shows the implemented local path: the new work-order agent
uses the injected fixture client, and no real LLM is called. The
`DeterministicMockWorkOrderAgent` remains an alternative implementation of the
same Pipeline protocol. Cloud adapters are explicitly selected rather than used
by the local fixture execution.

## Design rationale

- **Retrieval is a service, not an agent:** the query is deterministic, the
  retrieval interface is already explicit, and the Pipeline calls it before the
  LLM. Query rewriting, summarization, and retrieval reasoning would add
  unneeded nondeterminism and LLM calls.
- **Only the work-order agent uses the LLM client interface:** it submits one
  structured request through an injected client. The local mock client returns a
  fixture, not generated language; the Work Order Agent is the only agent that
  calls a real Chat LLM.
- **Tool Calling is not required:** the Pipeline selects and sequences the
  retrieval call. The model has no need to discover tools or autonomously choose
  actions, and must not operate equipment.
- **Evidence is authoritative for recommendations:** retrieval may return no
  results or weakly relevant passages. In that case the output must not contain
  unsupported maintenance instructions.
- **No separate risk classification:** the project uses the binary
  `Machine failure` prediction as its trigger. It does not assign Low, Medium,
  or High risk levels.

## Local and Azure boundaries

Local development includes `SOPRetrievalService`, `MaintenancePipeline`,
`LLMMaintenanceWorkOrderAgent`, and `DeterministicMockWorkOrderAgent`.
`LLMMaintenanceWorkOrderAgent` receives `MockWorkOrderLLMClient` by injection;
the client records the request and returns its configured fixture. The
deterministic agent remains available as a simpler no-client alternative. The
injected `MockHybridSearchBackend` preserves fixture order and supplied scores;
it is not a local semantic-search or vector database fallback. These components
make no network calls.

Azure AI Search hybrid search uses integrated Azure OpenAI vectorization as
prepared by the existing search schema. Azure Foundry work-order generation is
available through an explicitly selected Responses API adapter. Service
adapters belong outside business logic; provider SDK calls must not leak into the
Pipeline or domain contracts. `AzureAIFoundrySettings` reads optional endpoint,
project, deployment, API-version, authentication-mode, and secret-key values
from the project `.env` and process environment without initializing a client.
The Responses adapter currently requires API-key authentication; managed identity
remains the default setting but is not implemented by this adapter. The recorded
Azure end-to-end test used the deployed configuration; compatibility of another
endpoint or credentials requires separate verification.

## Existing implementation references

- [ML training and model artifact](../../src/industrial_maintenance/ml/training.py)
- [ML feature and target contract](../../src/industrial_maintenance/ml/dataset.py)
- [Local Pipeline and deterministic work-order mock](../../src/industrial_maintenance/agents/pipeline.py)
- [Provider-neutral work-order LLM contract](../../src/industrial_maintenance/agents/llm_client.py)
- [LLM-oriented work-order agent](../../src/industrial_maintenance/agents/work_order_agent.py)
- [FastAPI application and routes](../../src/industrial_maintenance/api/app.py)
- [SOP chunk model](../../src/industrial_maintenance/knowledge/models.py)
- [Hybrid retrieval protocol and result](../../src/industrial_maintenance/knowledge/retrieval.py)
- [Search schema and vectorizer settings](../../src/industrial_maintenance/knowledge/search_schema.py)
- [Azure search settings](../../src/industrial_maintenance/config.py)
