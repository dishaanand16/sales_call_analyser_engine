# Sales Intel

Upload a sales call and get a speaker-labelled transcript, a lead assessment and a coaching report.

**Status:** days 1-11 of 15. Calls can be uploaded, analysed and listed, with sign-in and
roles. Dashboards, the report page and the evaluation run are still to come (days 12-15).

## Setup

Needs Docker Desktop, [uv](https://docs.astral.sh/uv/), Node 24, FFmpeg and GNU make.

```sh
make install          # .env with random secrets, Python and Node dependencies, git hooks
make up               # build and start everything, wait until healthy
```

| Service | Address |
|---|---|
| App | http://localhost:5173 |
| API docs | http://localhost:8000/docs |
| Health | http://localhost:8000/health/ready |
| PostgreSQL | `localhost:5442` |
| Redis | `localhost:6389` |
| Object storage (S3) | `localhost:9100` |

Then create the first admin, optionally with demo data, and sign in at http://localhost:5173 with
`ADMIN_EMAIL` and `ADMIN_PASSWORD` from `.env`:

```sh
make seed             # admin only
make seed-demo        # admin, plus 3 demo salespeople with 20 synthetic analysed calls each
```

Demo salespeople (`priya.demo@example.com`, `rahul.demo@example.com`, `arjun.demo@example.com`)
use `DEMO_PASSWORD`, or `ADMIN_PASSWORD` if that is not set. Their calls have no audio.

Credentials are in `.env`, which is not committed. Changing `POSTGRES_PASSWORD` there does not
change the password of an existing database volume.

## Everyday commands

`make test`, `make lint`, `make format`, `make logs`, `make ps`, `make down`.

Backend tests use a separate `sales_intel_test` database on the compose Postgres, so
`make up` must be running. After changing an API route or schema, run `make openapi` to
regenerate the frontend's types in `frontend/src/api/schema.d.ts`.

Database migrations run when the api container starts. To add one:
`cd backend && uv run alembic revision --autogenerate -m "what changed"`.

## Analysing a call from the command line

```sh
make demo-call                       # synthetic two-channel call (Windows only)
make analyse AUDIO=data/demo/call_fleet.wav
```

The first run downloads the speech models (about 1 GB). Settings are in `.env`: see
`ASR_MODEL` and `LLM_PROVIDER`. Without an LLM, lead signals come from keyword rules and
performance scores are left out.

API and frontend source changes reload automatically. The worker loads code at start:
run `docker compose restart worker` after changing `backend/app` or `ml/sales_ml`, and
`make up` after changing dependencies.

## Roles

- **Salesperson:** uploads and sees only their own calls. They can dispute an AI value on one.
- **Admin:** sees every call, uploads for anyone, manages salespeople, resolves disputes,
  re-runs and deletes calls.

Calls that belong to someone else return 404, not 403, so their existence is not revealed.
Opening a report, playing audio and deleting a call are written to the audit log.

## Layout

- `backend/`: FastAPI app and Celery worker
- `ml/`: analysis pipeline, independent of the web stack
- `frontend/`: React app
- `docs/architecture.md`: decisions and proposed corrections to the plan

Never commit call recordings. Audio files are git-ignored.

## Workflow

Each day's work goes on its own branch (for example `day-02-model-spike`) and reaches `main`
through a pull request once CI passes. The plan is tracked as one GitHub issue per day, grouped
into phase milestones; reference the issue in the pull request (`Closes #3`).
