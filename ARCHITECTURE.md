# Twiggy Genie architecture

## System architecture

![Twiggy Genie system architecture](Twiggy_Genie_Architecture.png)

The diagram shows the prepared Railway deployment architecture. Railway deployment has not yet been verified. Orders are simulated and require explicit confirmation; totals above ₹2,000 require an additional approval.

## What runs today

The React page checks FastAPI liveness through Vite's development proxy. FastAPI serves identity, profile, evaluator and commerce requests with a SQLAlchemy session per request. The independent `GET /api/health` probe returns `{"status":"ok"}` even if the database has not been created. Use `alembic current` and the seed command to check the database separately.

Alembic owns schema changes. The seed command uses a short-lived SQLAlchemy session to synchronize catalog data. Neither action runs automatically on API startup. The migration, seed process and tests share one engine factory, including SQLite foreign-key enforcement on every connection.

```text
React (JSX) -> Vite /api proxy -> FastAPI health
                                   (no database needed)

HTTP clients -> app/api.py or app/commerce_api.py -> app/services/ -> SQLAlchemy

Alembic -> schema ────────────┐
                              v
JSON -> validated import -> SQLite <- isolated tests use their own temporary files
```

## Database design

| Table | Keys and important columns | Relationship and purpose |
| --- | --- | --- |
| users | id PK, email unique, password_hash | Owns a profile, a reusable cart and order history. Interactive accounts use Argon2id. |
| auth_sessions | token_digest PK, user_id FK, expires_at | Multiple logins per user. Indexes support per-user lookup and expiry cleanup. Deleting the owner cascades to sessions. |
| user_profiles | user_id PK/FK, address, city, lat/lng, diet, allergens, budget | At most one profile per user. Coordinates may both be absent while the address is incomplete. |
| restaurants | source id PK, city, cuisine, coordinates, rating, open_hours, is_open, price_band, name, description | One restaurant has many dishes. City and cuisine share a search index. |
| dishes | source id PK, restaurant_id FK, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating | Every dish has a restaurant. Display names may repeat. |
| carts | id PK, user_id unique FK, version, restrictions | One reusable cart. Request-specific limits last until it is emptied. |
| cart_items | (cart_id, dish_id) PK, quantity | One row per cart and dish. Both keys are foreign keys. |
| order_confirmations | id PK, (cart_id, user_id) FK, cart_version, token_digest unique, snapshot_digest, total, expires_at, consumed_at, extra_confirmed_at | A cart can have many previews. The composite key prevents mixing owners. |
| orders | id PK, user_id FK, restaurant_id FK, (confirmation_id, user_id) FK, confirmation_id unique, status, delivery_address, total, created_at, stage_seconds, status_changed_at, delivery_estimate | One order per preview at most. The preview must belong to the same user. |
| order_items | (order_id, dish_id) PK, dish_name, unit_price, quantity | A snapshot of purchased lines, linked to the order and original dish. |

The two redundant-looking unique pairs on carts and confirmations let SQLite and PostgreSQL enforce ownership with composite foreign keys. A user ID and cart ID can both be valid independently while belonging to different people. The paired constraint rejects that combination. For reads, the reusable `owned_cart` and `owned_order` queries include the authenticated owner in SQL. Another owner's resource and a nonexistent resource both return no result. Future handlers must pass the server-resolved user and reuse these checks.

Amounts use whole INR because the supplied prices are integers. If fractional charges become necessary, migrate every money field together to integer paise. Allergen arrays use SQLAlchemy JSON, which preserves the original lists on both database engines. Replace the whole list when editing a profile so SQLAlchemy sees the change. Evaluate a join table if filtering becomes expensive.

Each order is limited to one restaurant. Migration `0003` adds five nullable columns without rebuilding populated tables. Older carts start without additional limits. A legacy preview without a fingerprint cannot place an order. Existing orders without simulation settings use the configured timing and may lack a historical estimate. Downgrading removes these fields and their contents. Use SQLite 3.35 or later for native column drops.

## Identity and profile changes

