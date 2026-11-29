# CONTRACTS.md — AI Recruitment Platform

This file is the **single agreed reference** for the database, statuses, AI outputs, workflow and API.
Code must match this file. If something needs to change, update this file first.

Version: 1.7

| Version | Change |
|---|---|
| 1.0 | Phase 1 approved |
| 1.1 | Corrected: worker concurrency and lifecycle, screening recovery and retry limits, re-screening consistency, interview time checks, database-driven workflow routing |
| 1.2 | Corrected: Agent 3 recommendation respected in follow-up routing (recruiter still decides), screening attempt counter definition, overdue-outcome check locking, AI repeat-call limitation documented |
| 1.3 | Health endpoint: response when the database is unreachable defined (503). No other changes. |
| 1.4 | Implementation details recorded: `slot_payload` added to workflow state; health response reports `ai_provider`; AI settings names (`AI_PROVIDER`, `AZURE_OPENAI_*`) defined. No table, column or endpoint changes. |
| 1.5 | `/auth/register` refuses logged-in users (403): only a visitor can create a candidate account. |
| 1.6 | Requirement change (approved by project owner): tier-1 employer experience is detected deterministically and used as a tie-breaker when sorting by priority. It never changes category, priority or findings. Added `recommendation.tier1_employers` and `ApplicationListItem.tier1_employers`. |
| 1.7 | Demo mode removed (owner decision): `AI_PROVIDER` setting deleted, the four `AZURE_OPENAI_*` settings are required, `/health` reports `ai_model` instead of `ai_provider`. Tests replace the Azure call with a stand-in in `tests/fake_ai.py`. |

---

## 1. General conventions

| Topic | Rule |
|---|---|
| Base URL | `http://localhost:8000/api` |
| Auth header | `Authorization: Bearer <access_token>` |
| IDs | Integers |
| Timestamps | ISO 8601 with timezone, stored and returned in **UTC** (e.g. `2026-12-01T09:30:00Z`). The frontend converts to local time. |
| Enum values | lowercase `snake_case` strings (e.g. `awaiting_review`) |
| Error codes | UPPERCASE (e.g. `SLOT_ALREADY_BOOKED`) |
| Pagination (query) | `page` (default 1), `page_size` (default 20, max 100) |
| Pagination (response) | `{ "items": [...], "total": 57, "page": 1, "page_size": 20 }` |
| Privacy | A candidate requesting another person's record gets **404**, not 403. |
| Enum storage | Stored as `VARCHAR` and validated by Python enums in `models/enums.py`. No native PostgreSQL enum types (they are hard to change without migrations). |

### 1.1 Standard error response

```json
{
  "error": {
    "code": "SLOT_ALREADY_BOOKED",
    "message": "This interview slot has already been booked.",
    "details": {}
  }
}
```

### 1.2 Error codes

| Code | HTTP | When |
|---|---|---|
| `VALIDATION_ERROR` | 422 | Request body or query is invalid |
| `UNAUTHORIZED` | 401 | Missing, invalid or expired token |
| `INVALID_CREDENTIALS` | 401 | Wrong email or password |
| `FORBIDDEN` | 403 | Wrong role, or inactive account |
| `NOT_FOUND` | 404 | Record does not exist or is not yours |
| `EMAIL_ALREADY_REGISTERED` | 409 | Register with existing email |
| `APPLICATION_ALREADY_EXISTS` | 409 | Candidate already applied to this job |
| `JOB_CLOSED` | 409 | Applying to a closed job |
| `FILE_TOO_LARGE` | 413 | Resume over 15 MB |
| `UNSUPPORTED_FILE_TYPE` | 415 | Not a real PDF or DOCX |
| `RESUME_UNREADABLE` | 422 | No usable text could be extracted |
| `INVALID_STATUS_TRANSITION` | 409 | Action not allowed in the current status |
| `SLOT_IN_PAST` | 422 | Availability slot starts in the past |
| `SLOT_OVERLAP` | 409 | New slot overlaps an existing active slot |
| `SLOT_NOT_AVAILABLE` | 409 | Slot inactive, in the past, or not found for booking |
| `SLOT_ALREADY_BOOKED` | 409 | Slot already has an active interview |
| `RESPONSE_DEADLINE_PASSED` | 409 | Candidate responds after interview start time |
| `INTERVIEW_NOT_STARTED` | 409 | Outcome recorded before interview start time |
| `FOLLOW_UP_LIMIT_REACHED` | 409 | Follow-up already used for this application |
| `FOLLOW_UP_NOT_ALLOWED` | 409 | Interview was not missed, or is not the latest interview |
| `AI_SERVICE_UNAVAILABLE` | 503 | AI failed and no fallback exists (rare) |
| `INTERNAL_ERROR` | 500 | Unexpected error (details logged on server only) |

---

## 2. Enums

| Enum | Values |
|---|---|
| `UserRole` | `candidate`, `recruiter` |
| `JobStatus` | `open`, `closed` |
| `EmploymentType` | `full_time`, `part_time`, `contract`, `internship` |
| `ExperienceLevel` | `entry`, `mid`, `senior` |
| `ApplicationStatus` | `submitted`, `screening`, `rescreen_requested`, `awaiting_review`, `on_hold`, `not_proceeding`, `interviewing`, `completed`, `closed` |
| `CandidateStage` (candidate view only) | `under_review`, `interview_stage`, `interview_completed`, `not_selected`, `closed` |
| `ScreeningStatus` | `succeeded`, `failed` |
| `RecommendationCategory` | `strong_direct_match`, `strong_potential`, `low_or_insufficient_evidence` |
| `ReviewPriority` | `high`, `medium`, `low` |
| `ReviewDecision` | `proceed`, `hold`, `do_not_proceed` |
| `RequirementStatus` | `met`, `partially_met`, `not_met`, `unclear` |
| `Confidence` | `high`, `medium`, `low` |
| `DimensionRating` | `strong`, `moderate`, `limited`, `unclear` |
| `InterviewAttemptType` | `initial`, `reschedule`, `follow_up` |
| `InterviewStatus` | `invited`, `accepted`, `declined`, `expired`, `completed`, `no_show`, `cancelled`, `rescheduled` |
| `InterviewResponse` | `accept`, `decline` |
| `InterviewOutcome` | `completed`, `no_show` |
| `EventActor` | `candidate`, `recruiter`, `system` |
| `TrackingAction` (Agent 3) | `offer_follow_up`, `close_application` |

Re-screening is **not** a `ReviewDecision`. It is a separate recruiter action (section 4.5).

### 2.1 Candidate stage mapping (candidates never see internal statuses or AI results)

| ApplicationStatus | CandidateStage |
|---|---|
| `submitted`, `screening`, `rescreen_requested`, `awaiting_review`, `on_hold` | `under_review` |
| `interviewing` | `interview_stage` |
| `completed` | `interview_completed` |
| `not_proceeding` | `not_selected` |
| `closed` | `closed` |

### 2.2 ApplicationStatus vs ScreeningStatus

| | `ApplicationStatus` | `ScreeningStatus` |
|---|---|---|
| Belongs to | One application (`applications.status`) | One finished screening run (`screening_results.status`) |
| Describes | Where the application is in its overall lifecycle | Whether that run's Agent 1 analysis succeeded or failed |
| Changes | Many times during the lifecycle | Never — written once when the run row is inserted |

Rules:
- A screening run row is inserted only **after** Agent 1 has finished (success or failure). There is no "running" row.
- "Screening in progress" is represented only by application status `submitted` / `rescreen_requested` (queued) or `screening` (claimed by the worker).
- A `failed` run does not block anything: the application still moves to `awaiting_review`, and the recruiter can re-screen.
- **Stalled screening** is not a status. It is derived: application status `screening` **and** `screening_attempts >= MAX_SCREENING_ATTEMPTS` (section 9.6).

---

## 3. Database tables

All tables are created by `Base.metadata.create_all()` on startup.
`create_all()` creates missing tables only — it never alters or drops. Structure changes are applied with manual SQL (see section 11).
Foreign keys use the default `ON DELETE RESTRICT` (no cascading deletes — history is never lost).
`created_at` / `updated_at` are `TIMESTAMPTZ` with default `now()`.

### 3.1 `users`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| email | VARCHAR(255) | NOT NULL, UNIQUE, stored lowercase |
| password_hash | VARCHAR(255) | NOT NULL (bcrypt) |
| role | VARCHAR(20) | NOT NULL, `UserRole` |
| full_name | VARCHAR(150) | NOT NULL |
| is_active | BOOLEAN | NOT NULL, default true |
| created_at, updated_at | TIMESTAMPTZ | |

