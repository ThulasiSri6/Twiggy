# Twiggy Genie

AccioJob India AI Open · Round 2 · AI Engineer (Build)

**Phase 1 is a runnable foundation.** A minimal React/JSX page checks the FastAPI process. Alembic creates nine application tables. A transactional importer loads the supplied catalog into SQLite. There is no signup, search, order submission, MCP server or language model integration yet.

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

Open [the React page](http://localhost:5173) or the URL printed by Vite. The page requests `/api/health` through Vite's development proxy to port 8000. The page can retry after an API restart. A production host will need equivalent routing. [FastAPI documentation](http://127.0.0.1:8000/docs) shows the single application route.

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

Intent 5 requests a large office order with a ₹400 profile budget. The later evaluator must distinguish a budget conflict from high-value approval. Intent 6 names “Spice House 7”, which is absent. R007 is Dosa Junction 7. Do not silently substitute it. Intent 1 mentions ETA but omits it from the structured expectations. Preserve the supplied fixtures and document any additional scoring criteria.

**M6 has not run.** Task success, constraint violations, average tool calls, latency, LLM usage and cost are unmeasured. Phase 1 tests verify data and infrastructure only.

## File guide

```text
.
├── Dataset twiggy_genie_v1/       Original six files, unchanged
├── backend/
│   ├── app/
│   │   ├── main.py                FastAPI liveness
│   │   ├── config.py              Environment and source paths
│   │   ├── db.py                  Metadata and engine factory
│   │   └── models/
│   │       ├── accounts.py        Users and profiles
│   │       ├── catalog.py         Restaurants and dishes
│   │       └── checkout.py        Carts, orders, lines and confirmations
│   ├── alembic.ini                Migration location
│   ├── migrations/
│   │   ├── env.py                 Online/offline migration setup
│   │   ├── script.py.mako         Future revision template
│   │   └── versions/0001_*.py     Initial upgrade and downgrade
│   ├── scripts/seed.py            Idempotent v1 import
│   ├── tests/                     Fixtures, dataset, database, seed and health tests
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
