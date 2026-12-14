# Copilot instructions

- Keep business logic independent of Snowflake, Azure, and local retrieval providers.
- Treat AI4I 2020 rows as independent observations; never invent machine histories,
  timestamps, or rolling-window features.
- Exclude failure labels and indicators from model inputs. Investigate whether the
  failure targets call for multilabel or multiclass prediction before choosing.
- Describe project-specific failure-code mappings as simulated, not Siemens codes.
- Keep cloud and integration tests opt-in; unit tests must not make network calls.
- Follow `AGENTS.md`, use type hints, and run pytest and Ruff for Python changes.