### 3.2 `candidate_profiles` (created empty at registration)
| Column | Type | Rules |
|---|---|---|
| user_id | INTEGER PK, FK → users.id | one profile per candidate |
| phone | VARCHAR(30) | nullable |
| location | VARCHAR(150) | nullable |
| headline | VARCHAR(200) | nullable |
| years_experience | INTEGER | nullable, 0–60 |
| summary | TEXT | nullable |
| linkedin_url | VARCHAR(300) | nullable |
| updated_at | TIMESTAMPTZ | |

### 3.3 `jobs`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| title | VARCHAR(200) | NOT NULL |
| description | TEXT | NOT NULL |
| requirements | JSONB | NOT NULL, list of `{ "id": "R1", "text": "...", "is_essential": true }`, 1–20 items, at least 1 essential. IDs assigned by backend. |
| location | VARCHAR(150) | nullable |
| employment_type | VARCHAR(30) | NOT NULL |
| experience_level | VARCHAR(30) | NOT NULL |
| status | VARCHAR(20) | NOT NULL, default `open` |
| created_at, updated_at | TIMESTAMPTZ | |
| closed_at | TIMESTAMPTZ | nullable |

### 3.4 `applications`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| candidate_id | INTEGER FK → users.id | NOT NULL |
| job_id | INTEGER FK → jobs.id | NOT NULL |
| status | VARCHAR(30) | NOT NULL, default `submitted` |
| follow_up_count | INTEGER | NOT NULL, default 0, `CHECK (follow_up_count BETWEEN 0 AND 1)` |
| requested_screening_run | INTEGER | NOT NULL, default 1, `CHECK (requested_screening_run >= 1)` — the run number the current screening request must produce |
| screening_attempts | INTEGER | NOT NULL, default 0 — number of **processing attempts started** for the current requested run (incremented each time the worker claims it, maximum 3). Reset to 0 only when a new run is requested (section 4.5). See section 9.6. |
| screening_started_at | TIMESTAMPTZ | nullable — time of the latest worker claim (used for stuck detection) |
| last_screening_error | TEXT | nullable — last processing error (crash, database error, bug). AI result errors are stored on the run row instead. |
| created_at, updated_at | TIMESTAMPTZ | |

Constraints: `UNIQUE (candidate_id, job_id)`. Index on `(status, updated_at)` (used by the worker queue).
Workflow thread ID is derived, not stored: `"application-{id}"`.

### 3.5 `resumes`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| application_id | INTEGER FK → applications.id | NOT NULL, UNIQUE |
| original_filename | VARCHAR(255) | NOT NULL (display only) |
| stored_filename | VARCHAR(100) | NOT NULL, UNIQUE (random UUID + extension) |
| content_type | VARCHAR(100) | NOT NULL |
| size_bytes | INTEGER | NOT NULL, ≤ 15 728 640 |
| sha256 | CHAR(64) | NOT NULL |
| extracted_text | TEXT | NOT NULL |
| created_at | TIMESTAMPTZ | |

### 3.6 `screening_results` (one row per AI evaluation run — never overwritten)
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| application_id | INTEGER FK → applications.id | NOT NULL |
| run_number | INTEGER | NOT NULL — equals `applications.requested_screening_run` of the request that produced it |
| status | VARCHAR(20) | NOT NULL, `ScreeningStatus` (Agent 1 result) |
| job_snapshot | JSONB | NOT NULL — title, description, requirements used for this run |
| report | JSONB | nullable — Agent 1 `ScreeningReport` (section 5.1) |
| error_message | TEXT | nullable — set when status = `failed` |
| category | VARCHAR(40) | nullable — Agent 2A |
| priority | VARCHAR(10) | nullable — Agent 2A |
| recommendation | JSONB | nullable — Agent 2A `Recommendation` (section 5.2) |
| recommendation_error | TEXT | nullable — set if Agent 2A failed |
| model_name | VARCHAR(100) | NOT NULL |
| prompt_version | VARCHAR(20) | NOT NULL |
| created_at | TIMESTAMPTZ | |
| recommended_at | TIMESTAMPTZ | nullable |

Constraints: `UNIQUE (application_id, run_number)`.

Write rules (no duplicates, no repeated AI work):
- The row is inserted once Agent 1 has finished (success or failure). See section 2.2.
- Before calling Agent 1, the node checks whether a row already exists for `(application_id, requested_screening_run)`. If it does, that row is reused and Agent 1 is **not** called again.
- The `UNIQUE` constraint is the final safety net: if an insert conflicts, the existing row is used.
- Agent 2A columns are written once, only while both `recommendation` and `recommendation_error` are still null. Neither set of columns is edited afterwards.
- These rules guarantee no duplicate **saved** results. They do not guarantee that the AI is **called** only once (section 5.6).

### 3.7 `review_actions` (insert-only decision history)
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| application_id | INTEGER FK → applications.id | NOT NULL |
| screening_result_id | INTEGER FK → screening_results.id | nullable (the run the recruiter was looking at) |
| decision | VARCHAR(20) | NOT NULL, `ReviewDecision` |
| note | TEXT | nullable |
| created_at | TIMESTAMPTZ | |

Re-screen requests are not review decisions and are not stored here. They are traceable through `applications.requested_screening_run` and the run history in `screening_results`.

### 3.8 `interviewer_availability`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| start_at | TIMESTAMPTZ | NOT NULL |
| end_at | TIMESTAMPTZ | NOT NULL, `CHECK (end_at > start_at)` |
| is_active | BOOLEAN | NOT NULL, default true (soft delete) |
| created_at | TIMESTAMPTZ | |

Rules (service, inside a transaction): start in the future; duration 15–240 minutes; no overlap with other active slots.
"Booked" is derived: the slot has an interview in status `invited` or `accepted`.

### 3.9 `interviews`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| application_id | INTEGER FK → applications.id | NOT NULL |
| slot_id | INTEGER FK → interviewer_availability.id | NOT NULL |
| attempt_type | VARCHAR(20) | NOT NULL, `InterviewAttemptType` |
| previous_interview_id | INTEGER FK → interviews.id | nullable (links reschedules and follow-ups) |
| status | VARCHAR(20) | NOT NULL, default `invited` |
| start_at, end_at | TIMESTAMPTZ | NOT NULL (copied from slot) |
| meeting_details | TEXT | NOT NULL (link or location entered by recruiter) |
| invited_at | TIMESTAMPTZ | NOT NULL |
| responded_at | TIMESTAMPTZ | nullable |
| outcome_at | TIMESTAMPTZ | nullable |
| cancelled_at | TIMESTAMPTZ | nullable |
| cancel_reason | TEXT | nullable |
| outcome_notes | TEXT | nullable |
| ai_tracking_note | JSONB | nullable — Agent 3 `TrackingNote` (section 5.4). Written once (only while null). |
| created_at, updated_at | TIMESTAMPTZ | |

Partial unique indexes (created by `create_all()` from the model):

| Index | Definition | Protects against |
|---|---|---|
| `uq_interviews_active_slot` | `UNIQUE (slot_id) WHERE status IN ('invited','accepted')` | Double booking a slot |
| `uq_interviews_active_application` | `UNIQUE (application_id) WHERE status IN ('invited','accepted')` | Two active interviews for one application |
| `uq_interviews_one_follow_up` | `UNIQUE (application_id) WHERE attempt_type = 'follow_up'` | More than one follow-up |

### 3.10 `interview_events` (insert-only audit trail)
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| interview_id | INTEGER FK → interviews.id | NOT NULL |
| event_type | VARCHAR(30) | NOT NULL — `created`, `accepted`, `declined`, `expired`, `completed`, `no_show`, `cancelled`, `rescheduled`, `outcome_overdue`, `follow_up_created` |
| actor | VARCHAR(20) | NOT NULL, `EventActor` |
| from_status | VARCHAR(20) | nullable |
| to_status | VARCHAR(20) | nullable |
| details | JSONB | nullable |
| created_at | TIMESTAMPTZ | |

Partial unique index:

| Index | Definition | Protects against |
|---|---|---|
| `uq_interview_events_once` | `UNIQUE (interview_id, event_type) WHERE event_type IN ('expired','outcome_overdue')` | Duplicate events from the periodic checks |

The periodic checks insert these events with `ON CONFLICT DO NOTHING`.

