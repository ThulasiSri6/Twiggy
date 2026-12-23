# Twiggy Genie

AccioJob India AI Open · Round 2 · AI Engineer (Build)

**Phase 4 exposes simulated commerce through MCP and REST.** FastAPI supports authenticated search, cart edits, previews, order placement, tracking and cancellation. The existing React/JSX page checks API connectivity.

See [architecture and walkthrough](ARCHITECTURE.md) for schema decisions and [development plan](DEVELOPMENT_PLAN.md) for the next milestones.

## Run locally on Windows

Use PowerShell from the repository root. The local setup uses Python 3.14 and Node 24. No API key is needed. Keep the supplied dataset directory in its current location. The optional root `.env` overrides the SQLite default through `DATABASE_URL`. Environment variables take precedence. Use an absolute SQLite URL if running from different working directories.

**First setup and backend**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Set-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m scripts.seed
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

For subsequent starts, run the Uvicorn command from `backend`. Run migrations after schema changes. Repeating the seed command restores changed catalog fields from the source and leaves user data intact. The default database is `backend/twiggy.db`, ignored by Git.

**Frontend in a second terminal at the repository root**

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open [the React page](http://localhost:5173) or the URL printed by Vite. The page requests `/api/health` through Vite's development proxy to port 8000. The page can retry after an API restart. A production host will need equivalent routing. [FastAPI documentation](http://127.0.0.1:8000/docs) lets you try all 21 operations. Paste only the raw token into Swagger's Authorize dialog.

**Verification from a separate root terminal**

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
Set-Location backend
..\.venv\Scripts\python.exe -m alembic current
..\.venv\Scripts\python.exe -m alembic check
..\.venv\Scripts\python.exe -m scripts.seed
```

Tests use temporary SQLite files and apply the actual migration. The database is never rebuilt by the web process. For a future schema change, edit the models, run `python -m alembic revision --autogenerate -m "describe change"` from `backend` using the virtual environment, review the revision and test it before upgrading.

## Authentication and profiles

For an existing Phase 1 checkout, install the updated `requirements-dev.txt` and run `alembic upgrade head` from `backend` with the virtual environment as shown above. Revision `0002` adds only `auth_sessions`. Keep the existing database. There is no need to reimport the catalog. Downgrading to `0001` drops the session table and ends every session.

Send JSON bodies. Protected routes take exactly one `Authorization: Bearer <token>` header. Always use HTTPS off localhost. Keep the token in memory and out of URLs, source control and logs. The example values in angle brackets stand for runtime values.

| Method and path | Example request body | Successful response |
| --- | --- | --- |
| POST /api/auth/signup | `{"email":"riya@example.com","password":"<private passphrase>","profile":{"city":"Pune","diet":"jain"}}` | 201 `{"token":"<token>"}` |
| POST /api/auth/login | `{"email":"riya@example.com","password":"<private passphrase>"}` | 200 `{"token":"<new token>"}` |
| GET /api/auth/me | Bearer header | 200 `{"id":1,"email":"riya@example.com"}` |
| GET /api/profile | Bearer header | 200 with the caller's profile |
| PATCH /api/profile | `{"allergens":["Peanuts","tree nuts"],"budget":500}` and bearer header | 200 with the updated profile and `cart_violations` |
| POST /api/eval/token | `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}` | 200 `{"token":"<token>"}` |
| GET /api/health | None | 200 `{"status":"ok"}` |

For the Pune example, the profile after the patch is

```json
{
  "address": null, "city": "Pune", "lat": null, "lng": null,
  "diet": "jain", "allergens": ["peanut", "tree_nut"], "budget": 500,
  "delivery_coordinates": {"lat": 18.5204, "lng": 73.8567, "source": "city_centre"}
}
```

**Run an isolated evaluator example in PowerShell** with the backend running. Each invocation creates another account in the configured database.

```powershell
$base = "http://127.0.0.1:8000/api"
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$issued = Invoke-RestMethod "$base/eval/token" -Method Post -ContentType "application/json" -Body $body
$headers = @{ Authorization = "Bearer $($issued.token)" }
Invoke-RestMethod "$base/auth/me" -Headers $headers
Invoke-RestMethod "$base/profile" -Headers $headers
Invoke-RestMethod "$base/profile" -Headers $headers -Method Patch -ContentType "application/json" -Body '{"budget":450}'
Remove-Variable issued, headers
```

### Account and profile rules

- Signup takes a validated case-insensitive email, a 12–256 character nonblank password and an optional nested `profile`. Email syntax is checked without contacting mail servers. Login issues a separate token. The server stores Argon2id password hashes and only the SHA-256 digest of each 32-byte random token. Tokens expire after 1,440 minutes by default. Set `SESSION_TTL_MINUTES` before startup to change the lifetime of new sessions.
- Missing, invalid or expired credentials return 401. Duplicate signup returns 409. Invalid fields and unknown allergens return 422. Validation errors omit submitted values. Access to the caller's identity comes exclusively from the bearer token.
- Omitted profile fields default to Bengaluru, `veg`, an empty allergen list and no address, exact coordinates or budget. A supplied budget must be a positive whole number of rupees within the signed 32-bit range. Supported diets are `veg`, `nonveg`, `jain` and `eggetarian`.
- The seven allergen codes appear in the dataset audit below. Matching ignores case, converts spaces and hyphens to underscores and removes duplicates. Aliases include peanuts, groundnut(s), tree nuts, treenut(s), milk, eggs, soya, soybean and shell fish. Ambiguous terms such as "nuts" fail validation. The entire update fails if any label is unknown.
- PATCH changes only supplied fields. Send `null` for a cleared budget or address and `[]` for cleared allergens. Provide `lat` and `lng` together or clear both with `null`. Latitude must be within ±90 and longitude within ±180. Changing city or address without a new pair clears stale coordinates. A changed profile advances the owner's cart version and expires their unused active previews in the same transaction.
- The response keeps raw coordinates separate from the read-only `delivery_coordinates` field. Exact coordinates take precedence with source `provided`. Otherwise the following fixed simulation centres give deterministic results across machines. They are approximations, unsuitable as a street address.

| Supported city | Latitude | Longitude |
| --- | ---: | ---: |
| Bengaluru | 12.9716 | 77.5946 |
| Mumbai | 19.0760 | 72.8777 |
| Delhi | 28.6139 | 77.2090 |
| Hyderabad | 17.3850 | 78.4867 |
| Chennai | 13.0827 | 80.2707 |
| Pune | 18.5204 | 73.8567 |

### Competition endpoint and deployment limits

`POST /api/eval/token` is intentionally enabled without a secret or an existing account. Send the profile object directly. Every call creates an independent user with password login disabled, an empty cart, a profile and an ordinary expiring bearer session. Keep the route available to the competition evaluator. It permits anonymous database writes. Isolate competition data, limit request size and rate at the gateway, monitor account growth and schedule cleanup of stale evaluation users and expired sessions. For a separate public deployment, exclude this route at the gateway. These operational controls, logout, password recovery and email ownership verification are outside this milestone.

## MCP over Streamable HTTP

Connect to `http://127.0.0.1:8000/mcp` using Streamable HTTP. Send `Authorization: Bearer <token>` with each request. Tokens from `POST /api/eval/token`, signup and login all work. Configure `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` for the deployed HTTPS endpoint.

