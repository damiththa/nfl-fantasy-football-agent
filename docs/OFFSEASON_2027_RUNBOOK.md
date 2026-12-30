# 🏈 Offseason Shelving & 2027 Reactivation Runbook

> **Status as of December 30, 2026:** **SHELVED (\$0.00/mo idle)** — End of the 2026 NFL Fantasy season (`v2026-final`). Both managed leagues (**PNA 2026** and **Chips Ahoy**) made the playoffs! All recurring-cost GCP resources have been torn down while preserving the 2026 Film Room memory, secrets, and Archify architecture diagrams for August 2027 reactivation.

---

## 1. Shelving Summary (December 30, 2026)

| GCP Resource (`gen-lang-client-0581555372`) | Post-Shelving State | Offseason Cost |
| :--- | :--- | :--- |
| **Cloud Scheduler** (`us-central1`) | **0 jobs** (deleted all 5: `sunday-gameday-inactives`, `thursday-tnf-lock`, `tuesday-film-room`, `friday-injury-lock`, `saturday-scouting-preview`) | **\$0.00/mo** |
| **Cloud Run** (`fantasy-agent`, `us-central1`) | **0 services** (deleted so crawlers/bookmarks cannot trigger Vertex AI calls) | **\$0.00/mo** |
| **Artifact Registry** (`cloud-run-source-deploy`) | **0 packages / 0 images** (deleted all 56 image digests) + cleanup policies `delete-old-versions` & `keep-latest-2` active (`--no-dry-run`)\* | **\$0.00/mo** |
| **Secret Manager** | **4 enabled versions** (`ESPN_S2` v1, `ESPN_SWID` v1, `GEMINI_API_KEY` v1, `SENDGRID_API_KEY` v2; destroyed obsolete `SENDGRID_API_KEY` v1) — within Always Free tier of 6 active versions/mo | **\$0.00/mo** |
| **GCS: `gen-lang-client-0581555372-fantasy-memory`** | **Preserved** — 2 objects (`memory/2026_735288.json`, `memory/2026_991059191.json`), `138,129` bytes (within 5 GB Always Free tier) | **\$0.00/mo** |
| **GCS: `run-sources-gen-lang-client-0581555372-us-central1`** | **0 bytes** (56 Cloud Build source tarballs removed; bucket kept) | **\$0.00/mo** |
| **Pub/Sub, Cloud Run Jobs, Vertex AI Endpoints** | **0 resources** | **\$0.00/mo** |
| **Archify Diagrams** (`docs/architecture.*`, `docs/api-data-flow.*`) | **Preserved as-is** (architecture unchanged; only shelved for offseason) | — |

*\*Note: GCP updates Artifact Registry's cached repository size metric asynchronously after package deletion; `gcloud artifacts packages list` and `gcloud artifacts docker images list` both return 0 items.*

---

## 2. Copy-Paste Prompt for Next Year's AI Agent (Late August 2027)

When you're ready to bring the agent back up before Week 1 of the 2027 NFL season, open this repo in Antigravity and paste:

```text
We are reactivating nfl-fantasy-football-agent for the 2027 NFL season.
Please read docs/OFFSEASON_2027_RUNBOOK.md and AGENTS.md first, then:
1. Walk me through confirming my 2027 ESPN league IDs, team IDs, scoring/roster rules,
   SendGrid preference (paused vs enabled), and Cloud Scheduler job count (3 free-tier vs 5 jobs).
2. Remind me to refresh ESPN_S2 and ESPN_SWID cookies via ./deploy/secrets.sh and destroy
   old superseded secret versions so total enabled versions stay <= 6.
3. Update the 2026 -> 2027 code/config/UI references listed in the runbook.
4. Check src/intelligence/gemini_client.py and verify which Gemini model is the best
   currently available flagship/thinking model in August 2027 (keeping fallbacks current).
5. Run ruff check src tests and pytest tests/ -q.
6. Ask for my approval before deploying to Cloud Run (./deploy/deploy.sh), setting up
   Cloud Scheduler (./deploy/setup_scheduler.sh), and updating Archify diagrams if anything changed.
7. Run live smoke tests against /health, /query/start-sit, and /query/waivers.
```

