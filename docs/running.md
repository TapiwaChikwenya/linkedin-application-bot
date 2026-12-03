# Running the assistant

## Feature purpose

Make startup reliable on Windows and keep Easy Apply traffic slow enough to resemble a person
reviewing jobs, so the operator does not have to remember PowerShell path rules or run the bot at
machine speed.

## Scope

In scope: `Start-Dashboard.vbs` / `Start-Dashboard.cmd` as the launcher. They start a
windowless background host (`pythonw --service`) and open the browser. The host owns
the schedule loop, so closing the browser or the launcher does not stop daily runs.
Also in scope: one-click Start run (Ollama then worker), dashboard Login (same as
`--login`), Windows sign-in autostart, Firefox profile-lock detection, human delays,
typing cadence, and daily/run application caps.

Out of scope: bypassing CAPTCHA, 2FA, or LinkedIn rate limits. `Start-Bot.cmd`,
`Start-Ollama.cmd`, and `Login-LinkedIn.cmd` are optional fallbacks only.

## Inputs and outputs

| Input | Purpose |
|---|---|
| Double-click `Start-Dashboard.vbs` (or `.cmd`) | Starts the background host if it is not already listening, then opens http://127.0.0.1:8787. The launcher exits. No console stays open |
| `LINKEDIN_PACE` | `human` (default) or `fast` |
| `LINKEDIN_MAX_APPLICATIONS_PER_RUN` | Stop after this many successful applies in one run (default 12) |
| `LINKEDIN_MAX_APPLICATIONS_PER_DAY` | Stop after this many successful applies in a **local** calendar day (default 25) |

Outputs: live console logs, `data/` audit files, `data/application_quota.json`, append-only
`data/question_capture.jsonl` metadata, and SQLite `questions` rows for operator approval.

## Dependencies

- Project `.venv`
- Firefox with `FIREFOX_PROFILE_PATH`
- LinkedIn session already saved in that profile
- Optional local Ollama. Dashboard Start run launches it when `LINKEDIN_LLM` is not `off`.
  That keeps `llama3.2` in RAM (often 2GB+) until you Stop Ollama. `Start-Ollama.cmd` is only
  a manual fallback.

## Functional flow

```mermaid
flowchart TD
  A[Double-click Start-Dashboard.vbs] --> H0[pythonw --service detached]
  H0 --> B[Browser opens 127.0.0.1:8787]
  B --> C{Need LinkedIn session?}
  C -->|yes| D[Login]
  D --> E[Sign in and close Firefox]
  E --> F[Start run]
  C -->|no| F
  F --> G[Start Ollama serve and pull llama3.2 if missing]
  G --> H[Spawn .venv python -m linkedin_easy_apply]
  H --> I[Validate config]
  I --> J{Firefox profile locked?}
  J -->|yes| K[409: close Firefox then Start again]
  J -->|no| L[Open Firefox with the bot profile]
  L --> L1[Load search URL with quoted keywords and NOT title exclusions]
  L1 --> L2[Scan search cards with list_scan pacing]
  L2 --> L3{Title company workplace Easy Apply store}
  L3 -->|skip| L2
  L3 -->|match| M[Open only matching job pages]
  M --> N{Job page ready?}
  N -->|no title and no Easy Apply| M
  N -->|Easy Apply visible| O[Traverse semantic dialog and open shadow roots]
  O --> P[Collect and fill fields]
  P --> Q[Find aria-label Next, Review, or Submit]
  Q --> R{Run or daily cap reached?}
  R -->|no| L2
  R -->|yes| S[Stop and leave the browser]
```

## Failure paths

- Missing `.venv` shows the install commands. The windowless launcher uses a dialog instead of waiting on a console.
- A locked Firefox profile asks the operator to close those windows.
- Geckodriver is taken from the local webdriver-manager cache for 30 days. If a
  previous worker was stopped while downloading the driver, the orphaned
  `.wdm-lock-geckodriver-*` file is removed when nothing still has it open.
  Otherwise Start waits about a minute and exits with
  `Timed out waiting for webdriver-manager lock`.
- A job page without a title is not treated as a filter miss **after the search card
  already matched**. If an in-app apply control is visible, the bot still applies. Cards
  with no readable title (even after aria-label / `job-card-container` fallbacks) are
  skipped on the list and never opened. If both title and apply control are missing on a
  page that did open, it records `page_timeout` and saves `data/job_load_<id>.png` plus
  `.html` for the Diagnostics page.