### 3.11 `notifications`
| Column | Type | Rules |
|---|---|---|
| id | INTEGER PK | |
| user_id | INTEGER FK → users.id | NOT NULL |
| type | VARCHAR(40) | NOT NULL (section 8) |
| title | VARCHAR(200) | NOT NULL |
| message | TEXT | NOT NULL |
| link | VARCHAR(300) | nullable — frontend route, e.g. `/candidate/interviews` |
| is_read | BOOLEAN | NOT NULL, default false |
| dedupe_key | VARCHAR(200) | NOT NULL, UNIQUE |
| created_at | TIMESTAMPTZ | |
| read_at | TIMESTAMPTZ | nullable |

Inserted with `ON CONFLICT (dedupe_key) DO NOTHING` → the same notification can never be created twice.

### 3.12 LangGraph checkpoint tables
Created and managed by `langgraph-checkpoint-postgres` (`setup()` on startup). Not modelled in SQLAlchemy. Never edited manually.

---

## 4. Status transition rules (`services/status_rules.py`)

Every status change is checked against these tables. Anything else → `INVALID_STATUS_TRANSITION`.
Status changes are made with a row lock (`SELECT … FOR UPDATE`) or a conditional update (`… WHERE status = :expected`), so two simultaneous requests can never both succeed.

### 4.1 Application

| From | Allowed to | Triggered by | Condition |
|---|---|---|---|
| `submitted` | `screening` | worker (claim) | |
| `rescreen_requested` | `screening` | worker (claim) | |
| `screening` | `awaiting_review` | worker | Graph paused at `recruiter_review` **and** a run exists for `requested_screening_run` (section 9.5) |
| `screening` | `submitted` | worker (retry) | Processing failed, attempts < max, `requested_screening_run = 1` |
| `screening` | `rescreen_requested` | worker (retry) | Processing failed, attempts < max, `requested_screening_run > 1` |
| `screening` | `rescreen_requested` | recruiter (manual retry) | Screening is stalled (section 2.2) |
| `awaiting_review` | `rescreen_requested`, `on_hold`, `not_proceeding`, `interviewing` | recruiter | |
| `on_hold` | `rescreen_requested`, `not_proceeding`, `interviewing` | recruiter | |
| `interviewing` | `completed`, `closed` | recruiter / system | |
| `not_proceeding`, `completed`, `closed` | — (final) | | |

HOLD while already `on_hold` records a review action and keeps the status.
The worker only ever **claims** applications in `submitted` or `rescreen_requested`.

### 4.2 Interview

| From | Allowed to | Who | Condition |
|---|---|---|---|
| `invited` | `accepted`, `declined` | candidate | before `start_at` |
| `invited` | `expired` | system (worker) | at/after `start_at` |
| `invited`, `accepted` | `cancelled`, `rescheduled` | recruiter | any time before an outcome |
| `accepted` | `completed`, `no_show` | recruiter | at/after `start_at` |
| `declined`, `expired`, `completed`, `no_show`, `cancelled`, `rescheduled` | — (final) | | |

"Missed" = `expired` or `no_show`. "Pending" = `invited` or `accepted`.
`outcome_overdue` is an **event**, not a status. An overdue interview stays `accepted` (and pending) until the recruiter records `completed` or `no_show`. It is never marked missed automatically.

### 4.3 Effects on the application

These are applied by the service **in the same transaction** as the interview status change.

| Interview becomes | Application becomes |
|---|---|
| `completed` | `completed` |
| `declined` | `closed` |
| `cancelled` (without reschedule) | `closed` |
| `rescheduled` | stays `interviewing` (recruiter picks a new slot) |
| missed, follow-up still available | stays `interviewing` (recruiter offers follow-up or closes) |
| missed, follow-up already used | `closed` (system) |

### 4.4 Follow-up eligibility (deterministic Python)
All must be true:
1. Interview status is `expired` or `no_show`.
2. It is the latest interview of the application.
3. Application status is `interviewing`.
4. `applications.follow_up_count = 0`.

Creating the follow-up happens in **one transaction**: increment `follow_up_count` (CHECK ≤ 1) + insert interview (`attempt_type = follow_up`, unique index) + insert event + insert notification.

### 4.5 Re-screening (separate recruiter action)

- Endpoint: `POST /applications/{id}/rescreen` (section 7.6). It is not a `ReviewDecision` and creates no `review_actions` row.
- Allowed when the application is `awaiting_review`, `on_hold`, or stalled (`screening` with attempts exhausted).
- One transaction, with the application row locked:
  1. If a run already exists for `requested_screening_run`, increment `requested_screening_run` (new run). Otherwise keep it (retrying a stalled run that never produced a row).
  2. `screening_attempts = 0`, `last_screening_error = NULL`.
  3. Status → `rescreen_requested`.
- The worker then claims and processes it like any queued application (section 9.5).
- Earlier runs are never changed or deleted.

---

## 5. AI output schemas (`ai/structured_outputs.py`)

Evidence quotes are exact text copied from the resume, max 300 characters each.

### 5.1 Agent 1 — `ScreeningReport`
```json
{
  "summary": "string",
  "relevant_skills": [
    { "skill": "string", "category": "technical | domain | tool | soft", "evidence": ["quote"] }
  ],
  "relevant_experience": [
    { "role": "string", "organization": "string | null", "duration_text": "string | null",
      "relevance": "string", "evidence": ["quote"] }
  ],
  "projects": [
    { "name": "string", "description": "string", "technologies": ["string"],
      "relevance": "high | medium | low", "evidence": ["quote"] }
  ],
  "achievements": [ { "text": "string", "evidence": ["quote"] } ],
  "transferable_skills": [ { "skill": "string", "how_it_transfers": "string", "evidence": ["quote"] } ],
  "requirement_findings": [
    { "requirement_id": "R1", "requirement": "string", "is_essential": true,
      "status": "met | partially_met | not_met | unclear",
      "evidence": ["quote"], "reasoning": "string" }
  ],
  "strengths": ["string"],
  "concerns": ["string"],
  "confidence": "high | medium | low",
  "uncertainty_notes": ["string"],
  "overall_assessment": "string"
}
```

Added by Python after the AI call (`ai/grounding.py`):
```json
{
  "grounding": { "verified_quotes": 18, "removed_quotes": 2, "downgraded_findings": ["R4"] },
  "coverage": {
    "essential_total": 5, "essential_met": 3, "essential_partially_met": 1,
    "essential_not_met": 0, "essential_unclear": 1,
    "optional_total": 3, "optional_met": 1
  }
}
```

Grounding rules:
- A quote not found in the resume text (after normalising whitespace and case) is removed.
- A finding marked `met` or `partially_met` with no remaining evidence → downgraded to `unclear`.
- A finding marked `not_met` with no evidence → downgraded to `unclear` (missing ≠ absent).
- No keyword-match percentage is calculated anywhere.

### 5.2 Agent 2A — `Recommendation`
```json
{
  "category": "strong_direct_match | strong_potential | low_or_insufficient_evidence",
  "priority": "high | medium | low",
  "dimensions": {
    "technical_skills":       { "rating": "strong | moderate | limited | unclear", "reason": "string" },
    "relevant_experience":    { "rating": "...", "reason": "string" },
    "project_quality":        { "rating": "...", "reason": "string" },
    "domain_knowledge":       { "rating": "...", "reason": "string" },
    "transferable_skills":    { "rating": "...", "reason": "string" },
    "essential_requirements": { "rating": "...", "reason": "string" },
    "evidence_quality":       { "rating": "...", "reason": "string" }
  },
  "explanation": "string",
  "key_evidence": [ { "requirement_id": "R1 | null", "quote": "string" } ],
  "points_to_verify_in_interview": ["string"],
  "confidence": "high | medium | low"
}
```

Added by Python: `"consistency_adjustments": ["string"]` and `"tier1_employers": ["Microsoft", ...]`.

`tier1_employers` is detected by Python (`ai/grounding.py`, list `TIER1_EMPLOYERS`), never by the AI, from resume lines
that contain a year (job history) and from report organisations. Product mentions such as "Microsoft Excel" or
"Google Sheets" are ignored. It is **only** used as a tie-breaker when sorting by priority (section 7.5).
Rule: if any essential requirement is `not_met`, category cannot be `strong_direct_match` → changed to `strong_potential` and the change is recorded.
No category ever rejects a candidate.

### 5.3 Agent 2B — slot suggestion (AI output)
```json
{ "suggestions": [ { "slot_id": 12, "rank": 1, "reason": "string" } ] }
```
Rules: max 3; every `slot_id` must be in the valid free-slot list Python supplied; invalid IDs are dropped.
Fallback (AI fails or returns nothing valid): the 3 earliest free slots, `source = "fallback"`.