---

## 3. Madushan's August 2027 Pre-Flight Checklist

1. **Confirm League Settings for 2027**
   - Verify league IDs (`991059191` PNA, `735288` Chips Ahoy), `team_id=3`, PPR/passing-TD scoring, and roster slots (especially K/FLEX/IR counts) haven't changed.
   - Note any newly created league ID if a league restarted instead of renewing.
2. **Refresh Expired ESPN Session Cookies**
   - Log into `espn.com` in Chrome → DevTools (`Cmd+Option+I`) → **Application** → **Cookies** → `https://fantasy.espn.com` → copy fresh `espn_s2` and `SWID` values.
   - Put them in your local `.env` (never commit `.env`!) or paste them when prompted by `./deploy/secrets.sh`.
3. **Keep Secret Manager Free Tier Clean (`<= 6` enabled versions)**
   - After rotating cookies, destroy the superseded versions so you never cross the 6-version Always Free tier:
     ```bash
     gcloud secrets versions list ESPN_S2 --project=gen-lang-client-0581555372 --filter="state=ENABLED"
     gcloud secrets versions destroy <OLD_VERSION> --secret=ESPN_S2 --project=gen-lang-client-0581555372 --quiet
     gcloud secrets versions destroy <OLD_VERSION> --secret=ESPN_SWID --project=gen-lang-client-0581555372 --quiet
     ```
4. **Decide on SendGrid Email Digests**
   - Currently paused (`SENDGRID_ENABLED=false`, web portal only). Keep `false` unless you want automated email digests back, and verify your SendGrid plan/key before enabling.
5. **Decide on Cloud Scheduler Count (3 vs 5 Jobs)**
   - `deploy/setup_scheduler.sh` creates **5** cron jobs (`tuesday-film-room`, `thursday-tnf-lock`, `friday-injury-lock`, `saturday-scouting-preview`, `sunday-gameday-inactives`).
   - GCP Cloud Scheduler Always Free tier covers **3 jobs/month** (jobs 4–5 cost **\$0.10/job/mo = \$0.20/mo** during the 4-month season). Consolidate into 3 jobs if you want strict **\$0.00/mo** even in-season.

---

## 4. Developer / AI Agent 2027 Code & Infrastructure Playbook

### GCP Coordinates
- **Project ID:** `gen-lang-client-0581555372` (`652912521571`)
- **Region:** `us-central1`
- **Cloud Run Service Name:** `fantasy-agent`
- **Memory Bucket:** `gs://gen-lang-client-0581555372-fantasy-memory`
- **Artifact Registry Repo:** `cloud-run-source-deploy` (has `keep-latest-2` + `delete-old-versions` cleanup policy enabled)

### `2026` → `2027` Code & Config Touchpoints
Update these files when rolling to the 2027 season:
- [`src/config.py`](../src/config.py):
  - `PNA_2026` constant (line 212) — rename carefully (with all imports/tests) or keep an alias, and update `name="PNA 2026 League"` (line 215).
  - `season=2026` on both `LeagueConfig` entries (lines 218 and 247).
  - `get_current_season()` default `"2026"` (line 314).
- [`src/intelligence/prompts.py`](../src/intelligence/prompts.py):
  - Line 28: `PNA 2026 League (ID: 991059191)`.
- [`src/main.py`](../src/main.py):
  - UI labels & button titles at lines **536** (`Season: 2026`), **544**, **548**, **573**, **577**, **580**, **583**, **659**, and **1186** (`2026 NFL Season`).
- [`deploy/deploy.sh`](../deploy/deploy.sh):
  - Line 59: `NFL_SEASON=2026` → `NFL_SEASON=2027` (also verify `SENDGRID_ENABLED=false` or `true`).
