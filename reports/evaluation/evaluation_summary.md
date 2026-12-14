# Offline Evaluation Summary

Evaluation dataset: `data/evaluation/sop_relevance.json` (20 manually curated cases).

Twenty manually curated document-level relevance judgments grounded in the ten fictional SOPs under documents/sop/. The corpus and its project-specific ERR-* codes are synthetic; judgments are not industrial ground truth, do not assert AI4I failure labels as causes, and must not be used as real maintenance instructions.

## Executed and pending categories

- **ML evaluation:** UNAVAILABLE. Source: `reports/ml/model_metadata.json`. No training or metric recomputation was performed.
- **SOP retrieval quality:** NOT EVALUATED. Recall@1/3/5 are implemented as document-level utilities, but the local mock does not provide meaningful rankings.
- **Work-order checks:** OFFLINE CONTRACT CHECK EXECUTED against a deterministic fixture; real LLM quality is NOT EVALUATED.
- **End-to-end behavior:** MOCKED PIPELINE CONTRACT CHECKS EXECUTED (7 scenarios); this is not model-quality measurement.

## Work-order fixture checks

- Structured output valid: `True`
- Required fields present: `True`
- Draft remains unapproved: `True`
- Evidence available: `False`
- Expected evidence topics: `None` (not evaluated without retrieved chunks).
- Manual content review: PENDING.

## ML result availability

Task 3.2 model_metadata.json was not found. No model was retrained and no missing metric was estimated.

## Service boundary

Azure AI Search, Azure AI Foundry/LLM, Snowflake, and external network services were not called. Synthetic SOP relevance judgments are not industrial ground truth; this report does not establish real retrieval quality, real LLM quality, or industrial performance.
