# LinkedIn Easy Apply Assistant

A configurable Selenium assistant for reviewing and completing LinkedIn Easy
Apply forms on this machine. It supports Firefox and Chrome, authenticated
Firefox profiles, contact-field completion, truthful experience answers,
explicit Yes/No screening mappings, application audit logs, a localhost
operator console, and failure diagnostics.

> **Responsible use:** Review your answers and target roles that match your
> qualifications. This project does not bypass CAPTCHA, multifactor
> authentication, security checks, or LinkedIn submission limits. LinkedIn
> prohibits unauthorized automation of its website. You are responsible for
> complying with platform terms, applicable law, and employer requirements.
> Caps stay at **12 applies per run** and **25 applies per local calendar day**.

## Features

| Surface | What it does |
|---|---|
| Operator console | `Start-Dashboard.cmd` binds `http://127.0.0.1:8787` |
| Start / Stop / Login | Start run launches Ollama then the worker. Login opens the bot Firefox profile |
| Questions | Review captured prompts, approve answers, generate pending seed questions |
| Settings | Ollama model, resume PDF, caps, local-timezone schedule, work history, earliest start date |
| Live / Applications / Diagnostics | Run status, history, screenshots, HTML dumps |
| Metrics | `GET /api/metrics` for today and the last 7 days ([docs/metrics.md](docs/metrics.md)) |
| Fit scoring | Resume-vs-description score before apply |
| Answer fill | Approved SQLite answers, then `config.py` maps, then a local Llama sidecar for leftover short fields |
| Quota | File + SQLite counts; a damaged quota file fails closed |
| Scheduler | Optional local-timezone windows while the dashboard is open |
| Audit | Daily `Applied Jobs DATA - YYYYMMDD.txt` plus SQLite job rows |

A completed worker run stops Ollama so the model does not stay resident after
the apply loop. Dashboard **Stop Ollama** is still available if a sidecar was
started and left running.

Choice matching is exact first, then whole-word / whole-phrase. `No` matches
`No, I do not`. It does not match `Not applicable` or `None of the above`.

## Requirements

- Python 3.10–3.12
- Firefox or Chrome
- A LinkedIn account with an authenticated browser profile, or credentials
  supplied through local environment variables

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit `.env`; it is ignored by Git. Prefer `FIREFOX_PROFILE_PATH` so LinkedIn
login is retained without storing an account password. See
[configuration documentation](docs/configuration.md).

Daily start on Windows: double-click **`Start-Dashboard.cmd`**. That is the
only `.cmd` you need after setup.

From the console:

- **Start run** starts Ollama (serves and pulls `llama3.2` if missing) then the Easy Apply worker.
- **Stop** stops the worker only.
- **Login** opens the bot Firefox profile at LinkedIn login.
- **Stop Ollama** stops the `ollama serve` process this dashboard started.
- **Questions** reviews captured and generated prompts. Email is a text/email input. **Generate seed questions** inserts pending-only rows.
- **Settings** picks the Ollama model, uploads a resume PDF, sets daily/run caps, optional local-timezone run windows, work history, and earliest start date.
- Live / Applications / Diagnostics cover status, history, screenshots, and operator metrics.

You do **not** need `Start-Bot.cmd`, `Start-Ollama.cmd`, or `Login-LinkedIn.cmd`
once the dashboard is open. Those files remain optional fallbacks.

```powershell
.\Start-Dashboard.cmd
```

Then click **Start run**. The default pace is human-like: long pauses between
jobs, slower typing, and a stop after 12 applies in a run or 25 in a **local**
calendar day. See [docs/running.md](docs/running.md).

The worker fills approved dashboard answers first, then specific `config.py`
bootstrap maps, then a local Llama sidecar for leftovers. Approving questions
grows SQLite RAG memory; it does not fine-tune Ollama. Details:
[docs/llm.md](docs/llm.md).

Package commands after the virtual environment is activated:

```powershell
.\.venv\Scripts\Activate.ps1
linkedin-easy-apply --check
linkedin-easy-apply
python linkedin.py
```

`python linkedin.py` is the legacy entry point. Prefer the dashboard or
`linkedin-easy-apply` so Settings overlays apply. Run only one instance at a
time. Complete any CAPTCHA, multifactor authentication, or account-security
prompt manually.

## Configuration

Search preferences and truthful screening mappings live in `config.py`.
Secrets stay in the environment:

```dotenv
FIREFOX_PROFILE_PATH=C:\Users\you\AppData\Roaming\Mozilla\Firefox\Profiles\profile-name
LINKEDIN_EMAIL=you@example.com
LINKEDIN_PASSWORD=
LINKEDIN_PHONE_NUMBER=5551234567
LINKEDIN_APPLICATION_CITY=Dallas, Texas, United States
LINKEDIN_RESUME_PATH=C:\path\to\resume.pdf
```

Unknown screening questions are not invented as long essays. Never put a
password, session cookie, phone number, resume, or browser profile path in a
committed file.

## Output and diagnostics

Runtime artifacts under `data/` (gitignored):

- `Applied Jobs DATA - YYYYMMDD.txt` — local application audit log
- `easy_apply_failure_JOB_ID.png` / `.html` — failure diagnostics
- `easy_apply_page_JOB_ID.html` — full page HTML
- `assistant.sqlite` — jobs, questions, settings, metrics

## Development

```powershell
python -m pytest tests -q
.\scripts\test-regression.ps1
python -m ruff check src tests
python -m build
```

The pytest gate uses TestClient and mocks. It does not start the LinkedIn
worker and does not `ollama pull` large models. CI runs pytest on Python
3.10–3.12. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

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
- Employer-specific free-text questions still need facts in the resume,
  `config.py`, or `LINKEDIN_APPLICANT_SUMMARY`.
- Applications submitted through LinkedIn cannot generally be edited or
  withdrawn through Easy Apply.
- Rapid or high-volume submissions may trigger platform limits. This project
  keeps the 12 / 25 caps.

## Docs

- [docs/running.md](docs/running.md) — launcher, pace, caps
- [docs/dashboard.md](docs/dashboard.md) — operator console
- [docs/configuration.md](docs/configuration.md) — env and `config.py`
- [docs/llm.md](docs/llm.md) — local model and RAG memory
- [docs/metrics.md](docs/metrics.md) — operator metrics
- [docs/architecture.md](docs/architecture.md) — system layout
- [docs/roadmap.md](docs/roadmap.md) — product plan

## License

See [LICENSE.md](LICENSE.md).
