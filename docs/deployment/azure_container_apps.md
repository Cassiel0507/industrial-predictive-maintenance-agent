# Azure Container Apps deployment record

## Status and scope

The Docker image was deployed and ran on Azure Container Apps. Real Azure
end-to-end tests completed for normal and failure predictions. The resources
have not been deleted and are pending deactivation, according to the last
confirmed project status. This historical deployment and its test results remain
valid even if resources are later deactivated or removed.

Deployment date and revision: **Not recorded**.

## Deployment configuration

| Setting | Recorded value |
| --- | --- |
| Resource group | `rg-portfolio-demo` |
| Region | Germany West Central |
| Container App | `ca-industrial-maint-agent` |
| Managed environment | `managedEnvironment-rgportfoliodemo-a64d` |
| ACR name | `acrindustrialmaint01` |
| ACR login server | `acrindustrialmaint01.azurecr.io` |
| Image | `industrial-predictive-maintenance-agent:latest` |
| Image Index Digest | `sha256:4ba19dde4d72540113ff172c1d2950d28fc3e0a6173f937b921881664c433260` |
| Container port | `8000` |
| CPU | `1` |
| Memory | `2Gi` |
| Ingress | External HTTPS |
| Minimum / maximum replicas | `0` / `1` |
| ACR image-pull identity | Container Apps Managed Environment system-assigned identity (`system-environment`) |

The recorded digest is an image index digest; a platform-specific manifest
digest is **Not recorded**.

## Runtime configuration and secrets

The Managed Environment identity used for ACR image pulls is distinct from the
Container App's own `SystemAssigned` identity. The deployment uses API-key
authentication for Azure AI Search and Azure AI Foundry, not either identity.
`AZURE_AUTH_MODE` is `api_key`.

Non-secret environment variable names:

- `SOP_RETRIEVAL_BACKEND`
- `WORK_ORDER_LLM_BACKEND`
- `AZURE_AI_SEARCH_ENDPOINT`
- `AZURE_AI_SEARCH_INDEX_NAME`
- `AZURE_AI_FOUNDRY_ENDPOINT`
- `AZURE_AI_FOUNDRY_PROJECT_NAME`
- `AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT`
- `AZURE_AUTH_MODE`

The API keys are supplied through Container Apps secret references:

| Environment variable | Secret reference |
| --- | --- |
| `AZURE_AI_SEARCH_API_KEY` | `secretref:azure-ai-search-api-key` |
| `AZURE_AI_FOUNDRY_API_KEY` | `secretref:azure-ai-foundry-api-key` |

Secret values are not included. Other runtime values not listed above are
**Not recorded**.

## Verified behavior

- `GET /health` returned HTTP 200. This is a process health check, not a model
  or dependency readiness check.
- `POST /monitor` completed successfully for both normal and failure
  predictions. Their exact HTTP status codes are **Not recorded**.
- The normal branch did not call Search or Foundry. The failure branch used
  Azure AI Search hybrid retrieval and Azure AI Foundry to generate a structured
  maintenance work-order draft.

See the [cloud test record](../../reports/cloud/azure_e2e_test.md) for the
recorded results and evidence limitations. Model training is a separate offline
workflow; the container loads the existing model for inference. Snowflake + dbt
real integration has not yet been completed and is not part of this test record.