### 5.4 Agent 3 — `TrackingNote` (only for missed interviews)
```json
{
  "situation_summary": "string",
  "recommended_action": "offer_follow_up | close_application",
  "reason": "string",
  "draft_message_to_candidate": "string | null",
  "follow_up_eligible": true,
  "source": "ai | fallback"
}
```
`follow_up_eligible` is set by Python (section 4.4), never by the AI. If the AI recommends `offer_follow_up` but eligibility is false, Python overrides to `close_application`.

What the recommendation does (and does not do):

| Python eligibility | Agent 3 recommends | Workflow (section 6.3) | Recruiter can |
|---|---|---|---|
| eligible | `offer_follow_up` | Prepares follow-up slot suggestions | Book the follow-up, or close |
| eligible | `close_application` | Prepares **no** suggestions; shows the recommendation | Close, or override with refresh to get follow-up suggestions, then book |
| not eligible | `close_application` (forced) | Application already closed by the service | — |

- The recommendation is **advice**. It decides only whether follow-up slot suggestions are prepared automatically.
- It never creates a follow-up, never closes an application, and never blocks the recruiter: `POST /interviews/{id}/follow-up` is allowed whenever Python eligibility holds.
- The fallback note (AI failed) recommends `offer_follow_up` when eligible, otherwise `close_application`.

### 5.5 AI failure handling (inside each agent call)

| Failure | Handling |
|---|---|
| Timeout, rate limit (429), server error (5xx) | Retry up to `AI_MAX_RETRIES` (2) with a short increasing wait |
| Malformed or invalid structured output | Retry once |
| Still failing after retries | Agent 1 → insert run with `status = failed` + `error_message`. Agent 2A → set `recommendation_error`. Agent 2B → fallback slots. Agent 3 → fallback note (`source = fallback`, action decided by eligibility). |

AI failures are **expected outcomes**, not crashes: they never raise out of the graph. A screening attempt that ends with a failed run is a **completed** attempt, so it never causes another processing attempt (section 9.6).

### 5.6 Repeated AI calls — what is and is not guaranteed

**Guaranteed:** at most one saved result per item.

| Item | Protection |
|---|---|
| Screening run | `UNIQUE (application_id, run_number)` + reuse check before Agent 1 (section 3.6) |
| Agent 2A recommendation | Written only while its columns are null |
| Agent 3 tracking note | Written only while `ai_tracking_note` is null |
| Completed graph steps | Checkpoint: finished nodes are not re-run |

**Not guaranteed:** that each AI call happens exactly once.

A node's result is only protected once it has been **saved** (database commit) and **checkpointed**. If the process crashes after the AI has answered but before the result is saved, that answer is lost. The next attempt calls the AI again.

| Agent | Window where a repeat call can happen |
|---|---|
| Agent 1 | After the AI responds, before the run row is committed |
| Agent 2A | After the AI responds, before its columns are committed |
| Agent 2B | Any time before the `confirm_slot` checkpoint (suggestions are not stored in tables, so a refresh also calls it again) |
| Agent 3 | After the AI responds, before the note is committed |

Consequences:
- Extra AI cost and time for that item. The repeated answer may also differ from the lost one, but only one answer is ever saved and shown.
- The internal retries in section 5.5 are separate from this. They are deliberate repeat calls after a failed response.
- This is a normal limitation of calling an external service. Removing it would need extra infrastructure, which we are not adding.

---

## 6. LangGraph workflow

One compiled graph. One thread per application: `thread_id = "application-{application_id}"`.
Checkpointer: PostgreSQL (`langgraph-checkpoint-postgres`).

**Main rule: routing decisions are read from the database, not from graph state or resume values.**
Why:
1. The database stays the only source of truth.
2. If a resume is lost (crash or error after the database change was committed), the next wake-up of the thread reads the database and continues correctly.
3. Re-screening needs no special decision value.

**One exception:** the recruiter's `refresh` request, which explicitly asks for slot suggestions. It is remembered in state as `slots_requested`. Even then, Python checks the database to confirm that a slot is needed and allowed. If a refresh is lost, the recruiter simply clicks refresh again.

### 6.1 State (`ai/workflow/state.py`) — IDs and one flag
```python
class WorkflowState(TypedDict):
    application_id: int
    screening_result_id: int | None   # run produced by the latest screening
    slot_purpose: str | None          # initial | reschedule | follow_up
    current_interview_id: int | None  # latest interview the graph has seen
    slots_requested: bool             # recruiter pressed refresh; cleared by suggest_slots
    slot_payload: dict | None         # suggestions shown at the confirm_slot pause
```
`slot_payload` is stored in state (not computed in `confirm_slot`) because an interrupt node re-runs from its first line on resume: computing suggestions there would call the AI again on every resume.

### 6.2 Nodes

| # | Node | Type | Does |
|---|---|---|---|
| 1 | `screen_resume` | AI + DB | If a run already exists for `requested_screening_run`, reuse it. Otherwise run Agent 1 (with retries, section 5.5), grounding, and insert the run (succeeded or failed). |
| 2 | `recommend_candidate` | AI + DB | Skip if the run failed or Agent 2A columns are already filled. Otherwise run Agent 2A and write its columns once. Does **not** change application status. |
| 3 | `recruiter_review` | ⏸ interrupt | Waits. After resume, routes by application status. |
| 4 | `suggest_slots` | Python + AI | Works out the purpose from the database. Normally finds free slots and ranks them with Agent 2B (with fallback). **Exception:** for a follow-up where Agent 3 recommended `close_application` and `slots_requested` is false, it skips slot ranking and returns empty suggestions plus the recommendation. Clears `slots_requested`. No database writes. |
| 5 | `confirm_slot` | ⏸ interrupt | Waits for interview created, close or refresh. Sets `slots_requested = true` if the resume action is `refresh`. |
| 6 | `wait_for_event` | ⏸ interrupt | Waits for an interview event. Sets `slots_requested = true` if the resume action is `refresh`. |
| 7 | `track_interview` | Python + AI | Reads the application and its latest interview. If that interview is missed and has no `ai_tracking_note`, runs Agent 3 and saves the note (only while null). Then routes. |

All database changes caused by people or by time (review decisions, interview creation, responses, outcomes, expiry, closing) are made by **services**, in a transaction, **before** the graph is resumed.
Interrupt nodes contain **only** the `interrupt()` call and the `slots_requested` state update — no database writes — because LangGraph re-runs a paused node from its first line when resumed.

### 6.3 Routing

```
START → screen_resume → recommend_candidate → recruiter_review ⏸

recruiter_review (after resume) reads application.status:
    screening        → screen_resume        (re-screen claimed by the worker)
    interviewing     → suggest_slots        (purpose = initial)
    not_proceeding   → END
    anything else    → recruiter_review     (pause again)

suggest_slots → confirm_slot ⏸

confirm_slot   (after resume) → track_interview
wait_for_event (after resume) → track_interview

track_interview reads the application, its latest interview and the Agent 3 note:
    application completed / closed / not_proceeding  → END
    latest interview invited or accepted             → wait_for_event
    no interview yet                                 → suggest_slots (initial)
    latest interview rescheduled                     → suggest_slots (reschedule)
    latest interview missed AND follow-up eligible:
        Agent 3 recommends offer_follow_up           → suggest_slots (follow_up, with slot ranking)
        Agent 3 recommends close_application         → suggest_slots (follow_up, no slot ranking
                                                         unless slots_requested) → confirm_slot ⏸
    anything else                                    → wait_for_event (pause safely, log a warning)
```

Python remains the authority: eligibility comes from section 4.4, and every status change is made by a service. Agent 3's recommendation only chooses between "prepare follow-up suggestions" and "show the close recommendation and wait". In both cases the workflow pauses at `confirm_slot`, and nothing happens until the recruiter acts:
- `POST /interviews/{id}/follow-up` books the follow-up (allowed whenever eligible).
- `POST /applications/{id}/close` closes the application.
- `POST /applications/{id}/slot-suggestions/refresh` overrides a close recommendation and prepares follow-up suggestions.

Examples:
- Missed + not eligible: the service already closed the application, so `track_interview` writes the Agent 3 note and routes to END.
- Missed + eligible + Agent 3 recommends closing: `confirm_slot` shows empty suggestions with the recommendation. Pressing refresh → `track_interview` → `suggest_slots` with `slots_requested = true` → ranked follow-up slots.
- Refresh with no free slots: `confirm_slot` → `track_interview` → no active interview → `suggest_slots` again.

### 6.4 Interrupt payloads and resume values

Resume values are **wake-up signals**. They are logged but not used for routing. The only exception is `refresh`, which sets `slots_requested` (section 6.1).