- [`.env.example`](../.env.example):
  - Line 26: `NFL_SEASON="2026"` → `NFL_SEASON="2027"`.
- [`README.md`](../README.md):
  - Remove the offseason shelved callout banner at the top and update the Cloud Run URL if it changes after re-creation.

### Gemini Model Audit
- Check [`src/intelligence/gemini_client.py`](../src/intelligence/gemini_client.py).
- As of December 2026, Cloud Run ran with `GEMINI_MODEL=auto`, `GEMINI_LOCATION=global`, `GEMINI_THINKING_BUDGET=4096`, and resolved `PREFERRED_MODELS` starting with:
  1. `gemini-4-argon` (primary deep-reasoning model on Vertex AI `global`)
  2. `gemini-4-neon` (1st failover, `thinking_level="MEDIUM"`)
  3. `gemini-4-hydrogen` (2nd failover)
  4. `gemini-3.1-pro-preview` (3rd failover)
  5. `gemini-3.8-flash` (4th failover)
  6. `gemini-2.5-pro` (legacy GA fallback)
- Before Week 1 of 2027, check if newer Gemini models have launched or any listed models are deprecated, and update `PREFERRED_MODELS` / `resolve_thinking_config()` / `resolve_temperature()` accordingly.

### Re-Deployment & Verification Commands
Run from the repo root (`/Users/madushan/GitStuff/nfl-fantasy-football-agent`):

```bash
# 1. Lint & test suite
.venv/bin/ruff check src tests && .venv/bin/pytest tests/ -q

# 2. Upload refreshed ESPN cookies (and verify active secret versions <= 6)
./deploy/secrets.sh

# 3. Deploy Cloud Run service (recreates fantasy-agent in us-central1)
./deploy/deploy.sh

# 4. Recreate Cloud Scheduler cron jobs (review 3 vs 5 jobs first)
./deploy/setup_scheduler.sh

# 5. Smoke-test live endpoints (replace URL if changed after recreation)
SERVICE_URL=$(/Users/madushan/google-cloud-sdk/bin/gcloud run services describe fantasy-agent --region=us-central1 --project=gen-lang-client-0581555372 --format="value(status.url)")
curl -s "${SERVICE_URL}/health"
curl -s -X POST "${SERVICE_URL}/query/start-sit?league_id=991059191"
curl -s -X POST "${SERVICE_URL}/query/waivers?league_id=991059191"
```

### Archify Diagrams Check
Per [`AGENTS.md`](../AGENTS.md), ask before updating [`docs/architecture.json`](architecture.json) or [`docs/api-data-flow.json`](api-data-flow.json). Pushing changes to `docs/*.json` automatically runs `.github/workflows/archify.yml` to regenerate `docs/*.html` and `docs/*.svg`.

---

## 5. 2026 Season Archive & Metrics

Both 2026 Film Room memory snapshots were exported cleanly from GCS (verified zero secrets and zero personal emails/PII) and archived in this repo as well as kept in GCS:

- **PNA 2026 (`991059191`)** — [`data/archive/2026/2026_991059191.json`](../data/archive/2026/2026_991059191.json)
  - Last updated: `2026-12-29T07:01:11-05:00`
  - **10 logged weeks** (Weeks 4–7, 9, 11, 13–16) • **5-5-0** in logged recaps • **31 lessons learned**
  - Season outcome: **Made Playoffs**
- **Chips Ahoy (`735288`)** — [`data/archive/2026/2026_735288.json`](../data/archive/2026/2026_735288.json)
  - Last updated: `2026-12-29T07:01:13-05:00`
  - **11 logged weeks** (Weeks 4–7, 9, 11–16) • **7-4-0** in logged recaps • **36 lessons learned**
  - High score in logged weeks: **186.74** (Week 12) • Season outcome: **Made Playoffs**

*(Note: Film Room memory began logging in Week 4; Weeks 8, 10, and 12 in PNA / Weeks 8 and 10 in Chips Ahoy were not present in the snapshot.)*