- LinkedIn often labels the in-app button `Apply` or `LinkedIn Apply`, not `Easy Apply`. The
  worker treats `#jobs-apply-button-id` / `.jobs-apply-button` as Easy Apply unless the page
  says already applied or the click opens an external site.
- The current Easy Apply form is a light-DOM `<dialog open data-testid="dialog">`
  (SDUI), with the footer action as a `<button>` whose visible text is Next,
  Review, or Submit. `#interop-outlet` is still pierced for older closed-shadow
  forms, but a visible node in that shadow is used only when it has an
  application action. Otherwise the worker was binding the messaging shadow and
  reporting that the modal had no Next/Review/Submit button.
- Older redesigned forms live below `#interop-outlet[data-testid="interop-shadowdom"]` in a **closed**
  shadow root. `driver.page_source` serializes an empty host. The worker reads `element.shadow_root`
  through WebDriver, recursively pierces nested closed shadows (contact comboboxes), and identifies
  the form by dialog semantics, Apply to / Contact info copy, a progress bar (including 0%), footer
  actions, and accessible names. Exact `aria-label="Next"` is enough; visible button text is not
  required. Generated ember CSS classes are not used. The job-page carousel control
  `data-testid="carousel-inline-right-button"` is not an Easy Apply Next.
- If the modal is visible but no enabled Next/Review/Submit is found, the recorded reason says so.
  It does not fall back to a generic unanswered-field message built from labels. Diagnostics use
  `easy_apply_failure_<job>_<UTC timestamp>.png/.html` plus `_modal.html` serialized from the closed
  shadow tree, so retries do not overwrite evidence. Contact field values are masked in screenshots
  and redacted from saved HTML.
- Live events report modal detection, Next/Review/Submit detection, field and mapped-answer counts,
  Ollama invocation/skip reasons, and accepted/applied/rejected answer counts. They never include
  answer values or resume text.
- Every modal step appends question metadata to `data/question_capture.jsonl` and upserts
  screening rows into SQLite `questions`. JSONL never stores answer values. SQLite stores
  redacted proposed values and operator-approved answers for later retrieval. Email/phone
  proposed values are redacted; passwords, resume text, and page HTML are not stored.
- `already_applied` is recorded when the search card footer says Applied, when SQLite
  already has `applied` / `already_applied` for that job id, or when the opened listing
  itself says the user already applied. Store hits skip without opening the job page.
- Unknown screening questions still stop that application and save diagnostics.
- Caps stop the run before high-volume submitting.
- A local Ollama model is started from the dashboard Start run button when it is not already
  reachable. If Ollama is down, approved SQLite memory and mapped bootstrap answers still
  apply; leftover required questions skip the job. See [llm.md](llm.md) and
  [dashboard.md](dashboard.md).
- One-click Ollama uses RAM while the model stays loaded. Stop run, a finished
  apply loop, and a closed schedule window all stop Ollama so it does not stay
  resident. The next Start run launches it again. Stop Ollama does the same thing
  on its own, including when the tray app started the server.

## Security considerations

The launcher does not store passwords. It reuses the dedicated Firefox profile. Caps reduce, but do
not eliminate, the chance that LinkedIn restricts automated activity.

## Performance considerations

Human pacing is intentional and slow: about 10-22 seconds on a job page, 18-40 seconds after a
successful apply, plus a longer pause every 7 **opened** jobs. Search-card skips never load the
job URL; they still take the shorter skip delay. Throughput is far lower than the old 1-2 second
loop. That is the point.

## Caps and local timezone

Caps count **successful applies**. Search-card skips and `needs_review` do not
consume quota. The daily counter uses the operator's **local calendar date**
(`datetime.now(timezone.utc).astimezone().date()`), not UTC. Remaining quota is
`min(run_left, day_left)`.

SQLite `operator_settings` overrides the two cap integers when set from
**Settings → Caps**. `.env` remains the fallback. Daily count is the operator's
**local calendar date**.

A job left in `needs_review` is opened again on a later run only after that
question has an approved answer, or a work-history / start-date value exists
for a date control. Search does not reopen ids already stored as applied,
skipped for fit, failed, or already applied. If the worker crashes, the next
Start continues the search at the last job id it had opened.

