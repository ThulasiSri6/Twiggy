# Delivery plan

## Phase 1 · Foundation · Complete

The local checkpoint `e46829c` includes the React/Vite status page, FastAPI liveness, initial migration, repeatable catalog seed, tests and documentation. The repository remains local.

## Phase 2 · Identity and user isolation · Complete

1. Signup and login use normalized email, Argon2id and opaque expiring bearer sessions introduced by migration `0002`.
2. Authenticated profiles validate city, coordinates, diet, allergens and budget. A labelled city-centre fallback covers city-only requests. Changed profiles invalidate pending previews.
3. Registration creates a profile, cart and session atomically. Owner-scoped cart and order lookups are tested independently of future commerce endpoints.
4. `POST /api/eval/token` accepts a profile without credentials and returns exactly `{"token":"..."}`. All 40 supplied profiles passed the provisioning check. Keep the endpoint enabled in the competition deployment.

The full test suite passed. Phase 3 requires approval. No commerce routes, MCP server, agent or authentication UI have been added.

## Phase 3 · Commerce and deterministic guardrails

- Implement restaurant/dish search, menus and filters. Calculate ETA from prep time plus distance-based travel time using exact coordinates or the existing labelled city-centre fallback. Cover overnight hours and always reject closed restaurants.
- Add cart edits, quantity changes and replacements. Enforce diet, allergens, budget and restaurant consistency on the server. Invalidate prior previews on edits.
- Implement preview, explicit confirmation, extra approval above ₹2,000, atomic placement, tracking and cancellation. Simulate PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Test stale previews, replay, concurrent placement and changed prices.

## Phase 4 · MCP

Expose the official Python SDK's Streamable HTTP endpoint at `/mcp`. Require per-user bearer auth. Use typed input and output schemas for `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Route through the same commerce services. Verify with an actual MCP client and test malformed inputs, forged IDs and cross-user calls.

## Phase 5 · Genie

Connect Groq native tool calls to that MCP server. Implement the conversation UI, one clarifying question for ambiguous requests, multi-turn cart edits, visible previews and explicit approval. Keep token provenance and confirmation state outside model control. Test all eight known injection cases plus new variants. Consider SSE chat, readable traces, tracking and preference memory after the core flow works.

## Phase 6 · End-to-end evaluation

Run at least 25 of the 40 supplied intents through the complete stack. Prefer all 40, and report repeated templates separately from unique scenarios. Record dataset version, model, environment, scoring rules, latency, tool calls, token usage, dated pricing, cost, task success and constraint violations. Publish actual results and failure examples in the README. Resolve ambiguous expectations transparently without modifying fixtures. Consider voice, Hinglish, groups and time-based suggestions only after mandatory requirements pass.
