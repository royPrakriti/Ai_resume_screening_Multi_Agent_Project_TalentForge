# AI Recruitment Platform

An AI-powered recruitment and interview management platform.
Candidates apply with a resume; three AI agents screen the resume, recommend a review priority,
suggest interview times and track missed interviews. **The recruiter always makes the final decision.**

- **Frontend:** React + Vite (JavaScript, CSS)
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic
- **Database:** PostgreSQL
- **AI:** Azure AI Foundry model via LangChain, orchestrated by one LangGraph workflow
- **Auth:** JWT with two roles (recruiter, candidate)

The complete design — tables, statuses, workflow, every API endpoint — is in **[CONTRACTS.md](CONTRACTS.md)**.

---

## 1. Requirements

| Tool | Version | Check with |
|---|---|---|
| Python | 3.14 (tested) | `python --version` |
| PostgreSQL | 14 or newer | already installed |
| Node.js | 20.19+ or 22.12+ | `node --version` |

All commands below are for **Windows Command Prompt**.

## 2. First-time setup

### 2.1 Put the project in place
Unzip so this folder exists: `C:\Users\Trainer\Projects\AI_Recruitment_Platform`

### 2.2 Create the database
This creates one new, empty database. Nothing else in PostgreSQL is changed.

- **pgAdmin:** right-click **Databases → Create → Database…** → name `recruitment_db` → Save.
- **or Command Prompt** (replace `<version>` with your PostgreSQL folder number):
  ```cmd
  "C:\Program Files\PostgreSQL\<version>\bin\psql.exe" -U postgres -c "CREATE DATABASE recruitment_db;"
  ```

### 2.3 Backend (Command Prompt window 1)
```cmd
cd /d C:\Users\Trainer\Projects\AI_Recruitment_Platform\backend
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
notepad .env
```
In `.env`:
1. Replace `YOUR_POSTGRES_PASSWORD` with your `postgres` password.
2. Replace `REPLACE_WITH_A_LONG_RANDOM_STRING` with the random text printed by the command above.
3. Fill in the four `AZURE_OPENAI_*` values from your Azure AI Foundry deployment (section 4). They are required.

Create the recruiter account (you choose the email and password; the password is typed hidden):
```cmd
python -m scripts.seed_recruiter
```
Start the backend:
```cmd
uvicorn app.main:app --reload
```
Expected: `Application startup complete.` and `Worker started (max 4 parallel screenings)`.
Check http://localhost:8000/api/health → `{"status":"ok","database":"ok","ai_model":"azure:<your deployment>"}`
API documentation (try every endpoint): http://localhost:8000/docs

> **Always run ONE backend process.** Never add `--workers`. (See CONTRACTS.md section 9.2.)

### 2.4 Frontend (Command Prompt window 2)
```cmd
cd /d C:\Users\Trainer\Projects\AI_Recruitment_Platform\frontend
npm install
npm run dev
```
Open **http://localhost:5173**

### 2.5 Daily start-up
- Window 1: `cd /d ...\backend` → `.venv\Scripts\activate` → `uvicorn app.main:app --reload`
- Window 2: `cd /d ...\frontend` → `npm run dev`

---

## 3. Run the automated tests

With the virtual environment active, in the `backend` folder:
```cmd
python -m pytest -q
```
Expected: `62 passed`. Tests use a **separate database `recruitment_test`** (created automatically on the
same PostgreSQL server) and a stand-in for the Azure call (`tests/fake_ai.py`), so they run offline, never use
your Azure quota, and never touch `recruitment_db`.

Load test with 500 applications (through the real background worker):
```cmd
set LOAD_TEST_APPLICATIONS=500
python -m pytest tests/test_scalability.py -s
```

## 4. Azure AI Foundry settings (required)

1. In Azure AI Foundry, open your model deployment (e.g. GPT-5.4-mini) and note:
   the **endpoint**, **key**, **API version** and the **deployment name**.
2. In `backend\.env` set:
   ```
   AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com/
   AZURE_OPENAI_API_KEY=<your key>
   AZURE_OPENAI_API_VERSION=<api version>
   AZURE_OPENAI_DEPLOYMENT=<deployment name>
   ```
3. Restart the backend. The log shows `AI model: Azure deployment '<name>'` and `/api/health` shows `"ai_model"`.
   If any of the four values is missing, the backend refuses to start and names the missing setting.

If a value is wrong, screening runs are saved as **failed** with the reason (the app keeps working) and the
recruiter can press **Re-screen** after fixing `.env`. The key is never logged or shown.

---

## 5. Demo script (about 10 minutes)

Sample resumes and a sample job are in `sample_resumes/` (all fictional).