## Schedule windows

### Feature purpose

Auto Start/Stop the owned worker inside local-timezone windows so runs stay
inside a daytime band. Empty windows keep **manual Start run only**.

### Scope

In scope: Settings **Schedule** chips + start/end, `schedule_windows` JSON,
`RunScheduler` inside the background host. The first check is immediate, then
every 20 seconds. Saving a window re-checks immediately. A crash while the
window is open starts the worker again. A completed run does not, including
after the host process restarts. Header **Stop** or **Quit background service**
holds the window until you press **Start run** or the next window opens.

Windows use the machine local timezone (`datetime.now().astimezone()`), not UTC.
Monday=0. `00:00`–`23:59` is treated as all day. `start == end` disables that
window. Overnight windows wrap midnight. A closed window stops the owned worker
and local Ollama.

The host must be running for a window to fire. Sign-in start (below) is what
brings the host up after a reboot. A finished window key is stored in SQLite
(`scheduler_started_for`, `scheduler_operator_hold`) so a restart does not
apply twice for the same window, and a crashed run is started again.

## Background host and sign-in start

### Feature purpose

Keep the schedule alive without a console window. The old launcher blocked on
`python.exe` inside `Start-Dashboard.cmd`. Closing that window killed the
scheduler, so a saved daily window never ran unless the operator left the
console open. Sign-in start registers a per-user logon task so the same host
comes back after reboot.

### Scope

In scope: `pythonw.exe -m linkedin_easy_apply --service` as the long-lived
process, `Start-Dashboard.vbs` to launch it with window style hidden,
`POST /api/service/autostart` and `POST /api/service/stop`, and the Task
Scheduler task `LinkedIn Easy Apply`.

Out of scope: running as SYSTEM, a Windows service account, or starting a run
while the operator is signed out. Firefox needs the interactive desktop.

### Inputs and outputs

| Input | Output |
|---|---|
| `Start-Dashboard.vbs` or `.cmd` | Host process if port 8787 is not already this app, then the browser |
| `--service` when the host is already up | Exit 0, no second process |
| Settings **Start when I sign in** | Task Scheduler logon task, 30s delay, no execution time limit |
| Settings **Quit background service** | Stop worker and Ollama, then the host exits. The open window stays held |
| `LINKEDIN_DASHBOARD_FOREGROUND=1` | Old blocking console, for debugging only |

Logs: `data/logs/YYYY-MM-DD.log`. The task XML is written to
`data/autostart-task.xml` (gitignored). It contains the Windows user id and
paths, not passwords.

```mermaid
flowchart TD
  A[Sign in to Windows] --> B[Task LinkedIn Easy Apply after 30s]
  B --> C[pythonw --service]
  C --> D{Port 8787 already this app?}
  D -->|yes| E[Exit 0]
  D -->|no| F[Listen on 127.0.0.1:8787 and arm RunScheduler]
  F --> G{Window open?}
  G -->|yes and not finished or held| H[Start Ollama and worker]
  G -->|no| I[Wait for the next window]
  J[Close the browser] --> F
  K[Quit background service] --> L[Stop worker and Ollama and exit]
```

### Failure paths

- Missing `.venv\Scripts\pythonw.exe`: the launcher shows a dialog and does not
  start a console.
- Port 8787 belongs to another program: startup fails and a hidden launch shows
  a dialog pointing at the daily log.
- `schtasks` rejects the task: the host still runs until logoff. Settings shows
  the error. The next host start retries unless sign-in start was turned off.
- Quitting the host during an open window stores the operator hold. The next
  start in that same window does not launch Firefox until **Start run** or the
  next window.
- OneDrive may still be hydrating the project at the instant of sign-in. The
  task waits 30 seconds, then Task Scheduler can start it when available.

### Security considerations

The task runs as the signed-in user at least privilege (`InteractiveToken`).
It does not store a Windows password and it does not run as SYSTEM. The host
still binds to `127.0.0.1` only.

### Performance considerations

One detached process. The scheduler tick stays at 20 seconds. The launcher
does not keep a console or a second Python process after the browser opens.
Sign-in start does not open the browser.

## Logs

### Feature purpose

Keep a daily record of what the dashboard, scheduler, Ollama sidecar, and worker
did so a later pass can see why a run did not start or why an application failed.

### Scope

