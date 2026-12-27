# Sales Intel

Upload a sales call and get a speaker-labelled transcript, a lead assessment and a coaching report.

**Status:** day 1 of 15. The services run; there are no product features yet.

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

Credentials are in `.env`, which is not committed. Changing `POSTGRES_PASSWORD` there does not
change the password of an existing database volume.

## Everyday commands

`make test`, `make lint`, `make format`, `make logs`, `make ps`, `make down`.

## Analysing a call from the command line

```sh
make demo-call                       # synthetic two-channel call (Windows only)
make analyse AUDIO=data/demo/call_fleet.wav
```

The first run downloads the speech models (about 1 GB). Settings are in `.env`: see
`ASR_MODEL` and `LLM_PROVIDER`. Without an LLM, lead signals come from keyword rules and
performance scores are left out.

API and frontend source changes reload automatically. Run `make up` again after changing
dependencies or worker code.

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
