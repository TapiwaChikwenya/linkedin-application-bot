# LinkedIn Easy Apply Assistant

Local operator console and Selenium worker for reviewing LinkedIn Easy Apply
forms. Firefox and Chrome are supported. Contact fields, truthful experience
answers, Yes/No screening maps, application audit logs, and failure diagnostics
stay on this machine.

> **Responsible use:** Review every answer. This project does not bypass
> CAPTCHA, multifactor authentication, security checks, or LinkedIn submission
> limits. LinkedIn prohibits unauthorized automation. Caps stay at **12 applies
> per run** and **25 per local calendar day**. You are responsible for platform
> terms, law, and employer requirements.

## Features

- Local dashboard at `http://127.0.0.1:8787` (`Start-Dashboard.cmd`)
- Live run status, Start / Stop, Login, Stop Ollama
- Applications history imported from daily text logs
- Questions review, seed generation, approve / reject
- Diagnostics with failure screenshots and HTML snapshots
- Settings overlays in SQLite: Ollama model, resume PDF, caps, local-timezone schedule, work history, applicant summary
- Local Llama sidecar for leftover short fields and job-fit scoring
- Human pacing, local-day quota file, worker lease (one instance)
- CLI: `--check`, `--login`, `--dashboard`, `--pending-questions`, `--approve-question`

## Requirements

- Python 3.10–3.12
- Firefox or Chrome
- LinkedIn account via `FIREFOX_PROFILE_PATH` or local env credentials
- Optional: [Ollama](https://ollama.com/download) with `llama3.2`

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Prefer `FIREFOX_PROFILE_PATH` so login is retained without storing a password.
See [docs/configuration.md](docs/configuration.md).

## Daily run

Double-click **`Start-Dashboard.cmd`**. That is the only required shortcut.

| Control | Effect |
|---|---|
| Start run | Starts Ollama if needed, pulls `llama3.2` if missing, then the worker |
| Stop | Stops the worker |
| Login | Opens the bot Firefox profile at LinkedIn login |
| Stop Ollama | Stops the local Ollama process |
| Questions | Review captured prompts; generate pending-only seeds |
| Settings | Model, resume, caps, schedule, work history |
| Live / Applications / Diagnostics | Status, history, screenshots, `GET /api/metrics` |

`Start-Bot.cmd`, `Start-Ollama.cmd`, and `Login-LinkedIn.cmd` remain optional
fallbacks.

```powershell
.\Start-Dashboard.cmd
linkedin-easy-apply --dashboard
linkedin-easy-apply --check
linkedin-easy-apply
python linkedin.py
```

`linkedin-easy-apply` applies Settings overlays before the worker starts.
`python linkedin.py` is the legacy entry point and still reads `config.py` /
`.env` unless a later change wires the same overlays.

Complete CAPTCHA, MFA, or account-security prompts manually. Run one instance.

## Configuration

Search keywords and bootstrap screening maps live in `config.py`. Secrets stay
in `.env`:

| Variable | Purpose |
|---|---|
| `FIREFOX_PROFILE_PATH` | Authenticated Firefox profile |
| `LINKEDIN_EMAIL` / `LINKEDIN_PASSWORD` | Needed for Chrome or a logged-out Firefox |
| `LINKEDIN_PHONE_NUMBER` | Contact phone |
| `LINKEDIN_APPLICATION_CITY` | Application city |
| `LINKEDIN_RESUME_PATH` | Resume PDF |
| `LINKEDIN_PACE` | `human` (default) or `fast` for local tests |
| `LINKEDIN_MAX_APPLICATIONS_PER_RUN` | Default 12 |
| `LINKEDIN_MAX_APPLICATIONS_PER_DAY` | Default 25, local calendar day |
| `LINKEDIN_LLM` / `OLLAMA_HOST` / `OLLAMA_MODEL` | Local sidecar |
| `LINKEDIN_JOB_FIT_THRESHOLD` | Skip listings below this fit score |
| `LINKEDIN_APPLICANT_SUMMARY` | Extra facts for free-text questions |

Dashboard Settings override model, resume, caps, and schedule in SQLite.
`.env` is the fallback. Invalid schedule JSON does not auto-start and reports
`active: false`.

Unknown questions fill from approved SQLite answers, then specific `config.py`
maps. The local model does not invent essays. See [docs/llm.md](docs/llm.md).

## Dashboard HTTP API

Bound to `127.0.0.1:8787` only.

| Method | Path | Purpose |
|---|---|---|
| GET | `/` `/applications` `/questions` `/diagnostics` `/models` `/settings` | Operator pages |
| GET | `/api/status` `/api/metrics` `/api/jobs` `/api/artifacts` | Live state |
| GET | `/artifacts/{name}` | Failure screenshots and HTML |
| POST | `/api/run/start` `/api/run/stop` `/api/ollama/stop` `/api/login` | Run control |
| GET/POST | `/api/questions*` | Review, classify, seed, approve, reject |
| GET/POST | `/api/settings` | Operator overlays |
| GET/POST | `/api/models*` `/api/resumes*` | Model picker, chat, resume upload |

## Output and diagnostics

Runtime files under `data/` (gitignored):

- `assistant.sqlite` — jobs, questions, settings, metrics
- `Applied Jobs DATA - YYYYMMDD.txt` — application audit log
- `easy_apply_failure_JOB_ID.png` / `.html` — failure diagnostics
- `easy_apply_page_JOB_ID.html` — full page HTML
- `question_capture.jsonl` — captured screening prompts
- `quota.json` — local-day apply count
- `resumes/` — uploaded PDFs

## Development

```powershell
python -m pytest tests -q
.\scripts\test-regression.ps1
python -m ruff check src tests
python -m build
```

Pytest uses TestClient and mocks. It does not start the LinkedIn worker.
GitHub Actions runs pytest on Python 3.10–3.12. See [CONTRIBUTING.md](CONTRIBUTING.md)
and [SECURITY.md](SECURITY.md).

## Docs

- [docs/dashboard.md](docs/dashboard.md) — operator console
- [docs/running.md](docs/running.md) — pace, caps, schedule
- [docs/configuration.md](docs/configuration.md) — env and Settings
- [docs/llm.md](docs/llm.md) — Ollama sidecar
- [docs/metrics.md](docs/metrics.md) — operator metrics
- [docs/architecture.md](docs/architecture.md) — components
- [docs/roadmap.md](docs/roadmap.md) — planned work

## Project layout

```text
.
├── Start-Dashboard.cmd
├── Start-Ollama.cmd
├── Start-Bot.cmd
├── Login-LinkedIn.cmd
├── src/linkedin_easy_apply/
├── tests/
├── scripts/test-regression.ps1
├── docs/
├── linkedin.py
├── config.py
├── constants.py
├── utils.py
└── pyproject.toml
```

## Known limitations

- LinkedIn changes its DOM frequently.
- Free-text questions need facts in the resume, `config.py`, or the applicant summary.
- Easy Apply submissions generally cannot be edited or withdrawn.
- Rapid or high-volume submissions may trigger platform limits.

## License

See [LICENSE.md](LICENSE.md).
