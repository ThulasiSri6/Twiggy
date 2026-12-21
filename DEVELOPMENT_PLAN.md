# Delivery plan

## Phase 1 · Foundation

Keep this milestone limited to source analysis, the React/Vite status page, FastAPI liveness, database schema, migration, repeatable catalog seed, automated tests and documentation. The repository stays local. Phase 2 requires approval.

## Phase 2 · Identity and user isolation

1. Implement signup and login with a maintained password hashing library, normalized unique emails and expiring bearer tokens. Keep secrets outside source control.
2. Add authenticated profile read/update for city, address, optional coordinates, diet, allergens and budget. Validate exact supported values. Define how a missing address affects later ETA requests.
3. Derive ownership from the token in request dependencies. Scope all cart and order lookups to that user. Provision a reusable cart and test isolation with two users, expired credentials and bad inputs.
4. Add `POST /api/eval/token` for evaluation deployments. Accept a JSON profile with diet, allergens, city and budget, create a fresh isolated identity per call and return exactly `{"token":"..."}`. Test that identical profiles still get separate identities. Keep the endpoint disabled on public production deployments.

Exit when users can authenticate, update only their own profiles and obtain isolated evaluation sessions. No LLM is needed to verify these properties.

## Phase 3 · Commerce and deterministic guardrails

- Implement restaurant/dish search, menus and filters. Calculate ETA from prep time plus distance-based travel time. Define a reproducible address-to-coordinate strategy, including city-only evaluation profiles. Cover overnight hours and always reject closed restaurants.
- Add cart edits, quantity changes and replacements. Enforce diet, allergens, budget and restaurant consistency on the server. Invalidate prior previews on edits.
- Implement preview, explicit confirmation, extra approval above ₹2,000, atomic placement, tracking and cancellation. Simulate PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Test stale previews, replay, concurrent placement and changed prices.

## Phase 4 · MCP

Expose the official Python SDK's Streamable HTTP endpoint at `/mcp`. Require per-user bearer auth. Use typed input and output schemas for `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Route through the same commerce services. Verify with an actual MCP client and test malformed inputs, forged IDs and cross-user calls.

## Phase 5 · Genie

Connect Groq native tool calls to that MCP server. Implement the conversation UI, one clarifying question for ambiguous requests, multi-turn cart edits, visible previews and explicit approval. Keep token provenance and confirmation state outside model control. Test all eight known injection cases plus new variants. Consider SSE chat, readable traces, tracking and preference memory after the core flow works.

## Phase 6 · End-to-end evaluation

Run at least 25 of the 40 supplied intents through the complete stack. Prefer all 40, and report repeated templates separately from unique scenarios. Record dataset version, model, environment, scoring rules, latency, tool calls, token usage, dated pricing, cost, task success and constraint violations. Publish actual results and failure examples in the README. Resolve ambiguous expectations transparently without modifying fixtures. Consider voice, Hinglish, groups and time-based suggestions only after mandatory requirements pass.
