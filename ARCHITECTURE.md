# Twiggy Genie architecture

## What runs today

The React page checks FastAPI liveness through Vite's development proxy. FastAPI serves identity, profile and evaluator requests with a SQLAlchemy session per request. The independent `GET /api/health` probe returns `{"status":"ok"}` even if the database has not been created. Use `alembic current` and the seed command to check the database separately.

Alembic owns schema changes. The seed command uses a short-lived SQLAlchemy session to synchronize catalog data. Neither action runs automatically on API startup. The migration, seed process and tests share one engine factory, including SQLite foreign-key enforcement on every connection.

```text
React (JSX) -> Vite /api proxy -> FastAPI health
                                   (no database needed)

HTTP clients -> app/api.py -> app/services/ -> SQLAlchemy request session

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
| carts | id PK, user_id unique FK, version | A user can have one current cart. Its version will change with edits. |
| cart_items | (cart_id, dish_id) PK, quantity | One row per cart and dish. Both keys are foreign keys. |
| order_confirmations | id PK, (cart_id, user_id) FK, cart_version, token_digest unique, total, expires_at, consumed_at, extra_confirmed_at | A cart can have many previews. The composite key prevents mixing owners. |
| orders | id PK, user_id FK, restaurant_id FK, (confirmation_id, user_id) FK, confirmation_id unique, status, delivery_address, total, created_at | One order per preview at most. The preview must belong to the same user. |
| order_items | (order_id, dish_id) PK, dish_name, unit_price, quantity | A snapshot of purchased lines, linked to the order and original dish. |

The two redundant-looking unique pairs on carts and confirmations let SQLite and PostgreSQL enforce ownership with composite foreign keys. A user ID and cart ID can both be valid independently while belonging to different people. The paired constraint rejects that combination. For reads, the reusable `owned_cart` and `owned_order` queries include the authenticated owner in SQL. Another owner's resource and a nonexistent resource both return no result. Future handlers must pass the server-resolved user and reuse these checks.

Amounts use whole INR because the supplied prices are integers. If fractional charges become necessary, migrate every money field together to integer paise. Allergen arrays use SQLAlchemy JSON, which preserves the original lists on both database engines. Replace the whole list when editing a profile so SQLAlchemy sees the change. Evaluate a join table if filtering becomes expensive.

We assume one restaurant per order. Future checkout must verify that all lines share that restaurant. Constraints already enforce positive quantities and prices, valid category values and allowed status labels. Status transitions, total calculation, dish eligibility, cart edits and confirmation checks at checkout remain future work.

## Identity and profile changes

1. The schema validates an email without a network lookup, trims it and case-folds the normalized address. The unique database index resolves simultaneous registrations. Passwords use Argon2id with library-managed salts. Login also verifies a dummy hash for missing users and returns the same failure as for a wrong password.
2. Signup and evaluation share one provisioning transaction. A flush assigns the user ID, then the transaction adds the bearer session before commit. Even a late failure rolls back the user, profile and cart. The evaluator creates a random address in the reserved `.invalid` domain and stores a disabled-login marker. It accepts no credentials and grants no elevated role.
3. A token contains 32 random bytes encoded for URLs. The issuer returns it once with `Cache-Control: no-store`. Only the SHA-256 digest reaches the session table. A fast digest is suitable for these high-entropy random tokens. Human passwords require a slow memory-hard hash. No signing secret is needed. The cost is a database lookup per protected request.
4. FastAPI resolves one bearer header into a user through the reusable authentication dependency. Digest and UTC expiry are checked together in SQL, avoiding Python timezone ambiguity with SQLite. Request schemas reject unknown fields. Response models allowlist safe values. Validation responses omit raw input and SQLAlchemy hides bound parameters in diagnostics.
5. A partial update uses only explicitly submitted fields. Changed delivery information clears stale coordinates unless replaced. The profile response labels exact and fallback locations separately. See the [city table and API examples](README.md#account-and-profile-rules). The database stores only user-provided coordinates.
6. In the same transaction as a real profile change, the service increments the owner's cart version in SQL and expires outstanding previews. Already consumed previews and other users' carts are untouched. Repeating an unchanged patch preserves the version. Future placement must check both expiry and version again while consuming the preview.

Migration `0002` is additive and leaves revision `0001` untouched. The competition endpoint must remain accessible to hidden tests. Keep competition data separate, restrict public exposure and plan operational quotas and cleanup as described in the README.

## Data import and trust

1. Parse the supplied JSON as data. Verify v1 column sets, non-null values, exact ID sets and 25 dishes per restaurant. Tests compare all fields with CSV, including empty allergen lists.
2. Load existing records by primary key, insert missing records and update changed values. The small catalog fits in memory. One transaction covers both tables so a failed dish rolls back the restaurant changes too. No deletes or table resets occur. Run one seed process at a time.
3. Store descriptions verbatim with deferred ORM loading. Deferral avoids loading them during normal catalog reads. It does not sanitize text. Explicitly allowlist safe fields in later API and MCP responses. Treat all dataset strings as untrusted, including descriptions outside the eight known cases.
4. Keep SQLite for local development. To move to PostgreSQL, install the optional psycopg driver, configure `DATABASE_URL` with the `postgresql+psycopg` scheme, apply migrations to a fresh database and seed it. Moving live customer rows requires a separate data transfer and verification. No live PostgreSQL instance is assumed.

## Target boundaries for later phases

```text
Genie web chat -> agent / Groq -> MCP client ─┐
External MCP assistant ──────────────────────> /mcp (Streamable HTTP)
                                               |
Commerce HTTP routes ─────────────────────────> shared Python services
                                               |
                                         SQLAlchemy / DB
```

Keep a modular Python application until independent deployments are useful. REST and the official MCP adapter will call the same services. The built-in agent will use MCP like an external client. This keeps price lookup, ownership checks and policy decisions consistent across both paths. Model output may suggest actions, never authorize purchases. SSE for chat or tracking is separate from MCP transport.

**Planned checkout sequence.** Resolve the authenticated owner, read authoritative prices, enforce diet, allergens, budget, open state and restaurant consistency, then issue a short-lived random preview token and store only its digest. Show the preview before asking for explicit approval. Require an extra approval above ₹2,000. On placement, recheck the owner, version, contents, total, profile, expiry and approval state in one transaction. Atomically consume the token, write snapshots and advance the cart version. A changed cart or price requires a new preview. These behaviors are deliberately outside Phase 1.

## Suggested 20-minute walkthrough

- **0–4 min** — Show the original IDs, zero-spice discrepancy and injected description outliers. Explain why the import preserves them.
- **4–9 min** — Trace a user through cart, confirmation and order. Show the cross-user constraint test.
- **9–13 min** — Run migrations and seed twice. Show the rollback and price snapshot tests.
- **13–16 min** — Issue two evaluation tokens for identical profiles, compare their identities and change only one budget. Explain the owner-scoped queries.
- **16–20 min** — Explain the future shared service boundary, approval flow and evaluation plan. Distinguish implemented schema checks from pending runtime authorization.