| Interrupt node | Payload (what the API can read) | Resume value |
|---|---|---|
| `recruiter_review` | `{ "type": "review", "screening_result_id": 7 }` | `{ "action": "review_decision" }` (API, after proceed / do_not_proceed) or `{ "action": "rescreen" }` (worker) |
| `confirm_slot` | `{ "type": "confirm_slot", "purpose": "follow_up", "source": "ai \| fallback \| none", "generated_at": "...", "suggestions": [ { "slot_id": 12, "start_at": "...", "end_at": "...", "rank": 1, "reason": "..." } ], "tracking_recommendation": { "recommended_action": "close_application", "reason": "..." } \| null, "message": "string \| null" }` | `{ "action": "interview_created" \| "close" \| "refresh" }` |
| `wait_for_event` | `{ "type": "interview_event", "interview_id": 31 }` | `{ "event": "accepted" \| "declined" \| "expired" \| "completed" \| "no_show" \| "cancelled" \| "rescheduled" \| "resync", "interview_id": 31 }` |

### 6.5 Who starts or resumes the graph

| Trigger | Who | Graph call |
|---|---|---|
| Claimed application, no checkpoint yet | worker | Start the thread |
| Claimed application, thread stopped mid-run (crash) | worker | Continue from the last checkpoint |
| Claimed application, paused at `recruiter_review`, run for `requested_screening_run` not yet produced | worker | Resume `{ "action": "rescreen" }` |
| Claimed application, paused at `recruiter_review`, run already produced | worker | No graph call — only set `awaiting_review` |
| Review: `proceed` / `do_not_proceed` | API | Resume `review_decision` |
| Review: `hold` | — | No resume (the graph is already paused at `recruiter_review`) |
| Interview created / follow-up created / close / refresh | API | Resume `confirm_slot` action |
| Candidate accept / decline | API | Resume event |
| Recruiter outcome / cancel / reschedule | API | Resume event |
| Invitation expired | worker | Resume `expired` |
| Missed interview still without an AI note | worker (resync, 9.10) | Resume `resync` |

Rules:
1. **Database first.** The service commits the change, then the graph is resumed.
2. **Only the request that actually changed the database resumes the graph.** A repeat that changes nothing (e.g. accepting twice) does not resume.
3. **A graph failure after a successful database change never turns the request into an error.** The change stays, the error is logged, and the response uses its normal format, with `slot_suggestions: null` or a `message` where relevant. The next wake-up (refresh, next event, or worker resync) brings the graph back in line, because routing reads the database.
4. **Two resumes of the same thread do not run at the same time.** Row locks let only one request win each change, the worker only processes threads it has claimed, and the resync check waits `MISSED_RESYNC_DELAY_MINUTES` after a change before acting.

---

## 7. API endpoints

Role key: **Public** (no token), **C** (candidate), **R** (recruiter), **Any** (any logged-in user).

### 7.1 Health
| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/health` | Public | `200 { "status": "ok", "database": "ok", "ai_model": "azure:<deployment>" }`, or `503 { "status": "degraded", "database": "unavailable", "ai_model": "..." }` when PostgreSQL cannot be reached |

### 7.2 Auth
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| POST | `/auth/register` | Public (not logged in) | `RegisterRequest` | `201 UserOut` | `EMAIL_ALREADY_REGISTERED`, `VALIDATION_ERROR`, `FORBIDDEN` (a logged-in user calls it) |
| POST | `/auth/login` | Public | `LoginRequest` | `200 TokenOut` | `INVALID_CREDENTIALS`, `FORBIDDEN` |
| GET | `/auth/me` | Any | — | `200 UserOut` | `UNAUTHORIZED` |

```json
// RegisterRequest (role is always candidate)
{ "email": "a@b.com", "password": "min 8 chars", "full_name": "string" }
// LoginRequest
{ "email": "a@b.com", "password": "string" }
// TokenOut
{ "access_token": "jwt", "token_type": "bearer", "expires_in": 28800, "user": UserOut }
// UserOut
{ "id": 1, "email": "a@b.com", "full_name": "string", "role": "candidate", "created_at": "..." }
```
JWT: HS256, claims `sub` (user id as string), `role`, `exp`. Lifetime 8 hours. No refresh tokens.

### 7.3 Candidates
| Method | Path | Role | Request | Response |
|---|---|---|---|---|
| GET | `/candidates/me` | C | — | `200 CandidateProfileOut` |
| PUT | `/candidates/me` | C | `CandidateProfileUpdate` | `200 CandidateProfileOut` |

```json
// CandidateProfileUpdate (all optional)
{ "full_name": "string", "phone": "string", "location": "string", "headline": "string",
  "years_experience": 3, "summary": "string", "linkedin_url": "https://..." }
// CandidateProfileOut
{ "user_id": 5, "email": "...", "full_name": "...", "phone": "...", "location": "...",
  "headline": "...", "years_experience": 3, "summary": "...", "linkedin_url": "...", "updated_at": "..." }
```

### 7.4 Jobs
| Method | Path | Role | Request | Response | Notes / Errors |
|---|---|---|---|---|---|
| GET | `/jobs` | Public / C / R | query: `status` (R only), `search`, `page`, `page_size` | `200 Page[JobOut]` | Public/C see `open` only |
| GET | `/jobs/{id}` | Public / C / R | — | `200 JobOut` | Closed job → 404 for Public/C |
| POST | `/jobs` | R | `JobCreate` | `201 JobOut` | `VALIDATION_ERROR` |
| PATCH | `/jobs/{id}` | R | `JobUpdate` | `200 JobOut` | Existing screening runs keep their snapshot |
| POST | `/jobs/{id}/close` | R | — | `200 JobOut` | Already closed → `INVALID_STATUS_TRANSITION` |

```json
// JobCreate
{ "title": "string", "description": "string", "location": "string | null",
  "employment_type": "full_time", "experience_level": "mid",
  "requirements": [ { "text": "Python backend development", "is_essential": true } ] }
// JobUpdate: same fields, all optional
// JobOut
{ "id": 3, "title": "...", "description": "...", "location": "...", "employment_type": "full_time",
  "experience_level": "mid", "requirements": [ { "id": "R1", "text": "...", "is_essential": true } ],
  "status": "open", "created_at": "...", "updated_at": "...", "closed_at": null,
  "application_count": 12 }   // application_count: recruiter only, null for others
```

### 7.5 Applications
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| POST | `/applications` | C | multipart: `job_id` (int), `resume` (file) | `201 ApplicationCandidateView` | `JOB_CLOSED`, `APPLICATION_ALREADY_EXISTS`, `FILE_TOO_LARGE`, `UNSUPPORTED_FILE_TYPE`, `RESUME_UNREADABLE`, `NOT_FOUND` |
| GET | `/applications/mine` | C | query: `page`, `page_size` | `200 Page[ApplicationCandidateView]` | |
| GET | `/applications/mine/{id}` | C | — | `200 ApplicationCandidateView` | `NOT_FOUND` |
| GET | `/applications` | R | query: `job_id`, `status`, `category`, `priority`, `search` (name/email), `sort` (`newest` \| `oldest` \| `priority`), `page`, `page_size` | `200 Page[ApplicationListItem]` | |
| GET | `/applications/{id}` | R | — | `200 ApplicationDetail` | `NOT_FOUND` |
| GET | `/applications/{id}/resume` | R, owner C | — | `200` file stream (`Content-Disposition: attachment`) | `NOT_FOUND` |

Upload validation: extension `.pdf` / `.docx`; file signature (`%PDF-` or ZIP containing `word/document.xml`); size ≤ 15 MB; extracted text ≥ 100 non-whitespace characters.
Sort `priority`: high → medium → low → none; within the same priority, candidates with tier-1 employer experience
first; then oldest application first. The AI category and priority themselves are never affected.

A new application starts with `status = submitted`, `requested_screening_run = 1`, `screening_attempts = 0`. The request returns immediately; the worker screens it in the background.

```json
// ApplicationCandidateView (no AI data)
{ "id": 21, "job": { "id": 3, "title": "..." }, "stage": "under_review",
  "resume_filename": "my_cv.pdf", "created_at": "...", "updated_at": "..." }

// ApplicationListItem (recruiter)
{ "id": 21, "candidate": { "id": 5, "full_name": "...", "email": "..." },
  "job": { "id": 3, "title": "..." }, "status": "awaiting_review",
  "category": "strong_potential", "priority": "high",
  "latest_screening_status": "succeeded",     // null until the first run exists
  "essential_coverage": "3/5",
  "tier1_employers": ["Microsoft"],           // [] when none detected
  "created_at": "...", "updated_at": "..." }

