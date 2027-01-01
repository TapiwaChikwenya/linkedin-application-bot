# LinkedIn Easy Apply Assistant

A configurable Selenium assistant for reviewing and completing LinkedIn Easy Apply forms. It supports Firefox and Chrome, authenticated Firefox profiles, contact-field completion, truthful experience answers, explicit Yes/No screening mappings, application audit logs, and failure diagnostics.

> **Responsible use:** Review your answers and target roles that match your qualifications. This project does not bypass CAPTCHA, multifactor authentication, security checks, or LinkedIn submission limits. LinkedIn prohibits unauthorized automation of its website. Caps stay **12 applies per run** and **25 per local calendar day**. You are responsible for complying with platform terms, applicable law, and employer requirements.

## Features

| Feature | What ships |
|---|---|
| Operator console | Local FastAPI dashboard at `http://127.0.0.1:8787` |
| Pages | Live `/`, Applications `/applications`, Questions `/questions`, Diagnostics `/diagnostics`, Settings `/settings` (also `/models`) |
| Start / stop | Start run launches Ollama if needed, then the worker. Stop stops the worker. Login opens the bot Firefox profile |
| Caps | Defaults 12 per run and 25 per local day. Settings overlay SQLite; `.env` is fallback |
| Schedule | Optional local-timezone windows. Empty windows mean manual Start only |
| Answers | Approved SQLite answers, then `config.py` maps, then local Llama for leftover short fields |
| Yes/No rules | Keyword rules match whole tokens and skip a negated prompt such as "not remote" |
| Job fit | Local Llama scores listings against the resume and Settings summary |
| Work history | Up to 12 roles with month/year |
| Resume | PDF upload from Settings |
| Settings save | `POST /api/settings` validates the whole body before writing SQLite |
| Audit | SQLite `data/assistant.sqlite` plus daily `Applied Jobs DATA - YYYYMMDD.txt` |
| Diagnostics | Failure screenshots and HTML under `data/` |
| Metrics | `GET /api/metrics` for operator counts |
| Model chat | Local Ollama chat and snippet insert from `/models` |

## Requirements

- Python 3.10–3.12
- Firefox or Chrome
- A LinkedIn account with an authenticated browser profile, or credentials in local environment variables

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Prefer `FIREFOX_PROFILE_PATH` so LinkedIn login is retained without storing an account password. See [docs/configuration.md](docs/configuration.md).

The easiest Windows path is **`Start-Dashboard.cmd`**, then **Start run**.

- **Start run** starts Ollama (serves and pulls `llama3.2` if missing) then the Easy Apply worker.
- **Stop** stops the worker only.
- **Login** opens the bot Firefox profile at LinkedIn login.
- **Stop Ollama** stops the `ollama serve` process this dashboard started.
- **Questions** reviews captured and generated prompts. **Generate seed questions** inserts pending-only rows.
- **Settings** picks the Ollama model, uploads a resume PDF, sets caps, work history, applicant summary, earliest start date, and optional local-timezone run windows.

`Start-Bot.cmd`, `Start-Ollama.cmd`, and `Login-LinkedIn.cmd` remain optional fallbacks.

## CLI

```powershell
linkedin-easy-apply --check
linkedin-easy-apply --login
linkedin-easy-apply --dashboard
linkedin-easy-apply --pending-questions
linkedin-easy-apply --approve-question ID --answer "..."
linkedin-easy-apply
python linkedin.py
```

`--check` validates configuration without opening a browser. Run only one worker at a time. Complete CAPTCHA, MFA, or account-security prompts manually.

## HTTP API (localhost)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/status` | Worker, Ollama, schedule, last fit |
| GET | `/api/metrics` | Operator metrics |
| GET | `/api/jobs` | Application history |
| GET | `/api/artifacts` | Diagnostic artifact list |
| GET | `/artifacts/{name}` | One screenshot or HTML dump |
| POST | `/api/run/start` | Start Ollama + worker |
| POST | `/api/run/stop` | Stop worker |
| POST | `/api/ollama/stop` | Stop Ollama |
| POST | `/api/login` | Open LinkedIn login in the bot profile |
| GET/POST | `/api/questions`, `/api/questions/classify-pending`, `/generate-seeds`, `/approve`, `/reject` | Question review |
| GET/POST | `/api/settings` | Caps, schedule, resume, summary, work history |
| GET/POST | `/api/models`, `/api/models/active`, `/pull`, `/chat`, `/chat/snippet` | Local model picker and chat |
| GET/POST/DELETE | `/api/resumes`, `/api/resumes/active`, `/api/resumes/{name}` | Resume library |

## Environment

See `.env.example` and [docs/configuration.md](docs/configuration.md). Main keys:

- Browser: `FIREFOX_PROFILE_PATH`, `LINKEDIN_EMAIL`, `LINKEDIN_PASSWORD`
- Contact: `LINKEDIN_PHONE_NUMBER`, `LINKEDIN_APPLICATION_CITY`, names, `LINKEDIN_RESUME_PATH`, `LINKEDIN_PROFILE_URL`
- Caps and pace: `LINKEDIN_PACE`, `LINKEDIN_MAX_APPLICATIONS_PER_RUN=12`, `LINKEDIN_MAX_APPLICATIONS_PER_DAY=25`
- Llama: `LINKEDIN_LLM`, `OLLAMA_HOST`, `OLLAMA_MODEL`, `LINKEDIN_JOB_FIT_THRESHOLD`, `LINKEDIN_JOB_FIT_TIMEOUT_SEC`, `LINKEDIN_APPLICANT_SUMMARY`

Never put a password, session cookie, phone number, resume, or browser profile path in a committed file.

## Output and diagnostics

Runtime artifacts under `data/` (gitignored):

- `assistant.sqlite` — jobs, questions, settings, events
- `Applied Jobs DATA - YYYYMMDD.txt` — local application audit log
- `easy_apply_failure_JOB_ID.png` / `.html` — failure diagnostics
- `easy_apply_page_JOB_ID.html` — full page HTML
- `application_quota.json` — daily apply count
- `resumes/` — uploaded PDFs
- `worker.json`, `worker.pid`, `worker.log` — worker lease and logs

## Development

```powershell
python -m pytest tests -q
.\scripts\test-regression.ps1
python -m ruff check src tests
python -m build
```

GitHub Actions runs pytest on Python 3.10–3.12. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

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

## Docs

- [docs/running.md](docs/running.md)
- [docs/dashboard.md](docs/dashboard.md)
- [docs/configuration.md](docs/configuration.md)
- [docs/llm.md](docs/llm.md)
- [docs/metrics.md](docs/metrics.md)
- [docs/architecture.md](docs/architecture.md)
- [docs/roadmap.md](docs/roadmap.md)

## Known limitations

- LinkedIn changes its DOM frequently.
- Free-text questions need facts in the resume, `config.py`, or `LINKEDIN_APPLICANT_SUMMARY`.
- Submitted Easy Apply applications generally cannot be edited or withdrawn.
- Rapid or high-volume submissions may trigger platform limits. This project keeps 12/25 caps.

## License

See [LICENSE.md](LICENSE.md).