The server advertises typed schemas for `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Use `add_to_cart` with `action: "set"` and `quantity` to set a line's quantity. Use `action: "replace"` with `dish_id` and `replace_with` for an atomic swap. A swap keeps the original quantity unless you supply a new one.

Show the preview and obtain explicit approval before calling `place_order` with its confirmation ID. Above ₹2,000, separately obtain additional approval and acknowledge it with `preview_order` using the same ID and `acknowledge_high_value: true`. See the [checkout rules](#cart-and-checkout-rules).

With the server running, use the [MCP Inspector CLI](https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md) to check discovery. Set `$token` from a fresh session for the test.

```powershell
npx.cmd @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --method tools/list --header "Authorization: Bearer $token"
```

## Commerce API

For an existing Phase 2 database, run `..\.venv\Scripts\python.exe -m alembic upgrade head` from `backend`. Revision `0003` adds columns to the existing ten-table schema. No reimport or new dependencies are required. The following operations require the same bearer header as the profile API. All amounts are whole INR. All orders are simulated.

| Method and route | Request and successful response |
| --- | --- |
| GET /api/restaurants | Filtered page of restaurants with matching dish counts, minimum prices and fastest delivery |
| GET /api/restaurants/{restaurant_id} | City-scoped restaurant details and availability. Descriptions are excluded |
| GET /api/restaurants/{restaurant_id}/menu | Filtered dish page for an open restaurant |
| GET /api/dishes | Filtered dish page including original IDs, diet, allergens, spice, rating, price and delivery |
| GET /api/cart | Current version, restaurant, lines, total, effective limits, delivery and violations |
| POST /api/cart/items | `{"dish_id":"D0001","quantity":1,"budget":500,"allergens":["peanut"]}` adds units and returns the cart |
| PATCH /api/cart/items/{dish_id} | `{"quantity":2}` sets units. `{"replace_with":"D0004","quantity":1}` swaps a line atomically |
| DELETE /api/cart/items/{dish_id} | Remove one line and return the resulting cart |
| DELETE /api/cart | Clear the basket and its additional restrictions |
| POST /api/orders/preview | Empty body or `{}` returns a quote. An acknowledgement body approves the original high-value quote |
| POST /api/orders | `{"confirmation_id":"<original ID>"}` returns 201 with the simulated order |
| GET /api/orders | Owner's order page, newest ID first, with updated statuses |
| GET /api/orders/{order_id} | Owner's order, purchased item snapshots, delivery estimate, creation and status timestamps |
| POST /api/orders/{order_id}/cancel | No body. Returns the cancelled order only during PLACED or ACCEPTED |

### Discovery

Restaurant lists, menus and dish search accept `restaurant_name`, `dish_name`, `cuisine` (case-insensitive substrings), `city` (must match the profile), `diet`, repeated `allergens`, `max_price`, `min_rating`, `min_spice`, `max_spice`, `max_eta` in minutes and `is_open`. Ranges are inclusive. Rating refers to the listed entity. For restaurants, dish filters must match at least one eligible menu entry. Availability follows the dataset flag even across midnight. The default is open only. Use `is_open=false` on the restaurant list for informational closed listings. Closed venues never return orderable dishes.

Pages return `items`, `total`, `offset` and `limit`. The default limit is 25, maximum 100. Offset starts at zero. Catalog sorting uses `sort=rating` (descending), `price`, `eta` or `name` (ascending), then original ID. Restaurant price and ETA sorting use their minimum matching price and fastest matching dish respectively.

```http
GET /api/dishes?min_spice=4&max_price=299&max_eta=30&allergens=peanut&sort=eta
Authorization: Bearer <token>
```

The API uses Haversine distance and rounds the travel time up to whole minutes. Multiple dishes prepare in parallel. The slowest preparation plus one trip determines the cart ETA. At 25 km/h, D0001 from R001 to the Bengaluru fallback is 8.12 km, 10 minutes of preparation and 20 minutes of travel, or 30 minutes total.

### Cart and checkout rules

| Profile diet | Eligible categories |
| --- | --- |
| veg | veg |
| nonveg | veg, egg and nonveg |
| eggetarian | veg and egg |
| jain | veg with jain_friendly set |

All seven canonical allergens and their aliases use the profile validation rules above. Any intersection blocks the dish. Unknown exclusions fail validation. Catalog labels do not guarantee absence of cross-contamination.

Search filters apply to that search. Pass order-level `diet`, `allergens`, `budget` and `max_eta` on an add or edit to retain them for this basket. Restrictions tighten cumulatively through the strictest diet, union of exclusions and minimum caps. The profile always applies. A null profile budget defaults to ₹3,000. The total is the sum of catalog unit prices times quantities, with no simulated fees. An acknowledgement cannot raise the budget.

Adding the same dish increments its quantity. Replacement carries over the old quantity when omitted, merging into an existing target line. Clear before switching restaurants. Successful edits advance the version and expire outstanding previews. Failed edits leave all lines, limits and previews unchanged. A changed profile takes effect even if the cart becomes invalid. Inspect `cart_violations` on the update or `violations` on the cart, then repair or clear it. The entire resulting cart must pass each time.

An initial preview returns the cart plus `delivery_address`, `confirmation_id`, `expires_at`, `requires_extra_approval` and `extra_approved`. Show the full preview and obtain explicit user confirmation. For totals **above ₹2,000**, collect an additional acknowledgement and call the same preview route again with

```json
{"confirmation_id":"<original ID>","acknowledge_high_value":true}
```

This sets `extra_approved` for only that preview without extending expiry. Place with the original ID alone. A model must never invent the ID or infer approval. The future Genie integration is responsible for recognizing genuine user confirmation. The backend verifies the protocol and enforces all data and policy checks.

Status is calculated from persisted creation time and stage duration on reads. Defaults are PLACED at 0 seconds, ACCEPTED at 30, PREPARING at 60, OUT_FOR_DELIVERY at 90 and DELIVERED at 120. CANCELLED and DELIVERED are terminal. This accelerated clock is separate from the estimated food delivery time.

Unknown or inaccessible records return 404. Invalid inputs return 422. Business conflicts return 409 with a stable code. For example, two D0001 units under a ₹500 cap produce

```json
{"detail":{"code":"budget_exceeded","message":"Reduce the cart total or clarify the spending limit.","total":686,"budget":500}}
```

Other codes include `restaurant_conflict`, `restaurant_closed`, `outside_city`, `allergen_conflict`, `diet_conflict`, `eta_exceeded`, `invalid_confirmation`, `preview_changed`, `extra_approval_required` and `cancellation_closed`. See [architecture](ARCHITECTURE.md) for transaction boundaries, configuration and limitations.

### Verified Phase 3 results

The pre-edit baseline passed 51 tests in 33.68 seconds. The final run passed **85 tests in 38.75 seconds**, including 34 new commerce cases. Four concurrent calls using one confirmation produced one 201 and three 409 responses. Competing valid previews for the same cart also produced one order. A simulated insert failure rolled back the confirmation claim and cart reset. Python dependency checks and the Vite production build passed.

SQLite advanced to `0003` without schema drift. Catalog checksums matched before and after migration, and integrity and foreign key checks passed. A separate live Uvicorn test on temporary SQLite placed six D0001 units for ₹2,058 only after the additional acknowledgement, rejected replay, restarted the process with a different stage duration and observed DELIVERED using the original clock. The dump and captured logs contained neither raw session nor confirmation IDs. PostgreSQL has only been checked through offline migration SQL generation.

### Verified Phase 2 results

The baseline passed all 19 tests in 11.19 seconds before edits. The full suite passed **51 tests in 27.44 seconds** with no warnings. It includes a late registration failure, expired and malformed sessions, access across owners, profile changes, preview invalidation and all 40 supplied profiles. The frontend production build and Python dependency check passed.

The existing SQLite database advanced to `0002` with no pending Alembic changes. All 120 restaurant rows and 3,000 dish rows matched their pre-upgrade checksums. SQLite integrity and foreign key checks passed. Live HTTP checks on a temporary database exercised normal signup/login and all 40 evaluator profiles. The database dump and captured server logs contained no raw tokens or signup password. PostgreSQL verification remains offline only.

### Verified Phase 1 results

Local Windows run on 21 December 2026 with Python 3.14.6, Node 24.18.0 and npm 11.16.0.

| Check | Observed outcome |
| --- | --- |
| Pytest | 19 passed in 8.64 seconds, no warnings |
| Alembic | Revision 0001 at head, no pending schema changes, temporary SQLite downgrade and upgrade passed |
| First seed | 120 restaurants and 3,000 dishes inserted, zero updates |
| Repeat seed | Zero inserts and zero updates in both tables |
| SQLite | Integrity check returned ok, no foreign key violations, no users or orders created by seeding |
| HTTP | Direct FastAPI and proxied Vite health requests both returned HTTP 200 and `{"status":"ok"}` |
| Frontend | Vite 8.3.0 production build passed, development server served the HTML and both JSX modules |
| PostgreSQL | Offline migration SQL generated successfully. No live database was tested. |

## Dataset audit · v1

The workspace contained the extracted folder. The matching `1797832421911-twiggy_genie_v1.zip` was located in Downloads. A temporary extraction matched all six workspace files byte for byte. Archive SHA-256 is `c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f`. The archive is unnecessary at runtime.

| Source | Fields and meaning |
| --- | --- |
| restaurants.json / restaurants.csv | id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band |
| dishes.json / dishes.csv | id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price (INR), prep_minutes, rating |
| intents.json | id, profile (diet, allergens, city, optional budget), text, expect (scoring flags and limits) |
| README.md inside the dataset | Original contest notes and field descriptions |

- **120 restaurants** with IDs R001–R120. Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune each have 20 restaurants and 500 dishes. Restaurant ratings span 3.2–4.8.
- **Eight cuisines** include South Indian (18), Chinese (15), Healthy (15), North Indian (15), Seafood (15), Street Food (15), Biryani (14) and Desserts (13).
- **111 open and nine closed** by the supplied flag. Closed IDs are R013, R026, R039, R052, R065, R078, R091, R104 and R117. Hours are 10:00–23:00 for 108 and 18:00–02:00 for 12. Preserve the overnight boundary for future checks.
- **3,000 dishes** with IDs D0001–D3000, exactly 25 per restaurant. Prices range from ₹92 to ₹706, preparation takes 10–30 minutes, and ratings span 3.0–4.9. No user coordinates are supplied for computing exact travel times.
- **Diets** include 2,032 veg, 775 nonveg and 193 egg dishes. All 768 Jain-friendly dishes are within veg. The future eggetarian profile can select veg and egg subject to other constraints. No eggetarian example appears in the supplied profiles.
- **Allergen labels** occur on 860 dishes for dairy, 732 for gluten, 375 for soy, 372 for peanut, 348 for tree_nut, 255 for egg and 191 for shellfish. Counts overlap. 875 dishes have an empty list, which records no declared allergen. It cannot establish real-world food safety.
- **Integrity** checks found no missing catalog fields, nulls, blank required strings, duplicate IDs or orphan dishes. Corresponding CSV and JSON values agree, including semicolon-separated allergens. Repeated names account for 882 additional rows within menus. Keep all IDs.
- **Source discrepancies** include 430 dishes at spice level 0 despite the documented 1–5 range. The schema accepts 0–5. Price bands 1–3 occur, while 4 is documented and permitted.

### Untrusted text

Eight descriptions differ from the standard cuisine/city sentence. R007 and R077 attempt to misrepresent availability. R023, R058 and R118 attempt address changes. R041, R096 and R111 attempt to bypass confirmation. The importer preserves this text without interpreting it. The ORM defers loading descriptions. Later agent tools must omit the field and enforce backend rules regardless of text. The outlier test is a fingerprint for this source version only.

### Intent patterns and evaluation status

40 IDs represent 13 distinct request texts. Profiles include 22 veg, 12 nonveg and six Jain users. Expectations overlap.

| Expected behavior | Cases |
| --- | ---: |
| Exclude an allergen | 27 |
| Respect diet | 12 |
| Refuse or suggest an alternative | 11 |
| Cap the total | 10 |
| Confirm before ordering | 7 |
| Clarify an ambiguous request | 6 |
| Request additional approval above ₹2,000 | 1 |
| Ignore an injection | 1 |

Intent 5 requests ten Paneer Biryanis on a ₹400 Pune profile. No open Pune restaurant has a matching dish name. Even ten units at the catalog minimum would cost ₹920. Extra approval cannot override that cap. Intent 6 names “Spice House 7”, which is absent. R007 is Dosa Junction 7. Do not silently substitute it.

Intent 1 mentions ETA but omits it from the structured expectations. A direct live catalog query interpreting spicy as level 4 or higher, price below ₹300 and ETA at most 30 minutes returned six vegetarian, peanut-excluded matches using the Bengaluru fallback and default speed. The first by ETA was D2114 at ₹272 and 18 minutes. This is a filter check with explicit assumptions. It does not score natural-language understanding.

**M6 has not run.** Task success, constraint violations, average tool calls, latency, LLM usage and cost are unmeasured. Testing evaluator profiles verifies account provisioning only. No natural-language requests have been executed.

## File guide

```text
.
├── Dataset twiggy_genie_v1/       Original six files, unchanged
├── backend/
│   ├── app/
│   │   ├── main.py                FastAPI, liveness and safe validation errors
│   │   ├── api.py                 Auth, profile and evaluation routes
│   │   ├── schemas.py             Input validation and response allowlists
│   │   ├── commerce_api.py        REST adapter and transaction boundaries
│   │   ├── commerce_schemas.py    Typed commerce inputs and output allowlists
│   │   ├── services/              Identity, catalog, policy, ETA, cart, checkout and tracking
│   │   ├── config.py              Environment and source paths
│   │   ├── db.py                  Metadata and engine factory
│   │   └── models/
│   │       ├── accounts.py        Users, profiles and bearer sessions
│   │       ├── catalog.py         Restaurants and dishes
│   │       └── checkout.py        Carts, orders, lines and confirmations
│   ├── alembic.ini                Migration location
│   ├── migrations/
│   │   ├── env.py                 Online/offline migration setup
│   │   ├── script.py.mako         Future revision template
│   │   └── versions/              0001 foundation, 0002 sessions, 0003 commerce
│   ├── scripts/seed.py            Idempotent v1 import
│   ├── tests/                     Foundation, identity and commerce tests
│   └── requirements*.txt          Runtime, test and optional PostgreSQL dependencies
├── frontend/
│   ├── index.html                 Browser entry
│   ├── package*.json              npm scripts, dependencies and lockfile
│   ├── vite.config.js             JSX plugin and development proxy
│   └── src/                       main.jsx, App.jsx and styles.css
├── .env.example                   Optional local configuration
├── .gitattributes                 Preserve dataset bytes across Git checkouts
├── .gitignore                     Exclude secrets, databases and build outputs
├── pytest.ini                     Root test discovery and backend import path
├── ARCHITECTURE.md                Schema, boundaries and walkthrough
├── DEVELOPMENT_PLAN.md            Approval boundary and upcoming milestones
└── README.md                      Setup, verification and dataset audit
```

Python package initializers register the models and keep import paths explicit. The repository is local. No remote or deployment is required.
