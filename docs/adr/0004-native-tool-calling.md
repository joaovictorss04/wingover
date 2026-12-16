# ADR-0004: Native tool calling with validated JSON-schema arguments

Status: accepted (2026-12-16)

## Context
Freefall streams a line-oriented command grammar ("click X Y", "press #N") parsed as the model writes, which helps
latency and small local models. Most providers now support streaming tool calls natively.

## Decision
Wingover uses provider-native tool calling with pydantic-validated arguments, one registry for all providers and for
the realtime session. A line-grammar adapter for small local models is a future option behind the same executor.

## Consequences
+ Strict validation, per-tool risk metadata, uniform approvals and history.
- Slightly higher latency than incremental line dispatch; tools are executed when each call completes.
