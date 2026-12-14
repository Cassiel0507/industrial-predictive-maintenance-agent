# Project development instructions

## Architecture

- Use the `src/industrial_maintenance` package and keep application logic separate
  from external-service adapters.
- Keep cloud-provider SDK calls out of business logic; do not add provider selection
  or backend switching without a concrete requirement.
- Snowflake is the intended warehouse. Local SOP parsing/chunking and deterministic
  mock retrieval support offline development; Azure AI Search hybrid retrieval is
  the intended production retrieval service. Do not add a local vector-store
  fallback.
- Azure AI Foundry is the intended LLM platform. Select an agent framework only
  after an explicit compatibility test with the chosen Foundry endpoint and auth.
- Prefer managed identity in Azure. Inject secrets through the runtime environment;
  never commit credentials or a populated `.env`.

## Data and machine learning

- AI4I 2020 is not a continuous time series and has no genuine machine histories.
  Treat rows independently; do not infer timestamps, machine IDs, or rolling features.
- Investigate the target-label semantics, including TWF, HDF, PWF, OSF, and RNF,
  before deciding between multilabel and multiclass prediction.
- Exclude target columns and failure indicators from model inputs. Point-wise
  features such as temperature difference and estimated mechanical power are valid.
- Any simulated sensor stream must be documented as a replay, not real telemetry.
- Describe project-specific failure-code mappings as simulated, not as actual
  Siemens equipment codes.

## Quality and tests

- Use descriptive English names, type hints on public APIs, focused functions, and
  docstrings on important public types and functions.
- Use Pydantic for validated configuration and structured API data.
- Log application events with Python logging. Surface external-service errors
  explicitly; do not silently swallow exceptions.
- Unit tests must be deterministic and require no network or cloud resources.
  Mark real-service tests `integration` and run them only when explicitly enabled.
- Run `python -m pytest` and `ruff check .` for relevant changes.