1. **Recruiter** logs in → **Jobs → + New job** → paste the sample job from `sample_resumes/sample_job.md`.
2. **Availability** → add three slots on the next few days.
3. **Candidate**: open a private browser window → **Sign up** → **Browse jobs** → apply with
   `02_strong_potential_marco_silva.docx`. Register two more candidates with the other resumes.
4. **Recruiter → Applications**: screening finishes in the background within seconds. Show the AI category,
   priority and the essentials column. Open Marco: show requirement findings **with resume quotes**,
   strengths, concerns, confidence. Point out "unclear" vs "not met".
5. **Re-screen** → a new run appears in Screening history; run #1 is still there.
6. **Proceed to interview** → slot suggestions appear → add meeting link → **Confirm**.
7. **Candidate → My interviews** → Accept. Show notifications on both sides.
8. **Missed interview + one follow-up:** to demo without waiting, schedule an interview, then in pgAdmin run
   `UPDATE interviews SET start_at = now() - interval '2 hours', end_at = now() - interval '1 hour' WHERE id = <id>;`
   The worker marks it **expired** within 5 minutes (or restart the backend: checks run at startup).
   The application page then shows Agent 3's advice and **one** follow-up offer. Try a second follow-up → refused.
9. **Dashboard** shows the counts; **Interviews → History** shows every event.

---

## 6. How it works (for your presentation)

```
React (Vite) ──HTTP + JWT──► FastAPI (one process)
                               ├─ Routers   check role, validate input (Pydantic)
                               ├─ Services  business rules, transactions (SQLAlchemy)
                               ├─ LangGraph one workflow, one thread per application
                               │    └─ 3 agents → Azure model via LangChain
                               └─ Worker thread: screening queue + interview time checks
                             PostgreSQL: app tables + LangGraph checkpoints
```

**Golden rule:** the database is the source of truth; the graph only coordinates. Python enforces every
status change, date check and limit; AI only analyses and advises.

| Agent | AI does | Python guarantees |
|---|---|---|
| 1. Resume screening | Report with requirement findings, quotes, strengths, concerns, confidence | Every quote verified against the resume; fake quotes removed; "missing" → unclear; every run saved as a new row |
| 2. Candidate intelligence + coordination | Category, priority, explanation; ranks free slots | Consistency rules; never rejects; only real, conflict-free slots; fallback if AI fails |
| 3. Interview tracking | Interprets a missed interview, recommends follow-up or close, drafts a message | Follow-up eligibility, exactly one follow-up (database constraint), no duplicate notifications |

**Workflow (7 nodes):** `screen_resume → recommend_candidate → recruiter_review ⏸ → suggest_slots →
confirm_slot ⏸ → wait_for_event ⏸ ⇄ track_interview`. ⏸ = pauses for a human or an event. Each pause is
saved in PostgreSQL (a *checkpoint*), so the workflow survives restarts and never repeats finished steps.

**Background work without Redis/Celery:** PostgreSQL is the queue. A worker thread claims at most 4
applications at a time with `FOR UPDATE SKIP LOCKED`; crashed work is retried up to 3 times and then marked
stalled for the recruiter. Every 5 minutes it expires unanswered invitations and flags overdue outcomes.

**Reliability features:** unique constraints against double booking, duplicate follow-ups and duplicate
notifications; row locks for every status change; an advisory lock so only one worker ever runs.

## 7. Database changes later

Tables are created automatically on startup (`create_all`), which never changes existing tables.
For any later structure change, write the SQL `ALTER TABLE` command, apply it in pgAdmin, update the model,
and record it in CONTRACTS.md section 11. Back up first (`pg_dump`) and never drop data without a reason.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `'uvicorn' is not recognized` | Activate the environment: `.venv\Scripts\activate` |
| `DATABASE_URL Field required` / `JWT_SECRET Field required` | `backend\.env` is missing or incomplete (step 2.3) |
| Health shows `"database":"unavailable"` | Wrong password/database in `.env`, or `recruitment_db` not created |
| Frontend says it cannot reach the backend | Window 1 is not running |
| Applications stay "Screening" | Check window 1 for errors; with Azure, check the `.env` values |
| "Another worker holds the lock" in the log | A second backend copy is running — close it |

**Password tips:** in `DATABASE_URL` write `@` as `%40`, `:` as `%3A`, `/` as `%2F`, `#` as `%23`, `%` as `%25`.

## 9. Known limitations

- The system cannot see whether a video call happened: the recruiter records *Completed* or *No-show*;
  only unanswered invitations expire automatically.
- If the server crashes after the AI answered but before saving, that AI call is repeated (CONTRACTS.md 5.6).
- One recruiter account; notifications are in-app only (no email/SMS); no calendar integration.
- Every screening calls your Azure deployment; there is no offline mode in the app (only the tests use a stand-in).