In scope: `data/logs/YYYY-MM-DD.log` (UTF-8, local date) and append-only
`data/worker.log`. Out of scope: shipping logs off the machine.

### Inputs and outputs

| Input | Output |
|---|---|
| Schedule ticks, start, stop, Ollama ensure/stop | `data/logs/YYYY-MM-DD.log` |
| Worker `print` / job result lines, including characters outside cp1252 | Same daily log, and `data/worker.log` |
| Passwords in a log line | Replaced with `[redacted]` when present in the environment |

```mermaid
flowchart TD
  A[Dashboard or worker process] --> B[configure_logging]
  B --> C[data/logs/YYYY-MM-DD.log]
  D[Worker stdout] --> E[data/worker.log append]
  F[Status lines and job results] --> C
  F --> E
  F --> G[data/Applied Jobs DATA - YYYYMMDD.txt]
```

### Failure paths

- A console code page that cannot encode a job title or the 🥵 result prefix used
  to skip `writeResults`. Result lines are written to the UTF-8 daily log first.
- If the log directory cannot be created, the run continues and the console still
  prints.

### Security considerations

Logs stay under `data/` (gitignored). `redact_secrets` strips known password
environment values before a line is written. Resume bodies are not copied into
this log.

### Performance considerations

One append per event. The scheduler does not rewrite the file. Worker stdout is
appended, not truncated, so a restart does not erase the previous session.

## Match-first search URLs

### Feature purpose

Ask LinkedIn for the jobs the operator actually wants before the worker walks a result
page. Unquoted keywords match scattered tokens in titles **and** descriptions, so a
`Data Engineer` search fills the list with unrelated Engineer roles. The URL builder now
sends a quoted phrase plus Boolean `NOT` terms from `blackListTitles`, so fewer junk
cards ever appear.

### Scope

In scope: `utils.search_keyword_query` and `LinkedinUrlGenerate.generateUrlLinks`.
Out of scope: dashboard editing of keywords, LinkedIn job-title ID (`f_T`) filters.

### Inputs and outputs

| Input | Purpose |
|---|---|
| `config.keywords` | Positive phrase, quoted when it contains spaces |
| `config.blackListTitles` | Boolean `NOT intern`, `NOT "entry level"`, … |
| Existing `f_AL`, location, experience, remote, salary, date, sort | Unchanged LinkedIn facets |

Output: `data/urlData.txt` URLs such as
`keywords=%22Data%20Engineer%22%20NOT%20intern`. Operator logs still show the positive
phrase via `urlToKeywords`.

### Dependencies

- LinkedIn job search Boolean operators (`"` and `NOT`)
- `config.py` search policy

### Functional flow

```mermaid
flowchart TD
  A[config.keywords x location] --> B[Quote multi-word phrase]
  B --> C[Append NOT blackListTitles]
  C --> D[Add Easy Apply remote salary date facets]
  D --> E[Search page]
  E --> F[Card match filter]
  F --> G[Open only matching jobs]
```

### Failure paths

- LinkedIn applies `NOT` to the whole posting, not only the title. A Data Engineer role
  whose description mentions an intern program can disappear. Remove that token from
  `blackListTitles` if recall drops too far.
- A blacklist token that is part of the keyword itself (searching `Junior Data Engineer`
  with `junior` blocked) is not appended, so the URL does not cancel itself.
- If LinkedIn ignores Boolean in `keywords=`, card-side filters still reject junk.

### Security considerations

Search URLs contain only public job-search policy. No cookies or credentials.

### Performance considerations

Phrase + `NOT` cuts result volume at LinkedIn, so the worker paginates fewer 25-card
pages (each page still waits 6-12s to load). This is the cheapest filter: no job-view
delay and no Llama call.

## Search-card skip before open

### Feature purpose

Stop the worker from opening LinkedIn job pages that already fail the operator's title,
company, workplace, Easy Apply, or already-applied rules. After the list is scanned, the
apply loop iterates **only** matching cards.

### Scope

In scope: reading title, company, location, and Easy Apply / SDUI apply signals from each
legacy `li[data-occludable-job-id]` card, and from the semantic `/jobs/search-results/`
cards LinkedIn now serves when `/jobs/search/` redirects. Semantic cards are
`div[role=button][componentkey]` paragraphs (title, company, location, Easy Apply).
The list already carries `data-occludable-job-id`, and that id is kept on filtered
cards without opening them. A card is clicked for `currentJobId` only when filters
still need an id the markup does not have. Aria-label and `job-card-container` fallbacks
still apply to the legacy list. SQLite
already-applied checks; workplace vs `config.remote`; logging `Skipped before open: …`
on the card; `list_scan` pacing while reading the list.