// ApplicationDetail (recruiter)
{ "id": 21, "status": "awaiting_review", "follow_up_count": 0,
  "candidate": CandidateProfileOut, "job": JobOut,
  "resume": { "original_filename": "...", "size_bytes": 182000, "uploaded_at": "..." },
  "latest_screening": ScreeningResultOut | null,
  "screening_run_count": 2,
  "screening_state": { "requested_run": 2, "attempts": 1, "max_attempts": 3,
                       "stalled": false, "last_error": null },
  "reviews": [ReviewActionOut],
  "interviews": [InterviewOut],
  "pending_step": "screening | review | confirm_slot | interview_event | none",
  "created_at": "...", "updated_at": "..." }
```

`pending_step` is derived from the database:

| Application status | `pending_step` |
|---|---|
| `submitted`, `rescreen_requested`, `screening` | `screening` |
| `awaiting_review`, `on_hold` | `review` |
| `interviewing` with an active (`invited`/`accepted`) interview | `interview_event` |
| `interviewing` without an active interview | `confirm_slot` |
| `not_proceeding`, `completed`, `closed` | `none` |

### 7.6 Screening
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| GET | `/applications/{id}/screenings` | R | — | `200 [ScreeningResultSummary]` (newest first) | `NOT_FOUND` |
| GET | `/screenings/{id}` | R | — | `200 ScreeningResultOut` | `NOT_FOUND` |
| POST | `/applications/{id}/rescreen` | R | — | `202 { "application_id": 21, "status": "rescreen_requested", "requested_run": 3 }` | `INVALID_STATUS_TRANSITION`, `NOT_FOUND` |

Re-screen rules are in section 4.5. It is allowed from `awaiting_review`, `on_hold`, or stalled screening. It does not create a review action.

```json
// ScreeningResultSummary
{ "id": 7, "run_number": 2, "status": "succeeded", "category": "strong_potential",
  "priority": "high", "confidence": "medium", "created_at": "..." }
// ScreeningResultOut
{ "id": 7, "application_id": 21, "run_number": 2, "status": "succeeded",
  "job_snapshot": { ... }, "report": ScreeningReport | null, "error_message": null,
  "category": "...", "priority": "...", "recommendation": Recommendation | null,
  "recommendation_error": null, "model_name": "...", "prompt_version": "v1",
  "created_at": "...", "recommended_at": "..." }
```

### 7.7 Reviews
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| POST | `/applications/{id}/review` | R | `ReviewCreate` | `200 ReviewResult` | `INVALID_STATUS_TRANSITION`, `NOT_FOUND` |

Allowed only from `awaiting_review` or `on_hold`. While screening or re-screening is in progress → `INVALID_STATUS_TRANSITION`.

```json
// ReviewCreate
{ "decision": "proceed | hold | do_not_proceed", "note": "string | null" }
// ReviewResult
{ "review": ReviewActionOut, "application_status": "interviewing",
  "slot_suggestions": SlotSuggestionsOut | null }   // filled when decision = proceed
// ReviewActionOut
{ "id": 4, "decision": "proceed", "note": "...", "screening_result_id": 7, "created_at": "..." }
```

Decision effects:
- `proceed`: status → `interviewing`, then the graph is resumed and slot suggestion runs in the same request (one AI call with a ~20 s timeout, then fallback). The frontend shows a loading state. If the graph step fails, the response still returns 200 with `slot_suggestions: null`; the recruiter uses refresh (section 7.9).
- `hold`: status → `on_hold`. No graph resume.
- `do_not_proceed`: status → `not_proceeding`, and the candidate gets a neutral in-app notification. The graph is resumed and ends.

### 7.8 Availability
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| GET | `/availability` | R | query: `from`, `to`, `include_inactive` (default false) | `200 [AvailabilityOut]` | |
| POST | `/availability` | R | `AvailabilityCreate` | `201 AvailabilityOut` | `SLOT_IN_PAST`, `SLOT_OVERLAP`, `VALIDATION_ERROR` |
| DELETE | `/availability/{id}` | R | — | `204` (soft delete) | `SLOT_ALREADY_BOOKED`, `NOT_FOUND` |

```json
// AvailabilityCreate
{ "start_at": "2026-12-03T05:30:00Z", "end_at": "2026-12-03T06:30:00Z" }
// AvailabilityOut
{ "id": 12, "start_at": "...", "end_at": "...", "is_active": true,
  "is_booked": false, "booked_interview_id": null, "created_at": "..." }
```

### 7.9 Scheduling
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| GET | `/applications/{id}/slot-suggestions` | R | — | `200 SlotSuggestionsOut` | `INVALID_STATUS_TRANSITION` (not waiting for a slot) |
| POST | `/applications/{id}/slot-suggestions/refresh` | R | — | `200 SlotSuggestionsOut` | same |
| POST | `/applications/{id}/interviews` | R | `InterviewCreate` | `201 InterviewOut` | `SLOT_NOT_AVAILABLE`, `SLOT_ALREADY_BOOKED`, `INVALID_STATUS_TRANSITION` |
| POST | `/applications/{id}/close` | R | `{ "reason": "string \| null" }` | `200 ApplicationDetail` | `INVALID_STATUS_TRANSITION` |

```json
// SlotSuggestionsOut (read from the graph's confirm_slot interrupt)
{ "application_id": 21, "purpose": "initial | reschedule | follow_up",
  "source": "ai | fallback | none",            // none = no ranking was done (see below)
  "generated_at": "...", "suggestions": [ { "slot_id": 12, "start_at": "...", "end_at": "...",
  "rank": 1, "reason": "..." } ],
  "tracking_recommendation": { "recommended_action": "offer_follow_up | close_application",
                               "reason": "string" } | null,   // follow_up purpose only
  "message": "string | null" }   // e.g. "No free slots. Add availability, then refresh."
                                 // or "Agent 3 recommends closing. Close, or refresh to get follow-up slots."
// InterviewCreate (any valid free slot may be chosen, not only suggested ones)
{ "slot_id": 12, "meeting_details": "Teams link or office address" }
```

- Slot-suggestion endpoints are allowed when the application is `interviewing` with no active interview (`pending_step = confirm_slot`).
- Refresh also re-syncs the workflow: it wakes the thread, which reads the database and produces fresh suggestions (section 6.3). It is the recovery path whenever suggestions are missing.
- Refresh is also how the recruiter **overrides** an Agent 3 `close_application` recommendation: it prepares follow-up slot suggestions, provided Python eligibility still holds. Nothing is booked until the recruiter calls the follow-up endpoint.
- Additions in v1.2 (additive only): `source` value `none` and the `tracking_recommendation` field.
- `POST /applications/{id}/interviews` handles `initial` and `reschedule` (the service decides the attempt type from the latest interview). Follow-ups use section 7.10.

### 7.10 Interviews
| Method | Path | Role | Request | Response | Errors |
|---|---|---|---|---|---|
| GET | `/interviews` | R | query: `status`, `pending` (bool), `missed` (bool), `from`, `to`, `application_id`, `page`, `page_size` | `200 Page[InterviewOut]` | |
| GET | `/interviews/{id}` | R | — | `200 InterviewDetail` | `NOT_FOUND` |
| GET | `/interviews/mine` | C | query: `pending` (bool) | `200 [InterviewCandidateView]` | |
| POST | `/interviews/{id}/respond` | C (owner) | `{ "response": "accept \| decline" }` | `200 InterviewCandidateView` | `RESPONSE_DEADLINE_PASSED`, `INVALID_STATUS_TRANSITION`, `NOT_FOUND` |
| POST | `/interviews/{id}/outcome` | R | `{ "outcome": "completed \| no_show", "notes": "string \| null" }` | `200 InterviewDetail` | `INTERVIEW_NOT_STARTED`, `INVALID_STATUS_TRANSITION` |
| POST | `/interviews/{id}/cancel` | R | `{ "reason": "string" }` | `200 InterviewDetail` | `INVALID_STATUS_TRANSITION` |
| POST | `/interviews/{id}/reschedule` | R | `{ "reason": "string" }` | `200 SlotSuggestionsOut` | `INVALID_STATUS_TRANSITION` |
| POST | `/interviews/{id}/follow-up` | R | `{ "slot_id": 14, "meeting_details": "string" }` | `201 InterviewOut` | `FOLLOW_UP_LIMIT_REACHED`, `FOLLOW_UP_NOT_ALLOWED`, `SLOT_ALREADY_BOOKED`, `SLOT_NOT_AVAILABLE` |

Repeating the same candidate response (e.g. `accept` twice) returns 200 with no change and no graph resume. The opposite response after answering → `INVALID_STATUS_TRANSITION`.
`outcome = no_show` creates the `interview_missed` notification (and closes the application if no follow-up is available) in the same transaction (section 4.3).
`follow-up` depends only on Python eligibility (section 4.4), not on Agent 3's recommendation. The recruiter always makes the final decision.
`outcome`, `cancel`, `reschedule` and `respond` lock the interview row (`SELECT … FOR UPDATE`) and re-check its status before changing it. The worker's time checks do the same (sections 9.8–9.9), so a person and the worker can never both change the same interview.
If `reschedule` succeeds but the graph step fails, the response returns 200 with empty `suggestions` and a `message` pointing to refresh.

```json
// InterviewOut
{ "id": 31, "application_id": 21, "candidate": { "id": 5, "full_name": "..." },
  "job": { "id": 3, "title": "..." }, "attempt_type": "initial", "previous_interview_id": null,
  "status": "accepted", "start_at": "...", "end_at": "...", "meeting_details": "...",
  "invited_at": "...", "responded_at": "...", "outcome_at": null, "cancelled_at": null,
  "follow_up_eligible": false, "outcome_overdue": false }