1. The schema validates an email without a network lookup, trims it and case-folds the normalized address. The unique database index resolves simultaneous registrations. Passwords use Argon2id with library-managed salts. Login also verifies a dummy hash for missing users and returns the same failure as for a wrong password.
2. Signup and evaluation share one provisioning transaction. A flush assigns the user ID, then the transaction adds the bearer session before commit. Even a late failure rolls back the user, profile and cart. The evaluator creates a random address in the reserved `.invalid` domain and stores a disabled-login marker. It accepts no credentials and grants no elevated role.
3. A token contains 32 random bytes encoded for URLs. The issuer returns it once with `Cache-Control: no-store`. Only the SHA-256 digest reaches the session table. A fast digest is suitable for these high-entropy random tokens. Human passwords require a slow memory-hard hash. No signing secret is needed. The cost is a database lookup per protected request.
4. FastAPI resolves one bearer header into a user through the reusable authentication dependency. Digest and UTC expiry are checked together in SQL, avoiding Python timezone ambiguity with SQLite. Request schemas reject unknown fields. Response models allowlist safe values. Validation responses omit raw input and SQLAlchemy hides bound parameters in diagnostics.
5. A partial update uses only explicitly submitted fields. Changed delivery information clears stale coordinates unless replaced. The profile response labels exact and fallback locations separately. See the [city table and API examples](README.md#account-and-profile-rules). The database stores only user-provided coordinates.
6. Profile changes take the same cart lock as checkout, increment the owner's cart version and expire outstanding previews. Already consumed previews and other users' carts are untouched. Repeating an unchanged patch preserves the version. The response reports any newly incompatible lines without discarding them or blocking a safer profile.

Migration `0002` is additive and leaves revision `0001` untouched. The competition endpoint must remain accessible to hidden tests. Keep competition data separate, restrict public exposure and plan operational quotas and cleanup as described in the README.

## Data import and trust

1. Parse the supplied JSON as data. Verify v1 column sets, non-null values, exact ID sets and 25 dishes per restaurant. Tests compare all fields with CSV, including empty allergen lists.
2. Load existing records by primary key, insert missing records and update changed values. The small catalog fits in memory. One transaction covers both tables so a failed dish rolls back the restaurant changes too. No deletes or table resets occur. Run one seed process at a time.
3. Store descriptions verbatim with deferred ORM loading. Deferral avoids loading them during normal catalog reads. It does not sanitize text. Commerce response models allowlist fields and exclude descriptions. Treat all dataset strings as untrusted, including descriptions outside the eight known cases.
4. Keep SQLite for local development. To move to PostgreSQL, install the optional psycopg driver, configure `DATABASE_URL` with the `postgresql+psycopg` scheme, apply migrations to a fresh database and seed it. Moving live customer rows requires a separate data transfer and verification. No live PostgreSQL instance is assumed.

## Commerce services and simulation

The REST adapter in `commerce_api.py` authenticates the request, validates typed inputs, maps domain errors to HTTP and owns the transaction boundary. The commerce modules in `services/` have no FastAPI dependency. See the [REST contracts](README.md#commerce-api).

### MCP adapter

FastAPI serves the official MCP Python SDK's stateless Streamable HTTP transport at `/mcp` and manages its lifespan. The adapter validates the bearer token on every request, including tool discovery. It passes the resolved user ID to each operation and opens a dedicated SQLAlchemy session. The SDK validates the Host and Origin headers against configured allowlists.

The eight tools publish Pydantic input and output schemas. Each call reuses the REST commerce services and commits its transaction before reporting success. Failed operations roll back and return stable error codes. The catalog responses exclude descriptions, and tool inputs cannot supply identity, client prices or changes to the approval threshold. See the [MCP connection guide](README.md#mcp-over-streamable-http).

### Discovery and delivery

SQL restricts restaurants by profile city and the authoritative `is_open` flag. Hours are informational. Name and cuisine matching ignore case. The catalog service loads menus in a batch, applies dietary, allergen, price, spice and ETA filters before pagination, then breaks sorting ties by ID. With 500 dishes per city, this keeps a single policy implementation portable across SQLite and PostgreSQL. Larger catalogs would benefit from more SQL filtering and indexed allergen membership.

For restaurant and destination latitudes φ and longitudes λ in radians, calculate

```text
a = sin²(Δφ / 2) + cos(φ1) × cos(φ2) × sin²(Δλ / 2)
distance_km = 2 × 6371 × asin(√a)
travel_minutes = ceil(60 × distance_km / DELIVERY_SPEED_KMPH)
eta_minutes = max(line prep_minutes) + travel_minutes
```

The travel calculation uses unrounded great-circle distance. Display distance is rounded to two decimals. The simulation uses the provided coordinate pair or the [fixed city-centre table](README.md#account-and-profile-rules). Quantities prepare in parallel and share one trip. There is no external map, road routing, queue, traffic or geocoding. An absent address is labelled with supplied coordinates or the simulated city centre. A real delivery would require an exact address.

| Environment setting | Default | Meaning |
| --- | ---: | --- |
| DEFAULT_BUDGET_INR | 3000 | Profile fallback only when budget is null |
| DELIVERY_SPEED_KMPH | 25 | Positive whole km/h for travel |
| CONFIRMATION_TTL_SECONDS | 300 | Preview validity, maximum 3,600 seconds |
| ORDER_STAGE_SECONDS | 30 | Accelerated stage duration copied to new orders |

### Guardrails and cart consistency

| Diet | veg | egg | nonveg |
| --- | --- | --- | --- |
| nonveg | Yes | Yes | Yes |
| eggetarian | Yes | Yes | No |
| veg | Yes | No | No |
| jain | Only with jain_friendly | No | No |

These allowed sets are nested, so the stricter diet gives their intersection. Allergen exclusions combine by union across the profile and explicit requests. Any matching peanut, tree_nut, dairy, gluten, soy, egg or shellfish blocks the dish. Unknown labels fail input validation. Catalog declarations do not cover cross-contamination.

The cart stores explicit restrictions separately from the current profile. A lower budget or ETA cap wins. A later add, quantity change or replacement cannot relax a stored restriction. Search is read-only. An adapter must carry conversational constraints into the mutation input. The service builds candidate quantities, fetches all original dish IDs and current prices, rejects a second restaurant, checks every line and computes the full sum before changing any rows. Emptying the basket resets extra limits. If multiple lines become ineligible, clearing the cart is always available.

### Confirmation state machine

```text
Validated cart -> preview (owner, version, expiry, snapshot)
   total ≤ ₹2,000 -> eligible for placement after user confirmation
   total > ₹2,000 -> additional acknowledgement on same preview -> eligible
Eligible -> conditional claim + order snapshots + cart reset -> consumed
Any pending preview -> expired or invalid on timeout, cart/profile change
Any changed quote or policy violation -> placement blocked
```

The server generates 32 random bytes and persists only a SHA-256 token digest. A separate fingerprint covers the ordered item IDs, names, quantities, prices, totals, effective limits, delivery estimate, version and address. This detects offsetting price changes even when the total is unchanged. Reusing the preview operation for acknowledgement binds approval to the same user, version, ID and original expiry. It cannot authorize a sibling quote. Placement accepts no client prices or approval flag. Genie chat displays the quote and handles approval on a separate request.

An owner-scoped no-op cart UPDATE takes the write lock before profile, cart or quote data is read. SQLite serializes writers and PostgreSQL locks the matching row. PostgreSQL also requests shared locks for catalog data during validation. Placement rechecks policy, fingerprint, expiry and scope, conditionally claims one unused record, writes the order and immutable lines, clears the cart, advances its version and expires sibling previews in a single transaction. The unique confirmation foreign key is a final safeguard. Failures roll back even after a claim. SQLite write contention limits throughput. Live PostgreSQL concurrency has not been exercised.

### Tracking and cancellation

The persisted creation time and stage duration determine the current index by flooring elapsed UTC seconds divided by stage seconds, capped at four. The sequence is PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Only the first two stages may become CANCELLED. A cancelled or delivered order cannot move again. Tracking and listing persist newly reached stages with the calculated boundary timestamp. Cancellation checks elapsed time under a write lock even if nobody polled. A conditional status update prevents a stale poll from undoing cancellation.

There is no background worker. The database can show the last observed stage until the next poll. Elapsed time survives process restarts and configuration changes. A future SSE endpoint can poll the same tracking service using short-lived transactions. The simulation clock is independent of the customer-facing ETA.

## Genie chat

`POST /api/chat` authenticates with the existing bearer dependency. Genie connects to the configured `/mcp` URL through the official SDK and forwards the authenticated user's bearer token only to MCP. It discovers the commerce schemas, calls Groq's native function tools and validates each proposed call before dispatch. The loop allows at most five provider rounds. Text from a completed model round and authoritative commerce events are sent over SSE.

The process keeps up to 256 owner-scoped conversations with five turns of history each and serializes chat requests per user. Conversation restrictions tighten across turns and preview creation applies them in the existing locked cart transaction. The server holds MCP confirmation IDs in memory, exposes opaque approval handles to the authenticated client and executes checkout only from a separate approval request. High-value orders require a second handle and the existing MCP acknowledgement. Cart versioning and expiry still apply to changes made via REST or MCP.

## Target boundaries for later phases

```text
Genie web chat -> agent / Groq -> MCP client ─┐
External MCP assistant ──────────────────────> /mcp (Streamable HTTP)
                                               |
Commerce HTTP routes ─────────────────────────> shared Python services
                                               |
                                         SQLAlchemy / DB
```

REST and MCP share the same commerce services. The web chat consumes the Genie SSE API.

### Phase 7 deployment topology

For Railway, the Dockerfile's final stage copies the built frontend into the backend image. FastAPI mounts the frontend last, leaving API and MCP routes ahead of static files. The startup script requires a mounted `/data` volume, then migrates and seeds SQLite before starting one Uvicorn worker on Railway's `PORT`. It derives the public MCP host and HTTPS origin from `RAILWAY_PUBLIC_DOMAIN`, and connects the in-process Genie MCP client to loopback. Railway volumes are unavailable during pre-deploy; startup performs database setup after the volume is mounted. The Railway runtime uses root to access the root-owned volume. The same in-memory conversation and single-worker limitations apply. No rate limiter is configured, and a public deployment requires one. This path has not been deployed or verified on Railway.

The prepared Compose setup builds two images. Caddy terminates HTTPS and serves the built React application; `/api` and `/mcp` are forwarded without rewriting to one FastAPI process on the private Compose network. This keeps browser requests same-origin. Caddy streams `text/event-stream` responses and limits backend request bodies to 64 KB. It does not implement rate limits; an appropriate gateway or firewall policy is needed before exposing anonymous account creation and chat publicly.

The application binds port 8000 only inside the Compose network. Its internal Genie MCP client connects to `127.0.0.1:8000/mcp` using the caller's bearer token. The MCP SDK validates the exact external host and HTTPS origin, plus the loopback hosts required by that internal client. External MCP clients use the public HTTPS URL and must authenticate on every request. The reverse proxy preserves the public Host header.

`app_data` persists the SQLite file across container replacement. Migrations and the idempotent catalog import are explicit one-off commands, not startup side effects. Caddy's certificate and configuration directories use their own volumes. One app worker is required: conversation history, active requests and approval handles live in memory and disappear on restart. Horizontal replicas, network filesystems and multi-worker scaling are not supported by this deployment. Backups must use SQLite's online backup mechanism or a stopped database and be stored securely off-host.

The evaluator endpoint remains enabled, and the application has no provisioned public rate limiter. Groq credentials come from an ignored server-side environment file. No paid provider, external host, public TLS endpoint or database has been provisioned. The production-host HTTP integration test uses a mocked provider; the Compose file has been checked for syntax, but actual container startup, HTTPS, persistence across restart and proxy streaming require verification on a host with Docker.

## Suggested 20-minute walkthrough

- **0–4 min** — Show the original IDs, zero-spice discrepancy and injected description outliers. Explain why the import preserves them.
- **4–9 min** — Trace a user through cart, confirmation and order. Show the cross-user constraint test.
- **9–13 min** — Run migrations and seed twice. Show the rollback and price snapshot tests.
- **13–16 min** — Issue two evaluation tokens for identical profiles, compare their identities and change only one budget. Explain the owner-scoped queries.
- **16–20 min** — Explain the future shared service boundary, approval flow and evaluation plan. Distinguish implemented schema checks from pending runtime authorization.
