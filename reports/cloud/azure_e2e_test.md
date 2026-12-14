# Azure end-to-end test record

## Scope and evidence

These are the confirmed results of real Azure Container Apps end-to-end tests,
not mock or offline evaluation results. The deployed configuration is described
in the [deployment record](../../docs/deployment/azure_container_apps.md).

Test date, request IDs, duration, and raw HTTP response bodies: **Not recorded**.
The values below summarize the results supplied for this archive rather than
reproducing complete captured responses. The `POST /monitor` HTTP status codes
are **Not recorded**; `GET /health` returned HTTP 200.

## Normal prediction

The normal `POST /monitor` test completed successfully:

| Field | Recorded result |
| --- | --- |
| `label` | `0` |
| `positive_probability` | `0.009600772491412531` |
| `decision_threshold` | `0.4` |
| `work_order_generated` | `false` |
| `retrieval_evidence` | `null` |
| `work_order` | `null` |

The normal branch did not call Azure AI Search or Azure AI Foundry. The request
input is **Not recorded**.

## Failure prediction

The failure `POST /monitor` test completed successfully with the following
recorded input:

| Input | Value |
| --- | --- |
| `Type` | `L` |
| Air temperature | `298.9 K` |
| Process temperature | `309.1 K` |
| Rotational speed | `2861 rpm` |
| Torque | `4.6 Nm` |
| Tool wear | `143 min` |
| `temperature_difference_k` | `10.200000000000045` |
| `estimated_mechanical_power_w` | `1378.1748092277944` |

| Field | Recorded result |
| --- | --- |
| `label` | `1` |
| `positive_probability` | `0.99` |
| `decision_threshold` | `0.4` |
| `work_order_generated` | `true` |

## Azure AI Search evidence

Hybrid Search returned five chunks in the following order. All results came
from synthetic SOPs; fault codes are shown only where recorded.

| Rank | Chunk | Title | Section | Score | Fault code |
| --- | --- | --- | --- | --- | --- |
| 1 | `SOP-003-C0002` | Rotational Speed Instability | Purpose and Scope | `0.030017919838428497` | `ERR-305` |
| 2 | `SOP-001-C0002` | Spindle Overheating | Purpose and Scope | `0.029709506779909134` | `ERR-101` |
| 3 | `SOP-004-C0002` | Excessive Torque | Purpose and Scope | `0.029487181454896927` | `ERR-306` |
| 4 | `SOP-001-C0003` | Spindle Overheating | Symptoms and Detection | `0.028588563203811646` | Not recorded |
| 5 | `SOP-004-C0003` | Excessive Torque | Symptoms and Detection | `0.024644946679472923` | Not recorded |

The complete chunk text is **Not recorded**.

## Azure AI Foundry work-order draft

The recorded structured result had `status = draft`, three possible causes
marked `unverified` with evidence references respectively to `SOP-003-C0002`,
`SOP-001-C0002`, and `SOP-004-C0002`. Its one inspection step referenced
`SOP-003-C0002`, and corrective actions were empty. Its evidence references
corresponded to retrieved results, and
`human_approval_required = true`. Its limitations stated that a single sensor
observation is insufficient to confirm a root cause. The full work-order text
is **Not recorded**.

## Interpretation and limitations

- A model prediction does not confirm a physical fault or root cause.
- A single RPM reading does not establish rotational speed instability.
- AI4I temperature readings do not confirm actual spindle temperature or
  bearing damage.
- Single-point torque and RPM readings do not establish a sustained mechanical
  load problem.
- Retrieved evidence and valid references do not automatically prove that a
  diagnosis or recommendation is semantically correct or safe.
- The work order is a draft and requires human review and approval.
- The SOPs are synthetic project documents, not official Siemens documentation.
- AI4I is a synthetic benchmark; these tests do not establish industrial
  production performance.