// InterviewDetail = InterviewOut + 
{ "cancel_reason": null, "outcome_notes": null, "ai_tracking_note": TrackingNote | null,
  "events": [ { "id": 1, "event_type": "created", "actor": "recruiter",
                "from_status": null, "to_status": "invited", "details": {}, "created_at": "..." } ] }
// InterviewCandidateView (no AI note, no internal notes)
{ "id": 31, "job": { "id": 3, "title": "..." }, "attempt_type": "initial", "status": "invited",
  "start_at": "...", "end_at": "...", "meeting_details": "...", "invited_at": "...",
  "responded_at": null, "can_respond": true }
```
`outcome_overdue` is true when the interview is `accepted` and an `outcome_overdue` event exists.

### 7.11 Notifications (always the caller's own)
| Method | Path | Role | Request | Response |
|---|---|---|---|---|
| GET | `/notifications` | Any | query: `unread_only`, `page`, `page_size` | `200 Page[NotificationOut]` |
| GET | `/notifications/unread-count` | Any | — | `200 { "unread": 3 }` |
| POST | `/notifications/{id}/read` | Any | — | `200 NotificationOut` (`NOT_FOUND` if not yours) |
| POST | `/notifications/read-all` | Any | — | `200 { "updated": 3 }` |

```json
// NotificationOut
{ "id": 9, "type": "interview_invited", "title": "...", "message": "...",
  "link": "/candidate/interviews", "is_read": false, "created_at": "...", "read_at": null }
```

### 7.12 Dashboard
| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/dashboard/recruiter` | R | `200 RecruiterDashboardOut` |

```json
{ "jobs": { "open": 4, "closed": 2 },
  "applications": { "total": 120,
    "by_status": { "awaiting_review": 30, "...": 0 },
    "by_category": { "strong_direct_match": 12, "strong_potential": 25, "low_or_insufficient_evidence": 40 },
    "by_priority": { "high": 15, "medium": 30, "low": 32 },
    "screening_queued": 8, "screening_in_progress": 4,
    "screening_failed": 2, "screening_stalled": 0 },
  "interviews": { "upcoming_7_days": 6, "pending_responses": 3,
    "missed_awaiting_action": 1, "outcome_overdue": 1 } }
```

| Field | Meaning |
|---|---|
| `screening_queued` | Status `submitted` or `rescreen_requested` |
| `screening_in_progress` | Status `screening` and not stalled |
| `screening_failed` | Applications whose latest run has `status = failed` |
| `screening_stalled` | Status `screening` and attempts exhausted (section 2.2) |
| `outcome_overdue` | `accepted` interviews with an `outcome_overdue` event |

Candidate dashboard uses `/applications/mine`, `/interviews/mine` and `/notifications` — no separate endpoint.

---

## 8. Notifications and duplicate keys

| Type | Recipient | Dedupe key | Created when |
|---|---|---|---|
| `application_received` | candidate | `application:{id}:received` | Application submitted |
| `screening_failed` | recruiter | `screening:{screening_id}:failed` | A run was saved with `status = failed` (sent by the worker when moving to `awaiting_review`) |
| `screening_stalled` | recruiter | `application:{id}:screening_stalled:{requested_run}` | Screening attempts exhausted (section 9.6) |
| `application_not_selected` | candidate | `application:{id}:not_selected` | Recruiter chose do_not_proceed |
| `interview_invited` | candidate | `interview:{id}:invited` | Interview created (initial / reschedule) |
| `follow_up_invited` | candidate | `interview:{id}:invited` | Follow-up interview created |
| `interview_accepted` | recruiter | `interview:{id}:accepted` | Candidate accepted |
| `interview_declined` | recruiter | `interview:{id}:declined` | Candidate declined |
| `interview_cancelled` | candidate | `interview:{id}:cancelled` | Recruiter cancelled |
| `interview_rescheduled` | candidate | `interview:{id}:rescheduled` | Recruiter rescheduled |
| `interview_missed` | recruiter | `interview:{id}:missed` | Expired (worker) or no-show (recruiter), in the same transaction as the status change |
| `outcome_overdue` | recruiter | `interview:{id}:outcome_overdue` | End + 30 min, no outcome (worker) |
| `application_closed` | candidate | `application:{id}:closed` | Application closed |

---

## 9. Background worker (`app/worker.py`)

### 9.1 What it is
- **One worker loop thread** plus **at most `SCREENING_MAX_PARALLEL` (4) screening task threads**.
- Standard library only (`threading`). No in-memory queue: **PostgreSQL is the queue**, and the worker only claims as many applications as it can start immediately.
- The list of running tasks is kept and changed only by the worker loop thread, so it needs no locking.

### 9.2 Lifecycle (FastAPI lifespan)

**Startup** (in `main.py` lifespan):
1. `Base.metadata.create_all()` and the checkpointer `setup()`.
2. If `WORKER_ENABLED`, call `start_worker()`:
   - If the worker loop is already running in this process, do nothing (a module-level guard prevents duplicate startup).
   - Otherwise start the worker loop thread (daemon).
3. The worker loop first acquires a PostgreSQL **advisory lock** (`pg_try_advisory_lock` with a fixed number) on its own dedicated connection, held for its whole life. If another process already holds it, the worker logs a warning and tries again every 10 seconds, doing no work until it has the lock. The API keeps serving requests either way.
4. After acquiring the lock: run startup recovery (9.7), then the main loop.

**Shutdown** (lifespan exit):
1. Set the stop signal. The loop finishes its current step and claims nothing new.
2. Wait up to `SHUTDOWN_GRACE_SECONDS` (30) for running screening tasks to finish.
3. Tasks still running after that are logged by application ID and abandoned. They are daemon threads, so they end with the process. PostgreSQL rolls back their uncommitted transactions automatically, and their applications remain `screening` until startup recovery picks them up.
4. Close the lock connection, which releases the advisory lock.

**Single process:** run the backend as `uvicorn app.main:app` **without** `--workers`. `--reload` in development is fine (one server process; while it restarts, the new process waits for the lock).
**Tests:** `WORKER_ENABLED=false`; tests call the worker's task and check functions directly.

### 9.3 Main loop (every `SCREENING_POLL_SECONDS` = 10 s)
The loop waits on the stop signal with a 10-second timeout, so shutdown never waits for a full sleep. Each step has its own `try/except`: an error is logged and the loop continues.

1. Remove finished task threads from the running list.
2. Stuck check (9.7).
3. Claim: `free = SCREENING_MAX_PARALLEL − running tasks`. If `free > 0`, claim up to `free` applications (9.4) and start one task thread for each.
4. If at least `TIME_CHECK_SECONDS` (300) have passed since the last time checks (or this is the first pass), run, each separately: expired invitations (9.8), overdue outcomes (9.9), missed-interview resync (9.10).

### 9.4 Claiming (one short transaction, its own session)
```sql
SELECT id FROM applications
WHERE status IN ('submitted', 'rescreen_requested')
ORDER BY updated_at, id
LIMIT :free
FOR UPDATE SKIP LOCKED;

-- for each selected id, in the same transaction:
UPDATE applications
SET status = 'screening',
    screening_started_at = now(),
    screening_attempts = screening_attempts + 1,
    updated_at = now()
WHERE id = :id;

COMMIT;
```
- Never claims `screening` (or any other status).
- Lock and status change happen in one transaction, so an application can never be claimed twice.
- Each claim **starts one processing attempt**, so `screening_attempts` is incremented here (section 9.6).
- Ordering by `updated_at` gives first-come-first-served; an application released for retry goes to the back of the queue.