Out of scope: dashboard redesign and application caps.

### Inputs and outputs

| Input | Purpose |
|---|---|
| Search-result card light DOM | Title, company, location, Easy Apply badge, Applied state, SDUI `openSDUIApplyFlow` href |
| `config.onlyApplyTitles` / `blackListTitles` | List-side title allow/deny |
| `config.blacklist` / `onlyApply` | List-side company allow/deny |
| `config.remote` | Skip On-site cards when only Remote/Hybrid are allowed |
| SQLite `jobs` | Skip ids whose status is `applied` or `already_applied` |

Outputs: audit lines `Skipped before open: <reason>. Job: <url>`, a page summary
`opening N matching job(s) out of M cards`, SQLite statuses `skipped_filter`,
`already_applied`, or `failed` (no Easy Apply / off-site). Matching Easy Apply cards
are the only ones that call `driver.get` on `/jobs/view/{id}`.

### Dependencies

- Search results still use the URLs from `utils.LinkedinUrlGenerate`
- `linkedin_easy_apply.job_card` parses sanitized card HTML
- `Store.get_job` for prior applies
- `linkedin_easy_apply.pacing` `list_scan` vs `skip` / `job_view`

### Functional flow

```mermaid
flowchart TD
  A[Search results page] --> A2{Legacy list present?}
  A2 -->|yes| B[Scroll li card into view]
  A2 -->|no| B2[Read semantic card paragraphs]
  B --> C{Job id already applied in store?}
  B2 --> C2{Filters pass but job id missing?}
  C2 -->|yes| B3[Click card and read currentJobId]
  C2 -->|no| C
  B3 --> C
  C -->|yes| S[Log skip on card]
  C -->|no| D[Read title/company/location/Easy Apply]
  D --> H{Title/company filter?}
  H -->|fail| S
  H -->|pass| W{Workplace allowed?}
  W -->|no| S
  W -->|yes| I{Easy Apply on card?}
  I -->|no| S
  I -->|yes| P[Collect matching cards]
  P --> J[Open /jobs/view/id for matches only]
```

### Failure paths

- LinkedIn's semantic results page has no legacy list. The worker waits for either the old
  results subtitle or semantic cards, then reads those cards. A repeated card fingerprint
  stops pagination when `start=` is ignored. An empty page is an error and records how many
  semantic and text-matched cards were seen. A login, auth wall, or checkpoint URL stops the
  run. If a card passes filters but a click does not reveal `currentJobId`, it is skipped as
  `Semantic card did not expose a job id`.
- The durable search contract is visible text plus `currentJobId`, not a CSS class. The
  current layout uses `div[role=button][componentkey]` with `data-display-contents`. If that
  attribute disappears, cards whose text contains Easy Apply or Applied are still read.
  The apply control is matched by accessible name (`Easy Apply to this job`), including
  inside a shadow root, so a renamed `jobs-apply-button` class does not hide it.
- Occluded legacy cards are scrolled into view for up to two seconds. If title is still blank, the card
  is skipped as unknown. The worker does not open it to discover that it is junk.
- Title blacklist (`intern`, `staffing`, …) and `onlyApplyTitles` run on the card text, so a
  Data Engineer search does not open Intern or Warehouse titles.
- Location text that is explicitly On-site is skipped when `config.remote` is Remote/Hybrid.
  Cards with no workplace remain eligible until the job page says otherwise.
- Missing Easy Apply on the card is a skip, including "Apply on company website".
- Caps are unchanged: skipped cards do not count as successful applies.

### Security considerations

Card HTML is logged only as title/company/job id. Tracking query strings from hrefs are not
written to the audit line beyond the canonical `/jobs/view/{id}` URL.

### Performance considerations

Rejected cards use `list_scan` (0.2-0.5s) instead of `skip` (3.5-8s) or `job_view`
(10-22s). A page of 20 mismatches used to wait more than a minute of skip delays before
opening the two real matches; it now scans the list and opens only those two. Human
`skip` pacing still applies after a job page has been opened and then abandoned.

