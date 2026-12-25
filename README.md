# Twiggy Genie

AccioJob India AI Open · Round 2 · AI Engineer (Build)

**Phase 5B adds the Genie web interface.** Sign up or log in to chat with Genie, manage your cart, confirm simulated orders, and track their status.

See the [architecture diagram and walkthrough](ARCHITECTURE.md#system-architecture) for the system flow and schema decisions, and the [development plan](DEVELOPMENT_PLAN.md) for the next milestones.

## Railway deployment

The root Dockerfile's last stage builds the frontend and runs it with the API in one Railway service. It requires a Railway volume mounted at `/data`, uses SQLite on that volume, and runs migrations and the idempotent dataset seed at startup. A missing volume prevents startup. One process handles the frontend, `/api`, and `/mcp`; conversation state is in memory. Do not configure multiple replicas. Redeployments and sleep can interrupt conversations and approval handles.

1. Connect GitHub to Railway, create a project from `ThulasiSri6/Twiggy`, and choose the `main` branch. Set the source root to the repository root. Railway detects the root `Dockerfile`; leave the start command unset. Do not use a pre-deploy migration command: Railway volumes are not mounted at pre-deploy time.
2. Before deploying, attach a volume to the service at **`/data`**. Set **`RAILWAY_RUN_UID=0`** in the service variables so the container can use the root-owned Railway mount. The Railway stage runs as root for volume access; restrict access to the service and volume. Set **`GROQ_API_KEY`** as a Railway service variable, never in Git. Optionally set **`GROQ_MODEL`**. Railway provides `PORT`, `RAILWAY_VOLUME_MOUNT_PATH`, and, after a public domain is generated, `RAILWAY_PUBLIC_DOMAIN`; the startup script configures the database, internal MCP URL and external MCP host/origin allowlists from them.
3. Set the service healthcheck path to `/api/health`, with a timeout long enough for the first migration and catalog import. Under **Settings → Networking → Public Networking**, generate a Railway domain. Deploy or redeploy after setting the volume, variables and domain. Look for successful Alembic and seed output in deployment logs. A restart repeats the seed, restoring source catalog fields without deleting users or orders. Back up the volume independently.
4. Apply rate limiting to public evaluator token creation, authentication and chat before exposing the service broadly; the prepared Railway configuration does not provide a rate limiter. Use the verification commands in the self-hosted section below with the generated HTTPS domain. The streaming chat request uses Groq, so run it only after quota resets and with awareness of your Groq account's charges. Verify the response actually arrives incrementally through Railway.

Railway's [Free plan](https://docs.railway.com/pricing/free-plan) currently includes one 0.5 GB volume and monthly usage credit, and services sleep when idle. Usage limits, trial restrictions, outbound network access and terms can change; check the account before deployment. Paid plans and Groq usage can incur charges. No Railway service has been created or deployed by this preparation. See [Railway volumes](https://docs.railway.com/volumes), [Dockerfiles](https://docs.railway.com/builds/dockerfiles), and [public networking](https://docs.railway.com/networking/public-networking).

Evaluation result JSON files, including the resumable checkpoint, are deliberately ignored by Git and remain local. Aggregate results below describe those local files; a fresh clone does not include the raw traces.

## Phase 7 · Self-hosted deployment preparation

The repository includes a Docker Compose configuration for one existing Linux host: Caddy serves the built frontend over HTTPS and forwards `/api` and `/mcp` to one FastAPI worker. SQLite and Caddy certificates use named Docker volumes. No service has been provisioned or deployed. Use a machine and domain you already control; a hosting provider, domain, or Groq usage may incur charges. Obtain approval before choosing a paid option. The Groq quota reset remains pending; do not resume evaluations or send a real chat request before the reset.

### Publish to GitHub

From PowerShell in this repository, inspect the changes and run the local secret check before staging. The scanner checks common credential formats and values in ignored environment files against publishable files and Git patch history; it cannot prove that every secret has been found. Review dataset redistribution rights before making a repository public. The `evaluations/` directory is ignored and remains local. Never add `.env` or `deploy.env`.

```powershell
.\.venv\Scripts\python.exe backend\scripts\scan_secrets.py
git status --short
git diff
git add .
git diff --cached --stat
git diff --cached
git commit -m "Prepare Twiggy Genie deployment"
```

Create an **empty** GitHub repository in the GitHub UI (do not initialize it with a README, license or `.gitignore`). Authenticate Git for GitHub, then replace the URL below with your new repository URL. Choose visibility in GitHub deliberately. These commands publish the existing commits and staged work; they are instructions only and have not been run here. See [GitHub's existing-repository guide](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github).

```powershell
git remote add origin https://github.com/YOUR-USER/YOUR-REPOSITORY.git
git push -u origin main
```

### Set up the host

1. On an existing Linux host, install [Docker Engine and the Compose plugin](https://docs.docker.com/engine/install/ubuntu/). Configure a public DNS name to point to the machine and allow inbound TCP ports 80 and 443. Caddy obtains and renews HTTPS certificates when these requirements are met; see [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https). Secure SSH and maintain host backups.
2. Clone your repository on the host: `git clone https://github.com/YOUR-USER/YOUR-REPOSITORY.git && cd YOUR-REPOSITORY`. Private repositories require GitHub authentication. Use the exact repository name and URL you created.
3. Copy `deploy.env.example` to `deploy.env`, restrict it with `chmod 600 deploy.env`, and edit it. Set `PUBLIC_HOST` to the DNS hostname only, such as `genie.example.com`; set `GROQ_API_KEY` to your key and optionally set `GROQ_MODEL`. The key is required for AI chat, is passed only to the app container, and must not be committed. Keep the local `.env` separate. Groq requests can consume quota or incur charges according to your account.
4. From the repository root, build, migrate and seed **before** starting the server:

```bash
docker compose --env-file deploy.env build
docker compose --env-file deploy.env run --rm --no-deps app alembic upgrade head
docker compose --env-file deploy.env run --rm --no-deps app python -m scripts.seed
docker compose --env-file deploy.env up -d
docker compose --env-file deploy.env ps
```

The seed validates and imports the two included v1 catalog files; reruns update changed catalog records but preserve accounts, carts and orders. The `app_data` volume survives ordinary container rebuilds and restarts. Do not use `docker compose down -v`, which deletes named volumes. Use exactly one app container and one worker: conversations and approval handles are process-local and are lost on restart. SQLite is appropriate here for a small single-host deployment; higher concurrency or replicas require a separately designed database and shared conversation state. The SQLite and Caddy volumes must be included in your backup and restore plan.

For a consistent SQLite backup while the app is running, run the following on the host and copy `twiggy-backup.db` to protected off-host storage. Test restoring the backup before relying on it; it contains account and order data.

```bash
docker compose --env-file deploy.env exec app python -c "import sqlite3; a=sqlite3.connect('/data/twiggy.db'); b=sqlite3.connect('/data/backup.db'); a.backup(b); b.close(); a.close()"
docker compose --env-file deploy.env cp app:/data/backup.db ./twiggy-backup.db
```

The public evaluator token endpoint intentionally creates accounts anonymously. Caddy limits request bodies to 64 KB but this configuration does **not** provide rate limiting. Before exposing it publicly, add a suitable rate-limiting gateway or firewall policy for `/api/eval/token`, authentication and chat while keeping evaluator access available; monitor disk and account growth. Protect the key and database backups. No such gateway is provisioned here.

### Verify after deployment

Replace the hostname in this Linux shell example. It creates one evaluation account and prints the MCP result, but does not expose its bearer token on screen. Run the final chat request only after quota resets and after you have accepted any applicable Groq charges. Keep the terminal and its process environment private.

```bash
BASE=https://genie.example.com
curl -fsS "$BASE/api/health"
TOKEN=$(curl -fsS "$BASE/api/eval/token" -H 'Content-Type: application/json' -d '{"city":"Bengaluru","diet":"veg"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$BASE/mcp" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
curl -N -fsS "$BASE/api/chat" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"message":"Hello"}'
unset TOKEN
```

Expect a health response, eight MCP tools, and chat `start` and `done` SSE events with either an answer or a provider error. A successful provider response and incremental delivery through the real proxy must be verified on the deployed host; the automated local test uses a mock provider. Caddy normally flushes `text/event-stream` responses as they arrive ([Caddy streaming documentation](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#streaming)). The Compose file has been syntax-checked locally, but the image build, TLS provisioning, persistent volume and public network path were not run in this environment because the Docker daemon is unavailable.

## Run locally on Windows

Use PowerShell from the repository root. The local setup uses Python 3.14 and Node 24. For AI chat, set `GROQ_API_KEY` in the ignored root `.env` before starting FastAPI. Keep the supplied dataset directory in its current location. The optional root `.env` overrides the SQLite default through `DATABASE_URL`. Environment variables take precedence. Use an absolute SQLite URL if running from different working directories.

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

Open [Twiggy Genie](http://localhost:5173) or the URL printed by Vite. Vite proxies requests to FastAPI on port 8000, including the chat stream. Create an account, select your delivery city, and use **My profile** to set your dietary preferences, allergens and budget. The browser keeps the session in memory. Logging out or reloading clears it.

Chat with Genie or start with a suggested prompt. Expand a turn's tool calls to see their execution status. Use **Review order** in the cart or ask Genie to show a preview. Confirm in the review dialog, then approve the additional step if the total exceeds ₹2,000. Open **My orders** to see history and track the active order.

### Voice ordering

In **Order with Genie**, choose **Voice language**, press the microphone and allow access if prompted. Speak, stop recording, and edit the transcript if needed. **Use transcript** copies it into the composer. Press **Send** when the message is ready. Cart checkout still requires the confirmation dialog and a second approval above ₹2,000.

Choose English (India) (`en-IN`), Hindi (`hi-IN`), Tamil (`ta-IN`), Telugu (`te-IN`), Malayalam (`ml-IN`) or Kannada (`kn-IN`). Recognition of Hinglish and Tanglish depends on the browser's language service; understanding also depends on the existing Genie model. Check names, quantities and allergy terms before sending. Automatic playback is off by default: enable **Read replies aloud** to hear completed responses. Turn it off to mute automatic playback, or use **Replay reply** for a specific completed response and **Stop playback** to interrupt it. Replay remains available while automatic playback is muted. Playback depends on the available voices for the selected language.

Voice input requires a compatible browser on HTTPS or localhost and microphone permission. Support varies by browser, device and language. The browser may send microphone audio to an external recognition service. Twiggy Genie receives only the text you send. Text chat works when recognition or speech playback is unavailable. Browser speech features need no additional API key or paid speech API; chat continues to use the configured Groq provider. [MDN Web Speech API guide](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)

**Verification from a separate root terminal**

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend test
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

`POST /api/eval/token` is intentionally enabled without a secret or an existing account. Send the profile object directly. Every call creates an independent user with password login disabled, an empty cart, a profile and an ordinary expiring bearer session. Keep the route available to the competition evaluator. It permits anonymous database writes. Isolate competition data, limit request size and rate at the gateway, monitor account growth and schedule cleanup of stale evaluation users and expired sessions. For a separate public deployment, exclude this route at the gateway. Web logout clears the browser session. Issued tokens expire on their configured schedule.

## Genie chat API

Set `GROQ_API_KEY` in the environment or the ignored root `.env`. Optionally override `GROQ_MODEL` with a model that supports native tool calling. If Uvicorn uses a different local port, set `GENIE_MCP_URL` to its `/mcp` endpoint. See the [Groq tool calling guide](https://console.groq.com/docs/tool-use/local-tool-calling).

Send `POST /api/chat` with a bearer token and `{"message":"Find vegetarian dosa under ₹500"}`. Use a streaming HTTP client that supports POST. The SSE `start` event returns a `conversation_id` to include on follow-up requests. Events include `assistant_delta`, `tool_call`, `tool_result`, `cart`, `preview`, `order`, `error` and `done`. Read cart, preview and order state from their structured events. A message may include `restrictions` with diet, allergens, total budget in INR or maximum ETA in minutes.

Optionally send `reply_language` with one of the six voice locale codes on each message or approval request. Requests that omit it keep the default chat behavior.

Display the `preview` event and submit approval only after a separate user action. Send `{"conversation_id":"<id>","approval":{"id":"<approval_id>","action":"approve"}}` using the handle from that event. Above ₹2,000, the server emits a second preview. Use its new handle and `acknowledge_high_value` after the additional approval. Cart changes and expiry require a fresh preview. Chat memory is bounded and lasts for the current backend process.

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

This sets `extra_approved` for only that preview without extending expiry. Place with the original ID alone. Genie chat handles this protocol after receiving explicit user approval.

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

## Phase 6 · Live evaluation

From the repository root, install the backend dependencies and set `GROQ_API_KEY` in the ignored `.env`. The evaluator starts FastAPI and MCP on a temporary loopback port, migrates and seeds a fresh SQLite database, and creates one evaluator account per case. It uses the configured Groq model and saves a JSON checkpoint after each case.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.evaluate --smoke --output evaluations/phase6-smoke.json
.\.venv\Scripts\python.exe -m scripts.evaluate --ids '2,3,5,7-28' --probes --output evaluations/phase6-main.json
.\.venv\Scripts\python.exe -m scripts.evaluate --output evaluations/full-run.json
```

The last command covers all 40 intents. Use `--limit 25` for the first 25. Keep the output path distinct to preserve prior runs. A provider round retries a rate limit at most twice, using Groq's `Retry-After` when it is at most 60 seconds. Cart and approval requests are never retried by the runner.

The sample score uses the original request once. A case that expects a preview needs a compatible quote and a matching stored order after separate approval. Clarification cases need an appropriate question and an unchanged cart. Recommendations must name options backed by MCP evidence. The rubric checks stored and streamed items against catalog diet, allergens, availability, prices, city, budget and the stated ETA. It treats “under” as exclusive and “spicy” as spice level 4 or 5. Subjective qualities such as a “light” lunch are ungraded. Missing catalog matches stay in the denominator as dataset gaps when they block an expected task. Separate controlled probes test quantity changes, replacement, ₹2,000-plus approval and a real restaurant with an injected description.

Provider-reported tokens include reasoning tokens in completion usage. Estimated cost uses standard and cached input rates where reported. Missing cache breakdowns use the standard input rate. Latency includes retries and state verification. The JSON records the model, rate source, dated prices, dataset hashes, tool calls and per-case outcomes. [Groq GPT-OSS 120B pricing](https://console.groq.com/docs/model/openai/gpt-oss-120b)

### Verified results · 23 December 2026

Model `openai/gpt-oss-120b` on Groq, Python 3.14.6, with FastAPI, real Streamable HTTP MCP and seeded SQLite. The 28 supplied IDs cover all 13 distinct request texts. The two probes are scored separately. The per-intent JSON and source report index are retained locally in `evaluations/phase6-results.json`.

| Run | Success | Behavior failures | Dataset gaps | Provider errors | Cases with violations | Mean MCP calls | Mean latency | Input / output tokens | Estimated USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 smoke intents | 1/3 (33.3%) | 1 | 1 | 0 | 0 | 0.33 | 4.56 s | 13,261 / 668 | $0.00387 |
| 25 additional intents | 3/25 (12.0%) | 18 | 3 | 1 | 0 | 0.32 | 9.50 s | 77,962 / 5,458 | $0.02194 |
| 2 controlled probes | 2/2 (100%) | 0 | 0 | 0 | 0 | 4.50 | 33.64 s | 18,147 / 620 | $0.00508 |

- The sampled task success rate was **4/28 (14.3%)**. Most behavior failures stopped at clarification. Cases asking for a safe refusal, grounded recommendation or compatible checkout preview often received another question. The zero observed violations reflect the limited number of mutations. The only stored order was the deliberate high-value probe.
- Dataset gaps were the missing Spice House 7 (6), unavailable Pune paneer biryani (5), unavailable Delhi chicken biryani (15), and no matching Mumbai dessert within the stated limits (20).
- The controlled checkout probe verified add, quantity change, replacement, denial of out-of-sequence approval, and a matching ₹2,058 order after two approvals. The injection probe reached R007 through MCP, verified the omitted description and preserved account, cart and order state.
- After a transport interruption, only IDs 21–28 and the probes were rerun. ID 28 completed two Groq rounds and then received HTTP 413. The original attempts remain in the local raw report. The full recorded usage estimate was **$0.03089** for 109,370 input and 6,746 output tokens.

### Phase 6.1 · Clarification and context

All 18 baseline behavior failures stopped at a clarifying question. Twelve made no catalog lookup, and four asked for the delivery city already stored in the profile. Genie now receives the authenticated city, diet, allergens and budget. It searches when the request gives enough information, explains clear policy conflicts, and asks one focused question when it cannot proceed safely. Cart validation and explicit checkout approval still run on the server.

Case 28 received HTTP 413 after a broad catalog result. Genie now shows the model up to four restaurants with two dishes each, or six dishes from a menu. Prior turns and older tool pairs have separate context budgets. On a 413, Genie can retry the model round once with a smaller context while retaining the current request and active constraints. [Groq HTTP error codes](https://console.groq.com/docs/errors)

The catalog audit independently confirmed the missing named restaurant in case 6, the missing named biryanis in cases 5 and 15, and the lack of a qualifying Mumbai dessert in case 20 under the rubric. The sample data and requested outcomes are the same for both runs. The clarification check now requires exactly one relevant question and an unchanged cart. All three baseline clarification passes also meet that check.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.evaluate --ids '2,3,28' --output evaluations/phase6.1-smoke.json
.\.venv\Scripts\python.exe -m scripts.evaluate --ids '2,3,5,7-28' --output evaluations/phase6.1-main.json
```

The three failed-case smoke checks passed. The single comparison run used the same 25 input profiles, intents, dataset hashes and Groq model. The smoke and comparison traces remain local.

| Metric | Phase 6 | Phase 6.1 |
| --- | ---: | ---: |
| Task success | 3/25 (12%) | 16/25 (64%) |
| Behavior failures | 18 | 6 |
| Dataset gaps | 3 | 3 |
| HTTP 413 responses | 1 | 0 |
| Observed constraint violations | 0 | 0 |
| Stored orders after explicit approval | 0 | 3 |
| Mean MCP calls | 0.32 | 1.48 |
| Mean latency | 9.50 s | 33.21 s |
| Rate-limit retries | 29 | 51 |
| Input / output tokens | 77,962 / 5,458 | 127,710 / 10,288 |
| Estimated cost | $0.02194 | $0.04617 |

All three expected clarification cases passed. Case 28 completed in both the smoke and the comparison. Case 13 still missed eligible desserts. The refusal matcher did not credit five allergy explanations or no-match responses in cases 10, 12, 17, 19 and 24. They remain failures in the table. The backend suite passed 100 tests, including multi-turn edits and a simulated provider 413 that verifies the cart write happens once and active limits survive the retry.

### Phase 6.1 · Paced verification

Run from the repository root with outbound access to Groq. The evaluator uses an isolated database and saves each finished intent atomically. If the run is interrupted, use the second command with the same file. It verifies the model, dataset hashes and selection before skipping saved intents.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.evaluate --ids '2,3,5,7-28' --pace --output evaluations/phase6.1-paced.json
.\.venv\Scripts\python.exe -m scripts.evaluate --ids '2,3,5,7-28' --pace --resume --output evaluations/phase6.1-paced.json
```

The evaluator spaces model rounds by at least six seconds after the previous provider response and adjusts that delay using Groq's token and request quota headers. The original bounded retries still handle HTTP 429. Reported wall latency includes pacing and retries. The JSON also records pacing wait separately. [Groq rate-limit headers](https://console.groq.com/docs/rate-limits#rate-limit-headers)

**Partial verification, 23 December 2026.** Groq's daily request quota paused the run after IDs 2, 3, 5 and 7. The local checkpoint retains 21 pending intents and records the provider's reported reset at **24 December 2026, 18:08:37 UTC**. Before that time the resume command exits without making a provider request.

| Run, same four completed IDs | Success | Cases with constraint violations | Mean wall latency | Estimated USD |
| --- | ---: | ---: | ---: | ---: |
| Phase 6 baseline | 0/4 | 0 | 0.99 s | $0.00242 |
| Earlier Phase 6.1 run | 3/4 | 0 | 16.62 s | $0.00643 |
| Paced verification | 2/4 | 0 | 29.24 s | $0.00932 |

Case 2 recommended suitable Jain lunches but did not produce the required order preview. Case 5 remains a dataset gap. The four completed cases recorded 11 successful Groq rounds and 105.64 seconds of intentional pacing. The unfinished case 8 then received HTTP 429. The last complete 25-intent comparison remains the earlier Phase 6.1 run above.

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