### 9.5 Screening task (its own thread and its own sessions)
Each task, and each graph node it runs, opens its own SQLAlchemy session (`with SessionLocal() as db:`) and closes it when done. Sessions are **never** shared between threads. The checkpointer uses its own connection pool.

Steps:
1. Read the graph state for `application-{id}`.
2. Decide what to run:

   | Graph state | Action |
   |---|---|
   | No checkpoint | Start the graph |
   | Stopped mid-run (next node is `screen_resume` or `recommend_candidate`) | Continue from the last checkpoint |
   | Paused at `recruiter_review`, no run yet for `requested_screening_run` | Resume with `{ "action": "rescreen" }` |
   | Paused at `recruiter_review`, run already exists for `requested_screening_run` | Run nothing (work was already done before a crash) |

3. When the graph is paused at `recruiter_review` and the run exists, make a conditional update: `status = 'awaiting_review'` where `status = 'screening'`, and clear `last_screening_error`. If the run failed, notify the recruiter (`screening_failed`, deduplicated).
4. On any exception: log it with the application ID, then call `release_or_stall` (9.6). The exception never reaches other tasks or the worker loop.

Completed work is not repeated: the checkpoint skips finished nodes, `screen_resume` reuses an existing run row, and `recommend_candidate` skips a run that is already filled.
Worst-case task time is about 6 minutes (two agents × 3 attempts × 60 s timeout), which is well under the 15-minute stuck threshold.

### 9.6 Processing attempts and the retry limit

**What the counter means:** `screening_attempts` = the number of processing attempts **started** for the current requested run. Each worker claim starts one attempt, so the counter goes up by 1 at claim time (9.4). The maximum is `MAX_SCREENING_ATTEMPTS` (3).

**How an attempt ends:**

| Attempt ends with | Counts as | What happens next |
|---|---|---|
| Run saved as `succeeded` | Completed attempt | Application → `awaiting_review`. No more attempts. |
| Run saved as `failed` (AI failed after its internal retries, section 5.5) | Completed attempt — **not** a processing failure | Application → `awaiting_review`. No more attempts. Recruiter may re-screen. |
| Exception, crash, shutdown, database error or bug (nothing saved for this run, or saved but not yet moved to review) | **Processing failure** | `release_or_stall` (below) |

So AI failures never use up extra attempts. Only processing failures lead to another claim, and every claim is counted.

**`release_or_stall`** runs in a new session, as a conditional update on `status = 'screening'`:
- If `screening_attempts < 3`: status goes back to `submitted` (when `requested_screening_run = 1`) or `rescreen_requested` (when `> 1`). Save `last_screening_error` and set `updated_at = now()`. The next claim starts attempt 2 or 3.
- If `screening_attempts = 3` (the third attempt has also failed): the application stays `screening`, which now means **stalled**. Save `last_screening_error` and notify the recruiter (`screening_stalled`, deduplicated). It is not claimed again.

**Reset:** the counter is reset to 0 only when the recruiter requests re-screening (section 4.5). That covers both a new run and a manual retry of a stalled run. After a successful attempt the counter is left unchanged, as a record of how many attempts that run needed.

### 9.7 Crash recovery and stuck check
- **Startup recovery** (once, after acquiring the lock): every application in `screening` is orphaned, because no task can be running in a process that has just started. Call `release_or_stall` for each, with the error "interrupted by shutdown or crash". This is safe because the advisory lock guarantees no other worker is processing them.
- **Stuck check** (every pass): applications in `screening` with `screening_started_at` older than `STUCK_SCREENING_MINUTES` (15), attempts below the maximum, and not in this worker's running list → `release_or_stall` with the error "stuck". This is a safety net.

### 9.8 Expired invitations (every 5 minutes)
```sql
SELECT ... FROM interviews
WHERE status = 'invited' AND start_at <= now()
FOR UPDATE SKIP LOCKED;
```
For each interview, in **one transaction**:
1. `UPDATE interviews SET status = 'expired' WHERE id = :id AND status = 'invited'`
2. Insert event `expired` (actor `system`) with `ON CONFLICT DO NOTHING`.
3. Insert notification `interview_missed` (deduplicated).
4. If follow-up is not eligible: application → `closed` + `application_closed` notification.
5. Commit, then resume the graph with `{ "event": "expired" }`.

Idempotent: the status condition matches only once, and the event and notification are protected by unique keys. A candidate accepting at the same moment locks the same row, so only one of the two changes succeeds.

### 9.9 Overdue outcomes (every 5 minutes)

**Step 1 — find candidates (no lock, read only):**
```sql
SELECT i.id FROM interviews i
WHERE i.status = 'accepted'
  AND i.end_at + interval '30 minutes' <= now()
  AND NOT EXISTS (SELECT 1 FROM interview_events e
                  WHERE e.interview_id = i.id AND e.event_type = 'outcome_overdue');
```

**Step 2 — for each id, one transaction: lock, re-check, then write:**
```sql
SELECT * FROM interviews
WHERE id = :id
FOR UPDATE SKIP LOCKED;
```
1. If no row is returned (the recruiter is changing it right now), skip it. The next check will look again.
2. Re-check on the locked row: `status = 'accepted'` **and** `outcome_at IS NULL` **and** `end_at + 30 minutes <= now()`. If any condition is false (outcome already recorded, cancelled, rescheduled), skip it. **No event is created.**
3. Insert event `outcome_overdue` with `ON CONFLICT DO NOTHING`.
4. Only if the event row was inserted, insert notification `outcome_overdue` (deduplicated).
5. Commit.

Why this is safe: recording an outcome also locks the same row (section 7.10). Whichever transaction gets the lock first wins, and the other one sees the updated row. Step 1 found candidates before locking, so step 2 must re-check after locking.
The interview status is **not** changed (it stays `accepted` and pending), and the graph is not resumed. The recruiter records the outcome normally.

### 9.10 Missed-interview resync (every 5 minutes)
Finds interviews where all of these are true:
- status `expired` or `no_show`
- `ai_tracking_note IS NULL`
- it is the latest interview of its application
- `updated_at` is older than `MISSED_RESYNC_DELAY_MINUTES` (2)

For each one: if the thread has a pending interrupt, resume it with `{ "event": "resync" }`. If the thread has already finished, call the Agent 3 function directly and save the note.
This repairs resumes lost to a crash or error. Agent 3 always writes a note (AI or fallback), so each interview stops appearing once its note exists. Failures are logged and retried on the next check.

---

## 10. Configuration values (`config.py`, from `.env`)

| Setting | Default |
|---|---|
| `MAX_RESUME_MB` | 15 |
| `JWT_EXPIRE_MINUTES` | 480 |
| `WORKER_ENABLED` | true (false in tests) |
| `SCREENING_POLL_SECONDS` | 10 |
| `SCREENING_MAX_PARALLEL` | 4 |
| `MAX_SCREENING_ATTEMPTS` | 3 |
| `STUCK_SCREENING_MINUTES` | 15 |
| `SHUTDOWN_GRACE_SECONDS` | 30 |
| `TIME_CHECK_SECONDS` | 300 |
| `OUTCOME_GRACE_MINUTES` | 30 |
| `MISSED_RESYNC_DELAY_MINUTES` | 2 |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION`, `AZURE_OPENAI_DEPLOYMENT` | **required**, no default — copied from the Azure AI Foundry deployment page |
| `AI_TIMEOUT_SECONDS` | 60 (screening, recommendation) |
| `AI_SHORT_TIMEOUT_SECONDS` | 20 (slot suggestion, tracking) |
| `AI_MAX_RETRIES` | 2 |
| `DB_POOL_SIZE` | 10 (SQLAlchemy connection pool) |

Removed in v1.1: `SCREENING_BATCH_SIZE` (the claim size is now the free task capacity).
The advisory lock number is a fixed constant in `worker.py`, not a setting.
Database URL, JWT secret and Azure settings come from `.env`. The Azure connection uses LangChain's `AzureChatOpenAI` (Azure OpenAI-style endpoint of a Foundry deployment). Every run stores the model name `azure:<deployment>`.

---

## 11. Manual schema change log

`create_all()` does not alter existing tables. Every structure change is recorded here with its SQL, applied manually, and mirrored in the SQLAlchemy model at the same time.
Rules: additive changes by default; never `DROP` without explicit approval and a `pg_dump` backup first.

| # | Date | Change | SQL | Verified by |
|---|---|---|---|---|
| — | — | (none yet — v1.1 changes were made before any database was created) | — | — |
