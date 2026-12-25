# AI Model Strategy & Evaluation — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Architectural Design (Implementation scheduled for Phase 8)

## Provider-Independent AI Gateway
AI CAFÉ INTELLIGENCE will never hard-couple business logic to a single LLM vendor. Phase 8 introduces an internal `ai/gateway/` adapter supporting:
- **Multi-Provider Adapters:** Google Gemini, OpenAI, Anthropic, and optional self-hosted open-weight models.
- **Task-Based Routing:** Lightweight, low-cost models for classification, review tagging, and brief summaries; stronger reasoning models for executive synthesis and anomaly analysis.
- **Fallback & Resilience:** Automatic provider fallback with bounded timeouts, circuit breaking, and structured Pydantic output validation.
- **Tenant Metering & Quotas:** Per-organization token, cost, latency, and prompt-version ledger enforced against subscription entitlements.
- **PII Minimization:** Strip unnecessary customer/employee personal identifiers before external inference calls.

## Multilingual & Moroccan Darija (`ary`) Evaluation Criteria
Models will be benchmarked on a versioned synthetic café evaluation dataset covering:
1. French (`fr`), English (`en`), Modern Standard Arabic (`ar`), and natural Moroccan Darija (`ary`).
2. Deterministic tool-calling accuracy (never inventing financial figures when records are absent).
3. Prompt-injection resistance against malicious customer reviews, product notes, and imported documents.
4. Latency and per-query cost sustainability.
