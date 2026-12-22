# Delivery plan

## Phase 1 · Foundation · Complete

The local checkpoint `e46829c` includes the React/Vite status page, FastAPI liveness, initial migration, repeatable catalog seed, tests and documentation. The repository remains local.

## Phase 2 · Identity and user isolation · Complete

1. Signup and login use normalized email, Argon2id and opaque expiring bearer sessions introduced by migration `0002`.
2. Authenticated profiles validate city, coordinates, diet, allergens and budget. A labelled city-centre fallback covers city-only requests. Changed profiles invalidate pending previews.
3. Registration creates a profile, cart and session atomically. Owner-scoped cart and order lookups are tested independently of future commerce endpoints.
4. `POST /api/eval/token` accepts a profile without credentials and returns exactly `{"token":"..."}`. All 40 supplied profiles passed the provisioning check. Keep the endpoint enabled in the competition deployment.

The pre-commerce checkpoint is `b7ae46a`. All 51 tests passed before Phase 3 edits.

## Phase 3 · Commerce and deterministic guardrails · Complete

- Four catalog routes, five cart routes and five order routes share authenticated commerce services. Restaurant availability follows the dataset flag. Delivery combines parallel preparation with rounded-up Haversine travel time.
- Migration `0003` retains cart limits, quote fingerprints and timing data. Every edit checks the entire candidate cart. A new profile can block existing lines and invalidate previews without deleting the cart.
- Placement requires an unexpired preview. Totals above ₹2,000 also require an acknowledgement via the preview operation. The simulated lifecycle survives restarts and allows cancellation in the first two stages.
- All 85 tests passed. A separate live smoke test covered high-value acknowledgement, replay rejection and process restart. See [API contracts and results](README.md#commerce-api) and [policy, ETA and state machines](ARCHITECTURE.md#commerce-services-and-simulation). M6 is still pending.

Stop here until Phase 4 is approved. No MCP, Groq, SSE or full conversational UI has been added.

## Phase 4 · MCP

Expose the official Python SDK's Streamable HTTP endpoint at `/mcp`. Require per-user bearer auth. Use typed input and output schemas for `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Route through the same commerce services. Verify with an actual MCP client and test malformed inputs, forged IDs and cross-user calls.

## Phase 5 · Genie

Connect Groq native tool calls to that MCP server. Implement the conversation UI, one clarifying question for ambiguous requests, multi-turn cart edits, visible previews and explicit approval. Keep token provenance and confirmation state outside model control. Test all eight known injection cases plus new variants. Consider SSE chat, readable traces, tracking and preference memory after the core flow works.

## Phase 6 · End-to-end evaluation

Run at least 25 of the 40 supplied intents through the complete stack. Prefer all 40, and report repeated templates separately from unique scenarios. Record dataset version, model, environment, scoring rules, latency, tool calls, token usage, dated pricing, cost, task success and constraint violations. Publish actual results and failure examples in the README. Resolve ambiguous expectations transparently without modifying fixtures. Consider voice, Hinglish, groups and time-based suggestions only after mandatory requirements pass.
