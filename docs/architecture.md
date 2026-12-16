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
| `argon2-cffi` instead of passlib | passlib is unmaintained. |

## Proposed corrections to the playbook

Not implemented yet. Confirm each one before the day listed.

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

## Open questions

- Are the recordings stereo or mono?
- Which languages: English, Hindi or Hinglish?
- May redacted transcripts go to a hosted LLM, or must everything stay local?
