# Synthetic Industrial SOP Demonstration Corpus

## Important notice

This directory contains ten fictional documents written solely as demonstration
content for a portfolio project and a future retrieval-augmented generation
(RAG) exercise. They are **not authoritative procedures** and must not be used to
operate, diagnose, service, or repair real equipment. They do not originate from
Siemens or any other real manufacturer or industrial organization. The fault
codes `ERR-101`, `ERR-204`, `ERR-305`, `ERR-306`, `ERR-410`, `ERR-601`, `ERR-701`,
`ERR-402`, `ERR-503`, and `ERR-900` are unique, project-specific simulated
retrieval labels, not actual manufacturer codes or industry standards.

Real maintenance must use the applicable equipment manufacturer's approved
documentation, site safety procedures, risk assessments, and qualified
personnel. These documents intentionally avoid universal operating limits and
repair instructions. Any illustrative sensor relationship is an investigation
clue, not proof of a root cause or a guaranteed corrective action.

## Catalogue

| Document | Title | Simulated code | Primary retrieval topics |
| --- | --- | --- | --- |
| [SOP-001](SOP-001-spindle-overheating.md) | Spindle Overheating | `ERR-101` | Temperature trends, bearings, cooling, lubrication |
| [SOP-002](SOP-002-abnormal-vibration.md) | Abnormal Vibration | `ERR-204` | Imbalance, alignment, bearings, vibration trends |
| [SOP-003](SOP-003-rotational-speed-instability.md) | Rotational Speed Instability | `ERR-305` | RPM fluctuation, drive feedback, encoder signals |
| [SOP-004](SOP-004-excessive-torque.md) | Excessive Torque | `ERR-306` | Mechanical load, resistance, torque and estimated power |
| [SOP-005](SOP-005-tool-wear-and-replacement.md) | Tool Wear and Replacement | `ERR-410` | Tool condition, quality, replacement records |
| [SOP-006](SOP-006-hydraulic-system-pressure.md) | Hydraulic System Pressure | `ERR-601` | Pressure instability, leakage, pumps and valves |
| [SOP-007](SOP-007-cooling-system-failure.md) | Cooling System Failure | `ERR-701` | Coolant flow, heat exchangers, filters, thermal alarms |
| [SOP-008](SOP-008-motor-and-drive-faults.md) | Motor and Drive Faults | `ERR-402` | Motor and drive alarms, current, safe isolation |
| [SOP-009](SOP-009-sensor-and-signal-faults.md) | Sensor and Signal Faults | `ERR-503` | Missing, stale, noisy, or implausible measurements |
| [SOP-010](SOP-010-general-machine-failure-diagnosis.md) | General Machine Failure Diagnosis | `ERR-900` | Multi-symptom triage, evidence quality, escalation |

Every SOP uses the same YAML frontmatter keys and a consistent section structure:
purpose and scope; symptoms and detection; possible causes; troubleshooting
procedure; recommended corrective actions; escalation conditions; verification
after maintenance; and related documents. Each record has `synthetic: true`,
English language metadata, one unique simulated code, and retrieval-oriented
keywords. The general diagnostic SOP is an entry point and links to the
specialized documents; it does not replace them.

## AI4I 2020 relationship and limitations

The corpus is not derived from official AI4I maintenance procedures. AI4I 2020
contains point-wise fields for product type, air temperature, process
temperature, rotational speed, torque, and tool wear, along with `Machine
failure` and the TWF, HDF, PWF, OSF, and RNF labels. The dataset does not provide
genuine machine histories or timestamps, and it does not contain vibration,
hydraulic pressure, coolant-flow, motor-current, or raw sensor-signal-quality
channels. The SOPs mention such measurements only as possible instrumentation
on generic industrial equipment, not as AI4I fields.

AI4I labels are outcomes, not proof of any diagnosis in these fictional
documents. Keep them separate from the simulated `ERR-*` codes. Treat
measurements as evidence to assess in context; a reading or correlation alone
does not establish a failure mechanism.

## Intended future RAG use

In a later project stage, these Markdown files can serve as a small, controlled
corpus for testing document discovery and evidence-grounded answers. A future
pipeline may parse the frontmatter as document metadata, preserve each headed
section as a semantic unit where practical, and include document ID, title,
revision, and synthetic status with each retrieved passage. The related-document
links can support follow-up retrieval, while the general triage SOP provides a
broad entry point for questions with multiple symptoms.

Retrieval results must retain the synthetic-content warning and must not be
presented as real work authorization. An agent should distinguish a retrieved
possibility from an observed fact, cite which document supports a suggestion, and
defer all real operating and repair decisions to qualified people and approved
site documentation. This directory contains source Markdown only: it includes
no PDFs, embeddings, vector indexes, chunking implementation, cloud search
configuration, or service credentials.
