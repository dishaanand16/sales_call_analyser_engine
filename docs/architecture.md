# Architecture decisions

The 15-day playbook is the base plan. This file records where we deviate from it and why.

## Shape

A modular monolith: FastAPI, one Celery worker, PostgreSQL, Redis and S3-compatible storage.
`ml/` never imports the web stack; the worker imports `ml/`.

```mermaid
flowchart LR
  B[Browser] --> FE[React]
  FE --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  API --> S3[(Object storage)]
  API --> R[(Redis)]
  R --> W[Worker + sales_ml]
  W --> DB
  W --> S3
  W --> LLM[LLM]
```

## Decided on day 1

| Decision | Reason |
|---|---|
| SeaweedFS instead of MinIO | MinIO's public images can no longer be pulled. Same S3 API, so `boto3` code is unaffected. |
| Python 3.12 for all Python code | The speech libraries lag behind newer versions. |
| `uv` workspace with one lockfile | The API and worker share exact versions. |
| oxlint and `ruff format` instead of ESLint and Black | oxlint is the current Vite default; ruff covers formatting. |
| Non-default host ports | Other local projects already use 5432 and 9000. |
| No `temperature` setting for Claude | Current Claude models reject it. Strict output schemas and quote grounding keep results consistent instead. |
| Lead explanation written by code, not an LLM | It is built only from the score breakdown, so it cannot contradict the numbers. |
| Speech emotion and prosody left out | The playbook excludes emotion from scores in v1; both can be added later as extra features. |
| `argon2-cffi` instead of passlib | passlib is unmaintained. |

## Day 2 measurements (provisional)

Measured on this laptop (Intel i5-12450H, no NVIDIA GPU) with one synthetic two-channel call
(102 s, Windows text-to-speech voices). Synthetic speech is far cleaner than phone audio, so
these say nothing yet about accuracy on real calls; re-run on the first 5 real calls.

| Stage | Result |
|---|---|
| Transcription, faster-whisper `small` int8 on CPU | 21 s for 102 s of audio (real-time factor 0.2) |
| Transcript | Near-verbatim; numbers rewritten as digits ("forty" to "40") |
| Speaker separation (channel split) | 19 of 19 turns correct |
| Agent/customer mapping | Correct, confidence 0.99 |
| Sentiment (RoBERTa, CPU) | About 2 s once the model is downloaded |

Decisions until real calls arrive: `small` on CPU; channel split for stereo; pyannote for
mono once `HF_TOKEN` is set, otherwise an approximate fallback that is flagged in the report.
`medium` and `large-v3` are not measured yet.

## Proposed corrections to the playbook

Implemented in the pipeline (1-5) and the database (6-9). Each is a one-line change if you
want the playbook's original behaviour back.

| # | Problem in the playbook | Proposed fix | By |
|---|---|---|---|
| 1 | Lead weights sum to 105 | Normalise: `100 * points / 105` | Day 7 |
| 2 | The sample report gives engagement and sentiment trend half marks although both meet the "strong" definition | Follow the written definitions, not the sample | Day 7 |
| 3 | The 1-5 to 0-100 conversion is ambiguous (the sample uses `score / 5`, so the minimum is 20) | `(score - 1) / 4 * 100` | Day 7 |
| 4 | Exclusive diarization removes overlaps, so interruptions would always be 0 | Exclusive output for word alignment, regular output for interruptions | Day 3 |
| 5 | The data flow downmixes to mono before a stereo split | Detect channels first, split, then resample | Day 3 |
| 6 | "Disagree" is for salespeople but `POST /calls/{id}/reviews` is admin-only | Owners may file a dispute; only admins resolve it | Day 8 |
| 7 | One `retention_until` for two retention periods | `audio_retention_until` and `transcript_retention_until`; `audio_uri` nullable | Day 8 |
| 8 | `call_analyses` is keyed by `call_id`, so a re-run overwrites history | Own primary key plus an `is_current` flag | Day 8 |
| 9 | Missing columns | `users.must_change_password`, `calls.consent_notice_version`, lead source, deal size, industry | Day 8 |

## Backend (days 8-10)

- Sync SQLAlchemy 2.0 with psycopg 3. FastAPI runs sync routes in a thread pool, which is
  enough for this load and keeps the code the Celery worker shares simple.
- Passwords: argon2id. Unknown emails are checked against a dummy hash so response times do
  not reveal which accounts exist. Login is limited to 5 attempts a minute per IP.
- Tokens: HS256 JWTs, 15-minute access and 7-day refresh, with a `typ` claim so one can't be
  used as the other. A deactivated user's tokens stop working at the next request.
- Every error has one shape: `{"error": {"code": "...", "message": "..."}}`.
- Uploads are checked for real file type (magic bytes), size and duration (ffprobe) before
  anything is stored. Recording consent is required by the API and by a database CHECK.
- The worker writes the stage to the call row and one `processing_jobs` row per stage, so the
  frontend can show progress. User-facing errors name the stage and exception type only.
- Re-running keeps old analyses and moves `is_current`, so a rubric change can be compared.
- Admin rankings need at least `MIN_CALLS_FOR_RANKING` (20) analysed calls in the period and
  ignore low-confidence analyses. Below that a salesperson is listed as "insufficient data".

## Frontend (day 11)

- The access token is held in memory only. The refresh token is in `sessionStorage`, so a
  reload keeps the session but closing the tab ends it. A 401 triggers one shared refresh,
  then a retry.
- Role checks in the UI only shape navigation; the API enforces every permission.
- API types are generated from the backend's OpenAPI schema (`make openapi`). The generator
  runs through `npx` with its own TypeScript 5, because it does not yet support TypeScript 7.

## Open questions

- Are the recordings stereo or mono?
- Which languages: English, Hindi or Hinglish?
- May redacted transcripts go to a hosted LLM, or must everything stay local?
