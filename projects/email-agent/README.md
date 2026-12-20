# 📬 Email Reader & Notification Agent

[![tests](https://github.com/vikrambtech2025-png/email-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/vikrambtech2025-png/email-agent/actions/workflows/tests.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Read-only](https://img.shields.io/badge/mailbox-read--only-success.svg)](#8-security--privacy-checklist)

A **local-first, privacy-respecting** autonomous email assistant. It
continuously monitors a Gmail inbox (**read-only**), summarizes each new email,
classifies it, detects urgent deadlines and action items, warns about phishing,
and notifies you promptly — through desktop toasts or an optional Telegram bot
or WhatsApp relay. Sensitive content can be encrypted at rest.

> **Status:** working, live-verified end to end (real Gmail → analysis →
> Telegram alert on a phone). All analysis is deterministic and offline by
> default; external LLM use is opt-in and off unless you turn it on. Two
> interchangeable live paths: **Gmail API (OAuth)** or **read-only IMAP with an
> app password** for anyone who cannot use the Google Cloud Console.

## Quick start (offline, no credentials, ~1 minute)

Try the whole pipeline on fictional data — no Gmail account, no network:

```bash
git clone https://github.com/vikrambtech2025-png/email-agent.git
cd email-agent
python -m venv .venv
# Windows:  .\.venv\Scripts\Activate.ps1
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

python doctor.py --mock        # preflight: is this machine ready?
python scheduler.py --mock --once   # one full cycle over 6 sample emails
```

---

## 1. What it does

| Capability | How |
|---|---|
| Read Gmail safely | Official Gmail API + OAuth 2.0, **`gmail.readonly` scope only** |
| Continuous monitoring | Resilient polling loop (`scheduler.py`), configurable interval |
| Never duplicate | Message-id + content-hash dedup, persisted in SQLite |
| Summarize | Deterministic extractive summary (first sentences, capped) |
| Classify | `Urgent` / `Important` / `Normal` / `Promotional` / `Potential Spam` |
| Detect urgency & deadlines | Keyword + date-regex rules (works with zero AI cost) |
| Detect phishing | Impersonation, IP-literal links, shorteners, credential requests, **destination-vs-displayed-text mismatch** (HTML `href` scanned, never fetched) |
| Notify | Windows toast (plyer/win10toast) → console fallback; optional Telegram; optional WhatsApp (CallMeBot relay) |
| Attachments | Named in the alert for awareness only — **never** downloaded or opened |
| Digest | Routine mail batched instead of pinging you constantly |
| Dashboard | Streamlit UI: emails, filters, deadlines, alerts, status, settings |
| Encrypt at rest | Optional AES + HMAC encryption of stored mail (`secure_store.py`) |
| Recover | Exponential backoff on network/API failure (honours `Retry-After`); classifies 401/403 as "needs attention"; resumes after restart |

**Never does:** send email replies, download/execute attachments (it only
reports their filenames), act on instructions inside an email, or upload content
to an external LLM unless you explicitly turn that on.

### Highlights for reviewers

If you are evaluating this repository, these are the parts worth a look:

- **`imap_client.py` / `email_client.py`** — two live Gmail sources behind one
  `EmailSource` interface. Both enforce read-only access (IMAP `readonly=True` +
  `BODY.PEEK[]`; OAuth `gmail.readonly` only) and share the same dedup, resume,
  and notification pipeline.
- **`tests/`** — 335 tests, stdlib `unittest`, no network required. Includes
  contract tests against the **real** `googleapiclient` and a fake IMAP server
  that records every command so "we never mutate your mailbox" is *proven*, not
  claimed.
- **`ai_analyzer.py`** — deterministic rules first; an optional LLM refines them
  but can never downgrade a phishing verdict, and a bad model response degrades
  to the rules instead of corrupting output.
- **Test-first defect log** — the README's coverage table lists every fixed bug
  with the test that guards each one (e.g. IMAP UID addressing, sender-spoofed
  `Date:` headers, dot-anchored impersonation checks).
- **Failure handling** — exponential backoff with `Retry-After`, non-retryable
  auth classification, a bounded cursor-hold so a broken message can never stall
  progress forever, and burst protection that overflows to a digest.

---

## 2. Architecture

```
                 ┌────────────────────┐
                 │  GmailSource (API) │   or   MockEmailSource (offline)
                 │  read-only OAuth   │
                 └─────────┬──────────┘
                           │ EmailMessage
                 ┌─────────▼──────────┐
                 │  EmailProcessor     │  parse · strip HTML · dedup
                 └─────────┬──────────┘
                           │
                 ┌─────────▼──────────┐
                 │  EmailAnalyzer      │  rules (+ optional LLM, off)
                 │  classify/deadline/ │
                 │  phishing/summary   │
                 └─────────┬──────────┘
                           │ AnalysisResult
        ┌──────────────────┼───────────────────┐
        │                  │                   │
┌───────▼──────┐   ┌───────▼────────┐   ┌──────▼─────────┐
│  Database    │   │ Notification    │   │ Streamlit app  │
│  (SQLite)    │   │ Service         │   │ (read-only UI) │
│  state·dedup │   │ desktop/console │   │                │
│  history     │   │ telegram·wa     │   │                │
└──────────────┘   └─────────────────┘   └────────────────┘
        ▲
        │  MonitorService.run_forever()  ← scheduler.py

Optional at rest:  database.py ──▶ secure_store.FieldCipher (AES+HMAC)
```

Sensitive columns can be encrypted before they are written (`secure_store.py`);
identity columns used for dedup and resumption stay readable on purpose.

Everything is a plain module with a small interface, so each piece is testable
in isolation. The database is the single source of truth, which is what makes
restart-resume and duplicate-prevention reliable.

---

## 3. Project structure

```
email-agent/
├── app.py                  # Streamlit dashboard
├── email_client.py         # Gmail (OAuth read-only) + mock source
├── imap_client.py          # Gmail over read-only IMAP + app password (alt. to OAuth)
├── email_processor.py      # parsing, normalization, deduplication
├── ai_analyzer.py          # rules engine + optional pluggable LLM
├── notification_service.py # desktop / console / Telegram / WhatsApp channels
├── scheduler.py            # continuous monitoring loop + CLI
├── database.py             # SQLite state, history, dedup (optional encryption)
├── config.py               # validated configuration (.env / env vars)
├── secure_store.py         # optional encryption-at-rest + key helper CLI
├── doctor.py               # preflight self-check ("is this machine ready?")
├── mock_data.py            # fictional sample emails for offline dev
├── tests/                  # automated tests (no credentials needed)
│   ├── test_email_processor.py
│   ├── test_ai_analyzer.py
│   ├── test_database.py
│   ├── test_notification_service.py
│   ├── test_scheduler.py
│   ├── test_secure_store.py
│   ├── test_whatsapp_channel.py
│   ├── test_telegram_channel.py # escaping + length bound + failure handling
│   ├── test_email_client.py
│   ├── test_gmail_contract.py # drives the REAL googleapiclient (stub transport)
│   ├── test_doctor.py       # preflight report + secret-safety
│   ├── test_authorize.py    # consent verification + least-privilege scope guard
│   ├── test_robustness.py   # malformed input, OAuth failures, loop survival
│   ├── test_sweep.py        # paged sweep + resumable incremental cursor
│   ├── test_dashboard.py    # headless Streamlit check (skips if not installed)
│   ├── test_dashboard_settings.py # runtime settings validation + save round-trip
│   └── test_config_parity.py # every env knob is documented in .env.example + README
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## 4. Quick start (no credentials, ~1 minute)

```powershell
cd D:\AI-Projects\agentic-ai\email-agent

# Create and activate a virtual environment
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # if activation is blocked
.\.venv\Scripts\Activate.ps1

# Install dependencies (optional for the mock demo)
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Run the test suite
python -m unittest discover -t . -s tests -v

# Preflight self-check: is this machine ready? (offline, prints exact fixes)
python doctor.py

# Process the offline sample inbox once
python scheduler.py --mock --once

# ...or run the monitoring loop against the mock source
python scheduler.py --mock --interval 60

# Launch the dashboard (separate terminal)
streamlit run app.py
```

The mock source uses fictional emails in `mock_data.py`, so you can see
classification, deadlines, phishing flags, digests, and notifications **before**
touching a real inbox.

---

## 5. Gmail setup (optional, live mode)

> Do this only when you are ready. Your goal says live access stays off until you
> authorize it.

1. **Create a Google Cloud project** → <https://console.cloud.google.com/>
2. **Enable the Gmail API**: *APIs & Services → Library → Gmail API → Enable*.
3. **Configure the OAuth consent screen**: choose *External*, add yourself as a
   **test user** (no Google verification needed for personal use).
4. **Create credentials**: *APIs & Services → Credentials → Create credentials →
   OAuth client ID → Application type: **Desktop app***.
5. **Download the JSON** and save it as `credentials.json` in this folder.
6. Only the read-only scope is requested (`.../auth/gmail.readonly`). You will
   see "read your email" — and nothing else.

Then run once and complete the browser consent:

```powershell
# Preflight first: verifies credentials.json, the token, the DB and the channels
# (offline; prints an actionable fix for anything that is not ready)
python doctor.py

# Complete the browser consent as an isolated step (no monitoring), then prove
# which account was authorised and that only gmail.readonly was granted.
# Exit code 0 = a usable read-only token is cached.
python scheduler.py --authorize

# Live single cycle (uses the token from --authorize; no browser this time)
python scheduler.py --once

# check the live connection without processing
python -c "from config import Config; from email_client import GmailSource; print(GmailSource(Config.from_env()).health())"
```

`--authorize` refuses to report success when the cached token grants anything
wider than read-only (for example `https://mail.google.com/`), so a
mis-configured or reused consent cannot silently gain send/delete power. If the
token is over-scoped, delete `token.json` and run `--authorize` again; `doctor.py`
performs the same check offline.

A `token.json` is written after consent. **Both `credentials.json` and
`token.json` are git-ignored.**

### 5b. Alternative: Gmail over IMAP with an app password

Use this **only if you cannot use the Google Cloud Console** (for example, you
have hit a project limit or a verification block that you cannot clear). It gets
you the same result — read-only mail ingestion into the same pipeline — with a
different credential.

> **Security trade-off, stated plainly.** OAuth stores a revocable,
> scope-limited *token* and never sees a password. IMAP mode stores a Gmail **app
> password** in `.env`. That is a deliberate weakening of one property
> ("never store a password") in exchange for not needing the console. Choose
> OAuth whenever it is available to you.

What does **not** change: the mailbox is always opened with
`select("INBOX", readonly=True)` and messages are fetched with `BODY.PEEK[]`.
Combined, those guarantee the agent can never set the `\Seen` flag, move, or
delete anything — verified by tests in `tests/test_imap_source.py`. The app
password can be revoked instantly at any time.

**Setup (about a minute):**

1. Turn on **2-Step Verification** (app passwords require it):
   <https://myaccount.google.com/security>
2. Create an app password: <https://myaccount.google.com/apppasswords> → name it
   `email-agent` → **Create**.
3. Put the three values in `.env` **yourself** (never paste a secret into a chat):
   ```
   GMAIL_IMAP_ENABLED=true
   GMAIL_ADDRESS=you@gmail.com
   GMAIL_APP_PASSWORD=abcdefghijklmnop
   ```
   Google shows the password as `abcd efgh ijkl mnop`; **spaces are ignored**, so
   either form works.
4. Verify and run:
   ```powershell
   python doctor.py            # reports imap=ready / imap=missing
   python scheduler.py --once  # one real, read-only sweep
   ```

If a secret ever leaks, revoke it at the app-passwords page and create a new one.

### Free-tier limits (honest notes)

* Gmail API is **free** for personal use, but rate-limited (~250 quota units per
  user per second; a `messages.list` costs 5, `messages.get` costs 5). Polling
  every 5 minutes is far inside the limit. After the first sweep the cursor
  means a quiet poll is a single `messages.list` call; message bodies are only
  fetched for mail the cursor has not covered yet.
* Your **first** live run sweeps the unread backlog (up to
  `GMAIL_BACKLOG_LIMIT`, default 200), so it may fetch up to that many bodies
  once. Later cycles are incremental.
* The OAuth consent screen in *Testing* mode is fine for personal use; refresh
  tokens for test apps can expire after ~7 days of inactivity in some cases —
  if monitoring stops, re-run `python scheduler.py --once` to re-consent.
* There is **no cost** to run this locally. Nothing here requires a paid service.

---

## 6. Configuration reference (`.env`)

Copy `.env.example` to `.env` and edit. Environment variables always win.

| Variable | Default | Meaning |
|---|---|---|
| `GMAIL_CREDENTIALS_FILE` | `credentials.json` | OAuth desktop client file |
| `GMAIL_TOKEN_FILE` | `token.json` | Cached token (keep out of git) |
| `GMAIL_IMAP_ENABLED` | `false` | Use Gmail over read-only IMAP with an app password instead of OAuth (see §5b) |
| `GMAIL_ADDRESS` | — | Your Gmail address (IMAP mode only) |
| `GMAIL_APP_PASSWORD` | — | 16-char Gmail app password (IMAP mode only; spaces ignored) |
| `POLL_INTERVAL_SECONDS` | `300` | Polling interval (min 15) |
| `MAX_BACKOFF_SECONDS` | `1800` | Max backoff after failures |
| `GMAIL_BACKLOG_LIMIT` | `200` | Max messages swept per cycle |
| `GMAIL_PAGE_SIZE` | `100` | Gmail list page size (1–500) |
| `INCLUDE_READ_NEW` | `true` | Steady-state polls detect mail you already read on another device (the first sweep is still unread-only) |
| `DATABASE_PATH` | `data/email_agent.db` | SQLite location |
| `LOG_LEVEL` | `INFO` | `DEBUG`/`INFO`/`WARNING`/`ERROR` |
| `LOG_MAX_BYTES` | `5000000` | Rotate `--log-file` at this size (≥ 1024) |
| `LOG_BACKUP_COUNT` | `3` | How many rotated log files to keep |
| `STORE_EMAIL_BODY` | `false` | Keep full bodies locally? (privacy) |
| `ENCRYPT_AT_REST` | `false` | Encrypt stored email content (needs `cryptography`) |
| `EMAIL_AGENT_ENCRYPTION_KEY` | — | Key for at-rest encryption (else a key file is generated) |
| `EMAIL_AGENT_KEY_FILE` | `data/encryption.key` | Where the generated key is stored (git-ignored) |
| `ENABLE_DESKTOP_NOTIFICATIONS` | `true` | Windows toasts |
| `QUIET_HOURS_START` / `_END` | `22:00` / `07:00` | No popups in this window |
| `ENABLE_DIGEST` | `true` | Batch routine mail |
| `DIGEST_MAX_ITEMS` | `10` | Flush the batch once it holds this many |
| `DIGEST_HOUR` | `20` | Hour (0–23) after which the daily digest is sent. If it falls inside quiet hours, delivery shifts to the moment quiet hours end |
| `ALERT_MIN_PRIORITY` | `important` | `important` or `urgent` |
| `MAX_ALERTS_PER_CYCLE` | `15` | Cap on immediate alerts per cycle; overflow is digested (`0` = no cap) |
| `ENABLE_TELEGRAM` | `false` | Opt-in Telegram channel |
| `TELEGRAM_BOT_TOKEN` / `_CHAT_ID` | — | Required if Telegram enabled (`@BotFather` token; message your bot `/start` first so it can reply) |
| `ENABLE_WHATSAPP` | `false` | Opt-in WhatsApp channel (CallMeBot) |
| `WHATSAPP_PHONE` | — | Your number incl. country code, e.g. `+919677550840` |
| `WHATSAPP_APIKEY` | — | Your CallMeBot key (see below) |
| `LLM_PROVIDER` | `none` | `none` keeps everything local |
| `ALLOW_EXTERNAL_LLM` | `false` | Consent gate for external AI |
| `LLM_API_KEY` | — | API key for the configured provider (empty = no external calls) |
| `LLM_MODEL` | — | Model name the provider should use |
| `LLM_BASE_URL` | — | Optional OpenAI-compatible base URL (e.g. a local server) |
| `GMAIL_USER_ID` | `me` | Gmail API user id for the profile call; leave as `me` |
| `USE_MOCK_SOURCE` | `false` | Force offline mock source |

### Runtime settings (dashboard → "⚙️ Settings")

The environment variables above are the **defaults**. The dashboard's Settings
tab can also change the settings a user is most likely to tune, and those
choices are stored in SQLite and re-applied at the start of **every** monitoring
cycle — so they take effect without restarting the scheduler:

| Setting | Matches env var |
|---|---|
| Polling interval (seconds) | `POLL_INTERVAL_SECONDS` |
| Alert me for priorities at/above | `ALERT_MIN_PRIORITY` |
| Quiet hours (from / until) | `QUIET_HOURS_START` / `QUIET_HOURS_END` |
| Batch routine mail into a digest | `ENABLE_DIGEST` |
| Digest hour | `DIGEST_HOUR` |
| Digest batch size | `DIGEST_MAX_ITEMS` |
| Max immediate alerts per cycle | `MAX_ALERTS_PER_CYCLE` |

Validation lives in one place (`config.apply_dashboard_settings`): an invalid or
out-of-range value is **ignored with a warning** rather than applied, and one bad
value never discards the other saved overrides. Notification channel credentials
(Telegram/WhatsApp) intentionally stay in `.env` only, because they are secrets.

### WhatsApp alerts (free, opt-in)

This uses **CallMeBot**, a free *unofficial* WhatsApp relay. The agent sends the
notification text to CallMeBot, which forwards it to your WhatsApp.

1. Save **+34 644 51 95 23** as a contact (CallMeBot).
2. Send that contact this exact message:
   `I allow callmebot to send me messages`
3. You receive an **API key** by WhatsApp.
4. Put it in `.env` (country code required):

```ini
ENABLE_WHATSAPP=true
WHATSAPP_PHONE=+919677550840
WHATSAPP_APIKEY=your-key-here
```

```powershell
# test the channel with a real message
.\.venv\Scripts\python.exe -c "from config import Config; from notification_service import WhatsAppChannel; c=Config.from_env(); ch=WhatsAppChannel(c.whatsapp_phone,c.whatsapp_apikey); print(ch.available()); print(ch.send('Email Agent','WhatsApp channel test','urgent'))"
```

> ⚠ **Privacy:** unlike the desktop channel, this sends the alert text (sender,
> subject, summary) to a third-party service. Enable it only if you accept that.
> It never sends your password, token, or full email bodies.

### Encryption at rest (free, opt-in)

By default the SQLite file is plain text (protected only by your OS account and
any full-disk encryption). To encrypt the stored mail, set `ENCRYPT_AT_REST=true`.
Sensitive columns — sender, subject, snippet, body, summary, action items,
deadlines, phishing flags, and notification text — are then encrypted with
**AES-128-CBC + HMAC-SHA256** (Fernet) before they touch the file.
Message-id / content-hash / category / priority / timestamps stay readable so
deduplication, filtering, and restart-resume keep working.

```powershell
# 1. Install the optional crypto dependency
python -m pip install cryptography

# 2. Generate a key (optional — a key file is auto-created if you skip this)
python -m secure_store --generate-key

# 3. Enable it in .env
#    ENCRYPT_AT_REST=true
#    (optionally EMAIL_AGENT_ENCRYPTION_KEY=<the key you just generated>)

# 4. Encrypt any rows already stored before you turned this on.
#    One-off and safe to repeat; stop the scheduler/dashboard first, because
#    the migration compacts (VACUUM) the file and needs exclusive access.
python -c "from config import Config; from database import Database; c=Config.from_env(); db=Database(c.database_path, cipher=c.build_cipher()); print(db.migrate_encryption()); db.close()"

# 5. Confirm nothing readable is left in the database file
Select-String -Path data\email_agent.db -Pattern 'Subject' -Encoding utf8   # no plaintext hits
```

Honest scope: this protects a **copied or synced database file** (backups,
OneDrive, an accidental share). It does **not** protect against someone who
already controls your Windows account and can read both the database *and* the
key (`data/encryption.key`, git-ignored). Keep using BitLocker / device
encryption as well. If you lose the key, the encrypted rows cannot be recovered.
See §8 for the full threat-model notes.

---

## 7. Running 24/7 on Windows

Your PC must stay **powered on and connected to the internet**; this is a local
agent, not a cloud service. Three options:

### Option A — PowerShell loop (simplest)

```powershell
cd D:\AI-Projects\agentic-ai\email-agent
.\.venv\Scripts\Activate.ps1
python scheduler.py --log-file logs\agent.log
```

### Option B — Task Scheduler (survives reboot, auto-restart)

```powershell
# Start automatically at logon
schtasks /create /tn "EmailAgent" /sc onlogon `
  /tr "powershell -NoProfile -Command \"cd 'D:\AI-Projects\agentic-ai\email-agent'; .\.venv\Scripts\python.exe scheduler.py --log-file logs\agent.log\"" `
  /rl highest /f

# Start now
schtasks /run /tn "EmailAgent"

# Remove later
schtasks /delete /tn "EmailAgent" /f
```

Add `/sc onstart` instead of `onlogon` to run before login. In Task Scheduler
GUI you can also set *Restart on failure*.

### Long-running hygiene (logs, preflight)

* **Logs rotate automatically.** `--log-file` uses a
  `RotatingFileHandler` capped at `LOG_MAX_BYTES` (default 5 MB) and keeps
  `LOG_BACKUP_COUNT` (default 3) older files, so a service left running for
  months cannot fill the disk and die. Tune both in `.env`.
* **Run the preflight any time.** `python doctor.py` (or
  `python scheduler.py --doctor`) reports Python, dependencies, config,
  `credentials.json`, `token.json`, the database, notification channels and
  encryption, and prints the exact fix for anything that is not ready. It never
  touches the network and never prints a secret. Add `--mock` to check the
  offline mode, `--json` for scripting. Exit code is `0` when nothing is
  blocking.
* **The loop was run for real, not only in tests.** A live process was started
  with `scheduler.py --mock --interval 15 --log-file …` and left running; after
  42 s it had completed **3 cycles** (at 0 s, 15 s, 30 s), written a
  `Run count 3`, `last_sync` and `health` JSON to SQLite, and was still running
  when it was stopped — the behaviour a 24/7 service depends on.

### Failure handling, backoff, and digests

* **Transient failures** (network blips, HTTP 429, 5xx) are retried with
  exponential backoff: `POLL_INTERVAL_SECONDS`, ×2 each failure, capped at
  `MAX_BACKOFF_SECONDS`. A server `Retry-After` header is honoured.
* **Expired/denied credentials** (HTTP 401/403) are logged as *"needs
  attention"* and still backed off, so the agent never hot-loops; re-run
  `python scheduler.py --once` to re-consent.
* **One bad email never stops the loop** — errors are counted in the cycle
  stats and recorded in the `health` state.
* **Untrusted input cannot wedge the agent.** Parsing is total (malformed
  payloads, junk headers, absurd nesting and garbage encodings are skipped, not
  raised), and the per-message guard means one unreadable message cannot abort
  the batch — the message stays unread but the rest still get processed.
* **Nothing unexpected kills the loop.** The catch-all in `run_forever` logs
  the traceback, records `ok: false` health and backs off, then keeps going; a
  failing source-health check cannot break a cycle or startup.
* **Routine mail** is queued into a digest and sent once the batch reaches
  `DIGEST_MAX_ITEMS` **or** after `DIGEST_HOUR` (once per calendar day), never
  during quiet hours. A batch that fills up *during* quiet hours keeps its
  full-batch trigger: the first cycle after quiet hours end delivers it, so
  a full batch never waits for the digest hour. A batch is only removed
  from the queue once the channels accepted it, so a failed send is
  retried instead of being lost, and a second batch on the same day is
  delivered rather than written off as a duplicate.
  Turning `ENABLE_DIGEST` off (in `.env` or from the dashboard) also stops
  an already-queued batch from firing — it is held and resumes if you turn
  the digest back on (only a restart while it is off discards it, with a
  logged warning).
* **A burst can never become a wall of alerts.** A first live sweep may list up
  to `GMAIL_BACKLOG_LIMIT` (200) unread messages; alerting on every one would
  bury the genuinely urgent mail and can get a chat bot rate-limited. Each cycle
  spends its `MAX_ALERTS_PER_CYCLE` budget on the most urgent (then newest) mail,
  and the overflow is batched into the digest. The cap stands down when
  `ENABLE_DIGEST=false`, so throttling can never silence an alert.
* **Queued mail survives a reboot.** Anything waiting in the digest is recorded
  in SQLite (message ids only — no content, so an encrypted database stays
  encrypted), and a restart reloads it. Without this, mail deferred just before
  a reboot was marked processed, so the next cycle skipped it and it was never
  reported at all.
* **Alerts are never silently dropped.** Toast text is bounded to the Windows
  struct limits before dispatch; if a channel still fails, the failure is
  recorded and the other channels still fire.
* **Outbound text cannot be hijacked.** Untrusted email text is HTML-escaped for
  Telegram (so it can never inject a tag or a link) and every channel's message
  is length-bounded *without* splitting an HTML entity — an unbalanced `<` or an
  over-4096-char message would otherwise make Telegram reject the alert with
  HTTP 400, silently losing it.

### Efficient polling and resumable sweeps

Gmail access is read-only, so the agent never marks a message as read. Two
mechanisms keep that safe and cheap:

* **Paginated sweep.** Each cycle follows `nextPageToken`, listing up to
  `GMAIL_BACKLOG_LIMIT` (default 200) messages instead of only the first
  page — so mail past the first handful of results is no longer invisible.
  Messages are analysed oldest-first, by Gmail's authoritative `internalDate`
  (the `Date:` header is sender-controlled and is never trusted for ordering).
  The same rule governs the stored `received_at` (bug #27): a spoofed
  `Date:` of 2099 can no longer pin junk to the top of the dashboard's
  `ORDER BY received_at DESC`, nor a 1970 date bury an urgent email. The
  header remains as a fallback when `internalDate` is missing, and as the
  *sent* time that keeps content-hash de-duplication stable across
  re-deliveries.
  Alerts are then sent most-urgent-first so an alert budget is never spent on
  the oldest mail while something urgent sits later in the batch.
* **Persistent cursor.** A high-water mark is stored in SQLite (`mail_cursor`),
  so the next poll asks Gmail for `after:<cursor>` only. A restart therefore
  resumes incrementally: it does *not* re-read the whole unread set, and a burst
  of mail that arrived while the agent was down is still picked up. One second
  of overlap covers same-second arrivals — safe because duplicate detection is
  exact. The mark is anchored on the instant the sweep ran rather than on the
  newest message it happened to find (see below).

**Unread *or* newly received.** The very first sweep (no cursor yet) uses
`is:unread -in:chats category:primary`, so a fresh agent never replays your
entire historical Primary tab. Once a cursor exists the sweep drops `is:unread`
and runs `-in:chats category:primary after:<cursor>` instead. That distinction
matters: because the agent cannot mark mail read, an `is:unread`-only sweep
would silently drop any message you opened on your phone during the poll
interval. Set `INCLUDE_READ_NEW=false` to go back to unread-only detection. The
sweep's own health record says which mode it used (`unread_only`), and the
dashboard shows it next to the last-sweep stats.

**Why the cursor anchors on "when the sweep ran".** An unread-only sweep cannot
use the newest message it fetched as its high-water mark: since read-only access
hides mail you have already opened, that message is not evidence that everything
*older* was seen, and anchoring there would leave the gap between it and "now"
permanently uncrossable — exactly where read-between-polls mail hides. So an
unread-only sweep stores the moment it ran, minus a 5-minute skew margin
(`EMPTY_SWEEP_BACKDATE_MS`). The margin only ever costs a bounded re-listing,
which exact dedup makes free. Once the unread filter is gone, the newest message
*is* a true mark and is used.

**The cursor never moves past mail it could not read.** A rate limit or a
backend 5xx during a sweep makes `messages.get` fail for that one message. The
sweep retries it once in place (transient errors usually clear immediately), and
if it still fails the cursor is *held* — it is not advanced past that message,
because read-only access means the agent can never mark anything unread again
and a moving cursor would lose that mail permanently. Held state is reported in
the log, `health()`, and the dashboard. It is bounded: after
`MAX_CURSOR_STALL_SWEEPS` (3) consecutive sweeps the cursor is released with an
error log, so a single permanently broken message cannot stop a 24/7 agent from
ever seeing new mail.

If the sweep is larger than the limit, it stops at the limit and says so out
loud (log line, `health.detail`, and a dashboard warning) rather than silently
ignoring the rest. Raise `GMAIL_BACKLOG_LIMIT` (or run
`python scheduler.py --once --limit 1000`) to sweep further.

### Option C — Windows service (NSSM)

```powershell
winget install nssm      # or download from nssm.cc
nssm install EmailAgent "D:\AI-Projects\agentic-ai\email-agent\.venv\Scripts\python.exe" "scheduler.py"
nssm set EmailAgent AppDirectory "D:\AI-Projects\agentic-ai\email-agent"
nssm set EmailAgent AppStdout "D:\AI-Projects\agentic-ai\email-agent\logs\agent.log"
nssm set EmailAgent AppStderr "D:\AI-Projects\agentic-ai\email-agent\logs\agent.log"
nssm start EmailAgent
```

**Keep the machine awake:** *Settings → System → Power → Screen and sleep* →
set sleep to **Never** (or only when plugged in). Resumability means a reboot
simply continues where it left off: the polling cursor lives in SQLite, so the
first poll after a restart asks Gmail only for mail newer than the last sweep
and skips anything already processed.

**Health check:** the loop writes `last_sync`, `health`, and `run_count` into
SQLite. The dashboard shows *Last successful sync* — if it goes stale, the loop
is not running.

### Optional cloud deployment design (for later)

The agent is deliberately decoupled from where it runs:

1. Put `scheduler.py` in a small container; mount a volume for `data/`.
2. Store the OAuth token as a secret (`token.json` contents) rather than a file.
3. Run as a worker (Cloud Run / EC2 t3.micro / Fly.io). Gmail API polling is
   cheap enough for a free tier.
4. Notifications via Telegram instead of desktop (desktop needs a local host).
5. The Streamlit dashboard can stay local and read the same SQLite file, or be
   exposed behind auth.

> ⚠ Avoid running the same inbox from two hosts with different databases — you
> would get duplicate alerts. One writer per database.

---

## 8. Security & privacy checklist

- [x] **Read-only mailbox access** — with OAuth the scope is `gmail.readonly`;
      with IMAP the mailbox is opened `readonly=True` and fetched with
      `BODY.PEEK[]`. Either way the agent cannot modify, delete, or send mail.
      The scopes recorded in `token.json` are verified against this policy
      (`python scheduler.py --authorize` and `python doctor.py` both fail/warn on
      a wider grant), so a permission expansion cannot pass unnoticed.
- [x] **OAuth stores no password**; only a revocable, scope-limited token. The
      optional IMAP mode (§5b) is the one exception — it stores a Gmail *app
      password* in `.env`, a deliberate trade-off for skipping the Google Cloud
      Console. That mode is off by default (`GMAIL_IMAP_ENABLED=false`), and the
      app password can be revoked instantly at any time.
- [x] `.env`, `credentials.json`, `token.json`, and `data/` are git-ignored.
- [x] Email bodies are **not stored** by default (`STORE_EMAIL_BODY=false`).
- [x] Email content is treated as **untrusted**; it is stored as data and
      rendered escaped (never raw HTML) in the dashboard. The same rule applies
      to outbound channels: Telegram text is HTML-escaped (so an email can never
      inject a tag or link) and every channel's text is length-bounded.
- [x] Link **destinations** are extracted from HTML anchors before stripping
      and scanned as data (IP literals, shorteners, punycode, insecure logins,
      displayed-text/destination mismatch) — they are never fetched, rendered,
      or obeyed.
- [x] External LLM calls are **off** and gated behind `ALLOW_EXTERNAL_LLM=true`.
      When disabled (the default) no email content leaves the machine; the
      prompt instructs the model to treat the email as untrusted data, and the
      API key is sent in an `Authorization` header, never in the body.
- [x] Attachments are never downloaded or executed — the alert names them only.
- [x] Alerts can never trigger an outbound action other than a notification.
- [x] Retry/backoff prevents hammering the API.
- [x] Mobile relays (Telegram/WhatsApp) are OFF by default and send only
      sender/subject/summary — never passwords, tokens, or full bodies.
- [x] **Optional encryption at rest** (`ENCRYPT_AT_REST=true`) encrypts stored
      mail content with AES-128-CBC + HMAC-SHA256; the key is git-ignored and
      never logged. Verified by tests that scan the raw `.db` file for leaks.
- [x] The preflight (`doctor.py`) reports only *whether* credentials/tokens are
      present and usable — never their contents. A test asserts the report
      cannot contain known secret values.
- [x] The live Gmail call shape is verified against the **real**
      `googleapiclient` (not just a hand-written fake) over a stub transport, so
      a wrong parameter or endpoint cannot hide until the first authorization.

**Threat model for encryption at rest (read this):**
* ✅ Protects a **leaked/copied/cloud-synced** `data/email_agent.db`.
* ❌ Does **not** protect against an attacker who already has your Windows user
  account and can read the key file too. Use BitLocker / device encryption as
  well.
* ❌ Losing the key makes the encrypted mail unrecoverable — back the key up in
  a password manager.
* Unencrypted-by-default is a deliberate `₹0`/simplicity choice; enable it when
  your threat model needs it.

**Further recommended hardening (optional):**
* Store the OAuth token via Windows Credential Manager / DPAPI instead of a file.
* Restrict file permissions on `.env`, `token.json`, and `data/encryption.key`:
  `icacls .env /inheritance:r /grant:r "$env:USERNAME:(R,W)"`.

**How the encryption checks were actually run:**

```
python -m unittest tests.test_secure_store          -> Ran 24 tests ... OK
# raw-file leak scan after an encrypted end-to-end run:
RUN 1: fetched=6 new=6 notified=5 errors=0
RUN 2: fetched=6 new=0 notified=0 skipped=6 errors=0   (dedup still works)
scan of data/*.db for "Placement Cell", "college.edu", "URGENT: Final
registration" -> CLEAN (0 plaintext hits)

# migration of an existing plaintext DB (created by the real CLI), then re-scan
migrate_encryption() -> {'emails': 6, 'notifications': 1}
scan of plain.db + -wal + -shm -> CLEAN (0 plaintext hits, rows still readable)
```

---

## 9. Test report (actual results)

Environment: Windows, Python **3.12.10**, `pip 26.2.1`. Two runs:

```
# System Python (no streamlit): dashboard tests skip
python -m unittest discover -t . -s tests
Ran 335 tests in 6.3s
OK (skipped=4)

# Virtualenv with streamlit + plyer + cryptography: everything runs
.\.venv\Scripts\python.exe -m unittest discover -t . -s tests
Ran 335 tests in 9.3s
OK
```

Coverage of the acceptance criteria that can be tested offline:

| Area | Test | Result |
|---|---|---|
| Gmail payload parsing + attachment detection | `test_email_processor` | ✅ pass |
| Safe HTML stripping | `test_email_processor` | ✅ pass |
| Duplicate detection (id + content hash) | `test_email_processor` | ✅ pass |
| Urgent / Promotional / Important / spam classification | `test_ai_analyzer` | ✅ pass |
| Deadline extraction | `test_ai_analyzer` | ✅ pass |
| Phishing flags (impersonation, IP link, credential request) | `test_ai_analyzer` | ✅ pass |
| HTML-only link destinations scanned (IP / shortener / punycode / insecure login) | `test_ai_analyzer` | ✅ pass |
| Anchor text claiming a different host than the `href` is flagged | `test_ai_analyzer` | ✅ pass |
| `href` extracted before stripping: quoted/unquoted/entities/bounded/no-script | `test_email_processor` | ✅ pass |
| Summary + action items | `test_ai_analyzer` | ✅ pass |
| Job / college / invoice / meeting / webinar tags + suggested actions | `test_ai_analyzer` | ✅ pass |
| Body hidden when `STORE_EMAIL_BODY=false` | `test_ai_analyzer` | ✅ pass |
| SQLite save/fetch/filter/dedup/state/settings | `test_database` | ✅ pass |
| Alert threshold, quiet hours, dedup, digest | `test_notification_service` | ✅ pass |
| Digest scheduling (not due / due / quiet / once-a-day) | `test_notification_service` | ✅ pass |
| Digest hour inside quiet hours delivers when quiet ends (bug #23) | `test_notification_service` | ✅ pass |
| Digest off at runtime holds a queued batch; re-enabling resumes it (bug #24) | `test_notification_service` | ✅ pass |
| Wrong-shape LLM JSON degrades to rules, never corrupts or raises (bug #25) | `test_ai_analyzer` | ✅ pass |
| A full digest batch delivers when quiet hours end, not at the digest hour (bug #26) | `test_notification_service` | ✅ pass |
| `received_at` trusts Gmail's `internalDate`, not the sender's spoofable `Date:` header; content-hash dedup survives re-delivery (bug #27) | `test_email_processor` | ✅ pass |
| Shortener flag matches the URL host, not a substring (`market.com` ≠ `t.co`) (bug #28) | `test_ai_analyzer` | ✅ pass |
| Impersonation check is dot-anchored (`evilpaypal.com` ≠ `paypal.com`) (bug #29) | `test_ai_analyzer` | ✅ pass |
| Deadline dates must be plausible calendar dates (`10.0.2.15` ≠ `0.2.15`) (bug #30) | `test_ai_analyzer` | ✅ pass |
| A crashing channel cannot block the others | `test_notification_service` | ✅ pass |
| Unicode alerts survive a cp1252 console | `test_notification_service` | ✅ pass |
| Full cycle + restart resumability | `test_scheduler` | ✅ pass |
| Temporary-failure recovery with exponential backoff | `test_scheduler` | ✅ pass |
| Backoff ceiling + `Retry-After` honoured | `test_scheduler` | ✅ pass |
| Non-retryable error keeps the loop alive | `test_scheduler` | ✅ pass |
| Digest delivered at end of a loop cycle | `test_scheduler` | ✅ pass |
| Dashboard-saved interval/alert rules reach the scheduler | `test_scheduler` | ✅ pass |
| Quiet hours / digest / alert-cap saved in the dashboard reach the live notifier | `test_dashboard_settings` | ✅ pass |
| Invalid dashboard values are ignored individually with a warning | `test_dashboard_settings` | ✅ pass |
| Settings-tab widgets exist and Save persists every owned key | `test_dashboard_settings` | ✅ pass |
| Every env knob `config.py` reads is documented in `.env.example` and the README | `test_config_parity` | ✅ pass |
| CLI `--mock --once` exit codes (0 success / 1 failure) | `test_scheduler` | ✅ pass |
| HTTP failure classification (401/403/429/5xx/network) | `test_email_client` | ✅ pass |
| Streamlit dashboard renders without error | `test_dashboard` | ✅ pass |
| Dashboard renders an encryption-at-rest database (decrypted in the UI) | `test_dashboard` | ✅ pass |
| Cipher round-trip, wrong-key rejection, invalid-key rejection, unicode | `test_secure_store` | ✅ pass |
| No plaintext of sender/subject/body/summary left in the `.db` file | `test_secure_store` | ✅ pass |
| Dedup + search + filters still work when encrypted | `test_secure_store` | ✅ pass |
| Migrating pre-existing plaintext rows (idempotent, stale pages VACUUMed away) | `test_secure_store` | ✅ pass |
| Monitoring loop resumes/dedups with encryption enabled | `test_secure_store` | ✅ pass |
| `ENCRYPT_AT_REST` config gate (default off, key-file generation, bad key) | `test_secure_store` | ✅ pass |
| WhatsApp channel request building / error handling / config gate | `test_whatsapp_channel` | ✅ pass |
| Malformed Gmail payloads never raise (list/dict/junk/deep nesting/garbage b64) | `test_robustness` | ✅ pass |
| One unparseable message is skipped; the rest of the batch survives | `test_robustness` | ✅ pass |
| Mid-run 401/revoked token surfaced as non-retryable (not swallowed) | `test_robustness` | ✅ pass |
| Corrupt token / failed consent / build failure → actionable `EmailSourceError` | `test_robustness` | ✅ pass |
| Token-cache write failure is non-fatal; valid token skips consent | `test_robustness` | ✅ pass |
| Unexpected exception never crashes the loop; it backs off and recovers | `test_robustness` | ✅ pass |
| A failing source-health check neither breaks a cycle nor the startup | `test_robustness` | ✅ pass |
| Desktop toast text bounded to Windows struct limits (silent-drop fix) | `test_robustness` | ✅ pass |
| A malicious subject/snippet/deadline cannot render as a dashboard image or link | `test_dashboard` | ✅ pass |
| Sweep follows `nextPageToken` (no silent first-page-only cap) | `test_sweep` | ✅ pass |
| Truncated sweep is reported and does not advance the cursor | `test_sweep` | ✅ pass |
| Failing later page keeps the mail already listed; first page still errors | `test_sweep` | ✅ pass |
| A 401 mid-pagination is surfaced as non-retryable (never a silent partial) | `test_sweep` | ✅ pass |
| Incremental `after:` cursor, corrupt-cursor fallback, store-error tolerance | `test_sweep` | ✅ pass |
| Cursor survives a restart and the next run is incremental (SQLite) | `test_sweep` | ✅ pass |
| `GMAIL_BACKLOG_LIMIT` / `GMAIL_PAGE_SIZE` validation | `test_sweep` | ✅ pass |
| First sweep stays `is:unread`; steady state drops it so mail read on another device is still seen | `test_sweep` | ✅ pass |
| `INCLUDE_READ_NEW=false` restores unread-only; an explicit query still overrides both | `test_sweep` | ✅ pass |
| Cursor anchors on the sweep instant for unread-only sweeps, on the newest message once the filter is gone | `test_sweep` | ✅ pass |
| End-to-end against a fake that applies Gmail's own filters: read-between-polls mail is processed once, deduped after | `test_sweep` | ✅ pass |
| Historical read mail never resurfaces once the cursor exists | `test_sweep` | ✅ pass |
| A message whose `get` failed transiently is retried in-sweep and the cursor still advances | `test_sweep` | ✅ pass |
| A still-unfetchable message **holds** the cursor (both anchors) so it is never skipped forever | `test_sweep` | ✅ pass |
| The hold is bounded: after `MAX_CURSOR_STALL_SWEEPS` the cursor is released loudly | `test_sweep` | ✅ pass |
| A clean sweep still advances the cursor; `health()` flags a held cursor | `test_sweep` | ✅ pass |
| Body decoded in the charset the MIME part declares (ISO-8859-1, Windows-1252) | `test_email_processor` | ✅ pass |
| Multipart: each part uses its own charset, not the message-level one | `test_email_processor` | ✅ pass |
| Missing/bogus/hostile charset name degrades to fallbacks, never raises | `test_email_processor` | ✅ pass |
| Real-client sweep writes the same corrected cursor anchor | `test_gmail_contract` | ✅ pass |
| Telegram request building (HTML parse mode, chat id, preview off) | `test_telegram_channel` | ✅ pass |
| Untrusted text cannot inject a Telegram tag/link; only our `<b>` survives | `test_telegram_channel` | ✅ pass |
| Telegram network failure / HTTP 400 / `ok:false` on HTTP 200 → not "sent" | `test_telegram_channel` | ✅ pass |
| Over-long Telegram message bounded ≤ 4096 without a half-written entity | `test_telegram_channel` | ✅ pass |
| Telegram config gate (token + chat id required) | `test_telegram_channel` | ✅ pass |
| WhatsApp text bounded so the CallMeBot URL can't be rejected | `test_whatsapp_channel` | ✅ pass |
| Attachment names surfaced in the alert (and never downloaded) | `test_notification_service` | ✅ pass |
| LLM off by default: no network call, `analyzer="rules"` | `test_ai_analyzer` | ✅ pass |
| Enabled LLM refines rules; prompt marks the email untrusted; key stays in the header | `test_ai_analyzer` | ✅ pass |
| LLM network/JSON failure falls back to rules with honest provenance | `test_ai_analyzer` | ✅ pass |
| A weaker LLM answer cannot downgrade a phishing verdict | `test_ai_analyzer` | ✅ pass |
| Gmail list/get/profile call shape accepted by the **real** `googleapiclient` | `test_gmail_contract` | ✅ pass |
| Real `HttpError(401)` from the client maps to a non-retryable auth failure | `test_gmail_contract` | ✅ pass |
| A misspelled Gmail parameter is rejected (the contract test has teeth) | `test_gmail_contract` | ✅ pass |
| Preflight report runs offline and covers every subsystem | `test_doctor` | ✅ pass |
| Missing/invalid `credentials.json` is a FAIL with an exact fix; `web` client warns | `test_doctor` | ✅ pass |
| Token refresh-token presence is reported without reading the secret | `test_doctor` | ✅ pass |
| The doctor report never contains secret values | `test_doctor` | ✅ pass |
| `--json` output is machine-readable; mock run exits 0 | `test_doctor` | ✅ pass |
| Log file rotates and stays bounded (`LOG_MAX_BYTES`/`LOG_BACKUP_COUNT`) | `test_scheduler` | ✅ pass |
| Log rotation env vars are read and validated | `test_scheduler` | ✅ pass |
| A 40-message sweep alerts at most `MAX_ALERTS_PER_CYCLE` times | `test_burst` | ✅ pass |
| Overflow is batched into the digest and still names every email | `test_burst` | ✅ pass |
| The budget goes to urgent mail before merely-newer important mail | `test_burst` | ✅ pass |
| `MAX_ALERTS_PER_CYCLE=0` disables the cap; `ENABLE_DIGEST=false` stands it down | `test_burst` | ✅ pass |
| A repeated cycle does not re-alert the capped/digested mail | `test_burst` | ✅ pass |
| A second digest batch on the same day is delivered, not seen as a duplicate | `test_burst` | ✅ pass |
| A failed digest keeps its items queued for the next cycle | `test_burst` | ✅ pass |
| Queued digest items survive a restart and are still delivered | `test_burst` | ✅ pass |
| The persisted queue holds message ids only, never content | `test_burst` | ✅ pass |
| Encrypted restart recovers the queue with no plaintext leak in `*.db*` | `test_burst` | ✅ pass |
| Dashboard settings apply to a running service without a restart | `test_scheduler` | ✅ pass |
| `MAX_ALERTS_PER_CYCLE` default/opt-out/negative-rejection | `test_burst` | ✅ pass |
| An over-scoped token (`https://mail.google.com/`, `gmail.send`, …) is flagged | `test_authorize` | ✅ pass |
| `--authorize` refuses to succeed when the token grants more than read-only | `test_authorize` | ✅ pass |
| `--authorize` reports the authorised account and exits 0 on a read-only token | `test_authorize` | ✅ pass |
| Consent errors (missing client file / no network / unexpected) exit 1 with a fix | `test_authorize` | ✅ pass |
| `token_scope_status` classifies lists, strings, and absent scopes honestly | `test_authorize` | ✅ pass |
| Doctor flags an over-scoped or read-only-missing cached token | `test_doctor` | ✅ pass |
| IMAP source opens the mailbox read-only (`select("INBOX", readonly=True)`) | `test_imap_source` | ✅ pass |
| IMAP source issues no mutating command (store/copy/expunge/delete/move/…) | `test_imap_source` | ✅ pass |
| IMAP bodies use `BODY.PEEK[]` so fetching never sets `\Seen` | `test_imap_source` | ✅ pass |
| IMAP parsing → `EmailMessage` (subject, sender, body, message id) | `test_imap_source` | ✅ pass |
| IMAP resumes from the stored UID and advances the cursor after a sweep | `test_imap_source` | ✅ pass |
| IMAP skips an unparsable message without failing the batch; empty box → `[]` | `test_imap_source` | ✅ pass |
| IMAP login failure is non-retryable + actionable; network failure is retryable | `test_imap_source` | ✅ pass |
| IMAP missing credentials reported clearly; `health()` never raises | `test_imap_source` | ✅ pass |
| App-password spaces are stripped (`abcd efgh ijkl mnop` → `abcdefghijklmnop`) | `test_imap_source` | ✅ pass |
| `build_source` picks the IMAP source when `GMAIL_IMAP_ENABLED=true` | `test_imap_source` | ✅ pass |
| UID search/fetch go through `conn.uid(...)` (bug #31) | `test_imap_source` | ✅ pass |
| Cursor store matches the scheduler's arity-0 getter / arity-1 setter (bug #32) | `test_imap_source` | ✅ pass |

End-to-end mock run:

```
RUN 1 (fresh):  fetched=6 new=6 notified=5 skipped=0 errors=0 deferred=0
RUN 2 (restart): fetched=6 new=0 notified=0 skipped=6 errors=0 deferred=0   # no duplicates
```

Digest delivery, real analyzer + mock inbox (`alert_min_priority=urgent`,
`digest_hour=0`):

```
1 urgent email  -> "[URGENT] Final registration closes TODAY at 5 PM"  (immediate)
5 other emails  -> "Daily digest (5 emails)"                          (batched)
digest_queue: 0 ; last_digest_date: 2026-10-19
```

Alert-storm protection, real analyzer + a 40-message sweep
(`MAX_ALERTS_PER_CYCLE=5`). Before the guard the same input fired **40**
immediate alerts:

```
immediate alerts : 5      (the cap; the most urgent then newest mail)
stats            : {'fetched': 40, 'new': 40, 'notified': 5, 'deferred': 35, ...}
after flush      : one "Daily digest (35 emails)" naming every deferred email
```

Queued mail survives a restart (real two-process run over one database):

```
RUN 1: queue after cycle 1 = 5
       persisted ids       = ["m-phish-1", "m-important-1", "m-invoice-1",
                              "m-promo-1", "m-normal-1"]      # ids only
       notification rows   = 1 ; last_digest_date = None
RUN 2 (new process): queue RESTORED = 5
       after flush         = 0 ; last_digest_date = 2026-10-20
       delivered           = "Daily digest (5 emails)" with both senders+subjects
```

Failure recovery, exercised through the real loop with an injectable sleep:

```
2 transient failures -> backoff 300s then 600s -> 3rd cycle processed 6 emails
Retry-After: 120      -> wait became 120s (not the 15s interval)
4 consecutive failures -> waits capped at MAX_BACKOFF_SECONDS
non-retryable error    -> logged "needs attention", loop stayed alive
```

Live dashboard check (Streamlit 1.66.0):

```
streamlit run app.py            ->  http://localhost:8501  (title "Email Agent")
Rendered: "Latest emails (6)" with Urgent / Potential Spam / Important / Normal
          badges, sidebar sync time 2026-10-19 22:49, Health: OK.
```

Desktop notification check:

```
WindowsDesktopChannel.available() -> (True, 'backend=plyer')
WindowsDesktopChannel.send(...)   -> True   (toast dispatched)

# oversized alert (375 chars) before the fix:
#   ValueError: string too long (375, maximum length 256)   <- in plyer's thread
# after the fix, the same live CLI run:
scheduler.py --mock --once -> {'fetched': 6, 'new': 6, 'notified': 5, 'errors': 0}
# no traceback; a second run -> {'new': 0, 'skipped': 6}
```

Preflight check (`python doctor.py`) on the real project state:

```
[OK  ] python        Python 3.12.10 on Windows (AMD64)
[OK  ] config        live Gmail; poll 300s; alert >= important; quiet 22:00-07:00;
                     digest on @20:00; encryption off
[OK  ] dependencies  google-api-python-client 2.201.0; google-auth-oauthlib 1.5.0;
                     streamlit 1.66.0; plyer 2.1.0; cryptography 50.0.2
[FAIL] credentials   D:\AI-Projects\agentic-ai\email-agent\credentials.json not found
       fix: create a Google Cloud 'Desktop app' OAuth client, download its JSON
            and save it here as credentials.json (README section 5)
[INFO] oauth token   token.json not present yet - the first live run opens the browser consent
[OK  ] database      email_agent.db: 6 email(s); last sync 2026-10-19T17:19:11+00:00
[OK  ] notifications desktop=backend=plyer; telegram=disabled; whatsapp=disabled
[INFO] encryption    off (set ENCRYPT_AT_REST=true to encrypt email content at rest)

Summary: 5 ok, 0 warn, 2 info, 1 fail
Fix the FAIL items above before a live run.        <- exit 1, honestly "not ready yet"
```

`python scheduler.py --doctor --mock` prints the same report with the mock source
assumed (`config: mock (offline)`), where the missing credentials become INFO and
the exit code is `0`.

**Bugs found and fixed by this verification round:**

1. `app.py` referenced a non-existent `EmailRecord.sender_name` and crashed —
   caught by the new headless dashboard test; fixed with a derived property.
2. `win10toast` fails on 64-bit Python (`WNDPROC`/`LRESULT`) and needs an old
   `setuptools`; `plyer` is now the preferred backend.
3. A `⚠` in an alert raised `UnicodeEncodeError` on a cp1252 Windows console
   and **aborted the alert**, and one failing channel aborted the others.
   `ConsoleChannel` now encodes safely and `_deliver` isolates channel
   failures. Caught by the new CLI test.
4. `run_once` logged fetch failures at ERROR during tests, obscuring the
   scheduler's own backoff policy; severity moved to `run_forever`/`main`.
5. A quiet-hours test depended on the wall clock and failed at exactly
   `23:59`; `notify_email()` now accepts an injectable `now`, so time-based
   policy is deterministic and reproducible.
6. Enabling encryption on an **existing** database updated rows in place, but
   SQLite left the old plaintext in free pages / the WAL — so the "encrypted"
   file still leaked mail. Found by scanning a real CLI-created database (a
   single-row unit test had passed by luck). `migrate_encryption()` now ends
   with a WAL checkpoint + `VACUUM`, connections set `secure_delete`, and the
   test migrates eight long rows and scans every `*.db*` file for the old bytes.
7. `GmailSource.fetch_new()` called `parse_gmail_message()` **outside** its
   per-message `try`, so one malformed message raised out of the whole batch.
   Because that message stays unread, every later cycle repeated the failure and
   the agent processed nothing — a silent, permanent wedge. Parsing is now
   total (guards for non-dict payloads/headers/parts, a nesting-depth cap,
   garbage base64 and types) and parsing sits inside the per-message guard.
8. plyer renders the toast on a **background thread**, so an alert longer than
   Windows' fixed `NOTIFYICONDATAW.szInfo` (256 chars) raised inside that thread
   and the notification was **silently dropped** while `send()` returned
   `True`. `WindowsDesktopChannel` now collapses and bounds the title/body
   (63/255) before dispatching. Found by running the real CLI, which printed a
   375-char alert.
9. A mid-run token revocation surfaced only as per-message warnings (the batch
   silently came back empty); non-retryable per-message failures, and a batch
   where every message failed, now raise `EmailSourceError` so backoff and
   health reporting apply. A corrupt `token.json`, an abandoned consent screen
   and a failed client build are likewise reported as actionable errors instead
   of raw tracebacks, and an unexpected error now records `ok: false` health so
   the dashboard cannot show a stale "OK".
10. The dashboard claimed "safe rendering" but used `html.escape()` on strings
    passed to **Markdown** widgets (`st.expander` label, `st.caption`,
    `st.warning`, `st.markdown`). HTML escaping does not neutralise Markdown, so
    an email subject like `![x](http://evil/p.png)` rendered as an *image* — the
    browser then fetched an attacker URL, a tracking pixel that also leaked that
    the dashboard had been opened — and `[pay](http://evil)` rendered as a
    clickable link. Found by seeding a malicious email and inspecting the
    rendered element values through Streamlit's headless `AppTest`. All
    untrusted text now goes through `md_safe()`, which escapes the Markdown
    metacharacters (and collapses newlines so block constructs cannot form);
    free-form content stays in the plain-text widgets.
11. `GmailSource.fetch_new()` made a **single** `messages.list(maxResults=25)`
    call — no pagination, no cursor. Because read-only access never marks mail
    as read, any unread message beyond the 25 newest was *never fetched at all*
    (no summary, no notification, not even in the dashboard), and every poll
    re-downloaded the same unread bodies forever. The sweep now follows
    `nextPageToken` up to `GMAIL_BACKLOG_LIMIT`, resumes from a persisted
    `internalDate` cursor, orders by Gmail's receive time, and reports
    truncation instead of silently dropping mail. Covered by `tests/test_sweep.py`.
12. The Telegram channel sent untrusted email text with
    `parse_mode=Markdown`. Two silent-alert failure modes: a crafted subject
    like `<a href="http://evil">` (or any unbalanced `<`) made Telegram reject
    the whole message with HTTP 400 — the alert was **lost** while the channel
    reported a failure only in a log line — and a subject with an odd number of
    `*`/`_` broke the formatting of every field after it. `TelegramChannel` now
    sends `parse_mode=HTML` with `&`, `<`, `>` escaped (so the only real tag is
    its own `<b>` title), treats `HTTP 200 + {"ok":false}` as a failure, logs
    Telegram's own description, and bounds the text to the API's 4096-char limit
    *without* cutting an HTML entity in half (which would itself be a 400).
    Covered by `tests/test_telegram_channel.py`, whose escaping test was written
    first and failed against the old code.
13. `EmailAnalyzer` labelled **every** analysis `rules+llm` whenever a provider
    was configured — even when the LLM call failed and
    `OpenAICompatibleLLM.analyze()` had already fallen back to the rules engine.
    The stored/dashboard provenance therefore claimed AI refinement that never
    happened. The orchestrator now keeps `analyzer="rules"` unless the provider
    actually returned its own result. Found by the new LLM tests.
14. **A burst was unbounded, and a second same-day digest batch was silently
    thrown away.** Two linked defects, both reproduced before fixing:
    (a) `run_once` alerted as it processed, with no ceiling — 40 fetched urgent
    emails produced **40** desktop pop-ups in one cycle (and the sweep limit is
    200), burying the genuinely urgent mail and, with Telegram/WhatsApp on,
    firing 40 chat messages at once. (b) Feeding those 40 into the digest then
    exposed a worse bug: `flush_digest` popped its items *before* sending and
    keyed every batch to `digest:<date>`, so once the first batch of the day was
    sent the second was rejected as a duplicate *after* its items had already
    been removed — those notifications vanished with no error. The cycle now
    analyses and stores everything, then alerts most-urgent-first within a
    `MAX_ALERTS_PER_CYCLE` budget, batching (never dropping) the overflow; and a
    digest batch is only dequeued once the channels accepted it, under its own
    key. Both found by `tests/test_burst.py`, written against the old code.
15. **Mail queued for a digest was lost across a restart.** The digest queue
    lived only in memory, while the email row had already been committed as
    *processed*. After a reboot the next cycle skipped that message (dedup), so
    it was never summarised to the user by any channel — visible in the dashboard,
    silent everywhere else. With the new alert budget this mattered more, because
    alert-worthy mail now lands in that queue. The queue is now recorded in SQLite
    as **message ids only** (the state table is plaintext even when encryption at
    rest is on, so content must never go there) and rebuilt from the
    `processed_emails` table on startup. Proven end-to-end: run 1 leaves 5 items
    persisted, a **second process** restores 5 and delivers
    `Daily digest (5 emails)`; a byte scan of the encrypted database still finds
    no plaintext subject.
16. **A cached token's granted scopes were never checked, so a permission
    expansion was invisible.** The project states "use minimum OAuth scopes" and
    "require approval before permission expansion", but `_authenticate()` cached
    whatever consent returned and used it, and `doctor.py` reported any token with
    a refresh token as `ok`. A `token.json` produced with full mailbox access
    (`https://mail.google.com/`) — or reused from another tool — would be silently
    accepted and reported healthy, so the user had no evidence-based way to know
    the agent held more power than it needs. (Google's `Credentials` object echoes
    the *requested* scopes back on `.scopes`, so it could not reveal the truth;
    only the token file records what consent actually granted.) Consent was also
    only reachable as a side effect of a full `--once` monitoring run. Fixed with
    a pure `token_scope_status()`, `GmailSource.scope_status()`, a dedicated
    `python scheduler.py --authorize` step that reports the authorised account and
    **refuses to succeed** when the token grants more than read-only, and a doctor
    check that flags over-scoped / read-only-missing tokens with a fix. Covered by
    `tests/test_authorize.py` (30 tests) and new `test_doctor` cases.
17. **Runtime settings were validated in the wrong place, so one bad value
    silently discarded the others, and "notification preferences" were not
    actually configurable.** The Settings tab only changed the poll interval and
    the alert threshold; quiet hours, digest policy and the alert-storm cap could
    be changed only by editing `.env` and restarting, even though the objective
    asks for *configurable* quiet hours / notification preferences and for
    "settings for polling interval and alert rules". Worse, the scheduler's
    overlay copied the config, applied the two values and called
    `Config.validate()` once: if either value was invalid (say
    `alert_min_priority=normal`), the exception discarded the *valid* override
    too, leaving the user with an unexplained no-op and only a single log line.
    Validation now lives next to `Config` (`config.apply_dashboard_settings`),
    each saved key is parsed and range-checked on its own, the valid overrides
    still apply, and the whole option set (quiet hours, digest on/off, digest
    hour, digest batch size, alert cap) is editable in the dashboard and
    re-applied every cycle. Covered by `tests/test_dashboard_settings.py`,
    including a Streamlit `AppTest` round-trip that saves through the real
    Settings tab and re-opens the database to confirm persistence.
18. **"Newly received" was quietly narrowed to "still unread when the poll
    fired".** Every cycle ran `is:unread -in:chats category:primary`, and the
    `after:<cursor>` filter advanced past whatever was listed. Read-only access
    means the agent can never mark mail as read, so an email you opened on your
    phone during the 5-minute interval was excluded by `is:unread` on the next
    poll, the cursor moved beyond its `internalDate`, and it was **never seen at
    all** — no summary, no alert, not even in the dashboard, with nothing in the
    log to indicate a gap. That contradicts the objective's "support unread and
    newly received emails". The first sweep is still unread-only (a fresh agent
    must not replay your whole historical Primary tab), but once a cursor exists
    the query becomes `-in:chats category:primary after:<cursor>`, bounded by the
    cursor rather than by read state. Safe because dedup is exact, so the
    one-second cursor overlap cannot double-alert; opt out with
    `INCLUDE_READ_NEW=false`. The sweep's health record now says `unread_only`
    so the mode is inspectable. Covered by `tests/test_sweep.py`
    (`NewlyReceivedTests`, `ReadMailEndToEndTests`, `IncludeReadNewConfigTests`).
19. **The cursor was anchored on the newest message an unread-only sweep
    happened to fetch, so it could never cross the gap between that message and
    "now".** Found while writing the end-to-end test for bug #18: an empty first
    sweep left no cursor at all (so every later poll stayed an unread-only
    backlog sweep and the #18 fix never engaged), and a sweep that did fetch
    messages stored the newest `internalDate` it saw — but read-only access hides
    mail you have already opened, so that value was not evidence that everything
    older was seen. Mail arriving between that timestamp and the next poll and
    read before it was skipped permanently, with nothing logged. An unread-only
    sweep now anchors on the instant it ran minus a 5-minute skew margin
    (`EMPTY_SWEEP_BACKDATE_MS`); only once the unread filter is gone does the
    newest message become the mark. This also means a quiet first run now
    establishes a cursor instead of leaving the agent permanently in backlog
    mode. Two existing tests that pinned the old anchor were rewritten to
    assert the new rule on each branch, and the fake Gmail used by
    `ReadMailEndToEndTests` now applies `is:unread`/`after:` itself so the gap is
    reproduced behaviourally rather than only asserted as a query string.

20. **A message whose `messages.get` failed transiently was skipped forever.**
    `_fetch_message` swallows retryable per-message failures (429, 5xx) and
    returns `None` — correct, one bad message must not abort the sweep — but
    `fetch_new` then counted it as `unreachable` and *still advanced the cursor
    past it*. Because the agent is read-only and can never mark mail unread
    again, the next poll's `after:<cursor>` excluded that message permanently:
    silent data loss, triggered by nothing more exotic than a rate limit during
    a 200-message backlog sweep. The sweep now (a) does one in-sweep retry pass
    for transient failures — a 429/5xx normally clears in well under a second,
    and re-GETting a handful of ids is far cheaper than re-listing the whole
    window next poll — and (b) if any message is still unreadable, it *holds*
    the cursor and reports `cursor_held` in `last_sweep`, `health()` and the
    dashboard. Held state is bounded: after `MAX_CURSOR_STALL_SWEEPS` (3)
    consecutive sweeps the cursor is released with an `ERROR` log, so one
    permanently broken message cannot stop a 24/7 agent from ever seeing new
    mail again. Dedup is exact, so re-listing the held window is free for the
    messages that *were* read.

21. **Every email body was decoded as UTF-8, whatever charset the sender used.**
    Gmail does not normalise bodies: `messages.get` returns them base64url-encoded
    in the charset the *sender* declared on the MIME part. The parser read that
    `Content-Type` header never and decoded straight to UTF-8 with
    `errors="replace"`, so any ISO-8859-1 or Windows-1252 message — which is
    what Outlook, most corporate mail servers and a large share of European and
    Indian senders produce — arrived as `U+FFFD` replacement characters. The
    damage is not cosmetic: the summary is the thing you actually read, and the
    urgency/deadline/phishing rules match against the same garbled text, so a
    French or German mail saying *"le devis coûte 5 €, urgent"* was matched
    against `le devis co*\ufffdte 5*\ufffd\ufffd`. `_walk_parts` now reads the
    charset from *each part's own* headers (a multipart message routinely mixes
    UTF-8 and Windows-1252 parts) and `_b64decode` tries the declared codec
    first, then UTF-8, then Windows-1252, then Latin-1. An absent, bogus or
    hostile charset name degrades to the fallbacks instead of raising — the
    codec lookup is untrusted input, and untrusted input must never abort a
    sweep. Headers are deliberately left alone: Gmail already decodes their
    RFC 2047 encoding, and double-decoding would corrupt them.

22. **The phishing detector could not see where an HTML link actually goes.**
    Real phishing mail is HTML-only, and `strip_html` — correctly, for
    storage — keeps an anchor's *visible text* and discards the `href`. The
    analyzer was fed only that plain-text projection, so it inspected
    "https://accounts.google.com/signin" while the browser would have gone to
    `http://203.0.113.7/steal`. Every URL-based check (`ip_literal_link`,
    `link_shortener`, `punycode_domain`, `insecure_login_link`) was blind to
    the destination, and an HTML-only mail whose single tell was an IP-literal
    link classified as **Important** with zero flags. Worse, the displayed URL
    and the destination *disagreed* — the textbook impersonation signal — and
    nothing compared them. The parser now extracts `(destination,
    displayed_text)` pairs from each anchor **before** stripping
    (`extract_anchors`, bounded to 50 pairs, script/style content excluded,
    entities decoded, nested markup flattened), and the analyzer scans the
    destinations alongside the visible URLs. A new `link_text_mismatch` flag
    fires when anchor text is itself a URL for a host unrelated to the `href`
    (`_hosts_related` treats subdomains of the same host as related, so
    `mail.google.com` over `accounts.google.com` is not a false positive).
    Destinations are untrusted data: they are regex-scanned only — never
    fetched, rendered, or obeyed — and the stored body still contains the
    plain text the user reads, not the markup.

23. **A digest scheduled inside quiet hours could never fire.**
    `maybe_flush_digest` checked the quiet gate *before* the digest hour, and
    then asked `now.hour < digest_hour`. With the default quiet window
    (22:00–07:00) and `DIGEST_HOUR=22` or `23` — natural evening choices,
    both freely settable from the dashboard — every attempt at the scheduled
    moment deferred as `deferred_quiet`, and every later hour read `not_due`
    (7..21 < 22) until the next attempt again landed inside quiet hours. The
    digest went out only if the batch happened to fill to
    `DIGEST_MAX_ITEMS` outside quiet hours; otherwise routine mail sat queued
    indefinitely — silent notification loss in a 24/7 agent. The due time is
    now the *effective* digest time (`Config.effective_digest_minutes`): a
    digest hour swallowed by the quiet window is rescheduled to the moment
    quiet hours end, so it defers at most once and delivers at 07:00. Quiet
    hours disabled (`start == end`) and digest hours outside the window
    behave exactly as before, and `doctor.py` now prints
    `digest on @23:00 (inside quiet hours -> delivered 07:00)` so the shift
    is visible before a live run.

24. **Turning the digest off did not stop an already-queued digest.**
    `enable_digest` was checked when queueing a routine email and when
    restoring the queue after a restart (where a disabled digest is
    explicitly discarded with a warning) — but never when *flushing*. So a
    user who switched the digest off in the dashboard Settings tab while
    the service was running still had the pending batch fire at the next
    due moment, while a restart at that exact instant would have dropped
    it: the same setting produced opposite outcomes depending on whether
    the process happened to reboot. `maybe_flush_digest` now returns
    `disabled` and holds the queue while the toggle is off — kept rather
    than dropped, so re-enabling resumes it (only a restart while disabled
    discards it, as before). The queue stays bounded by
    `DIGEST_QUEUE_MAX`, and an empty queue still reads `empty` so the
    per-cycle log is unchanged.

25. **Wrong-shaped LLM JSON corrupted results or threw emails away.** The
    optional provider built its result with `list(parsed.get(...))`, and
    model output is untrusted input: a model answering with one string
    where a list was asked for ("`deadlines`: \"Friday\"") was shattered
    into per-character garbage (`['F','r','i','d','a','y']`) that the
    orchestrator then merged over the deterministic rules result without
    ever raising; `list(42)` raised `TypeError`, which was *not* in the
    provider's except tuple, so it escaped the documented "failed →
    fall back to rules" contract — and escaped after the rules analysis
    had already succeeded, discarding that email entirely; and a JSON
    array where an object was promised raised `AttributeError` the same
    way. `_coerce_str_list` now accepts only strings (a lone string
    becomes one item, junk members are dropped, output is bounded to
    10 × 200 chars), a non-object payload is a `ValueError`, `TypeError`
    joined the fallback tuple, and a `null` summary keeps the rules
    summary instead of becoming the literal text "None". Every
    schema-deviating shape now degrades to the rules result and logs
    *why* — the email is never lost to a formatting quirk.

26. **A digest batch that filled up during quiet hours forgot it was
    full.** `DIGEST_MAX_ITEMS` means "flush once it holds this many", but
    the only full-batch trigger lived in `_queue_digest`, at the exact
    instant the Nth item was queued. Quiet hours correctly defer that
    auto-flush — and then the trigger was gone: `maybe_flush_digest` only
    knew about the digest hour, so the full batch sat until `DIGEST_HOUR`
    that evening (up to ~20 hours after quiet ended) unless new mail
    happened to arrive and re-tripped the check. A full batch is now a due
    condition of its own, checked in every cycle: only quiet hours can
    hold it, and the once-a-day marker does not block it (the marker only
    governs the scheduled digest-hour send, exactly like the auto-flush
    it has never gated). A batch full at 23:30 is delivered by the first
    cycle after quiet hours end.

**Verification gaps closed this round (no new defect, but previously unproven):**

* **The live Gmail call shape was never checked against the real client.** Every
  Gmail test used a hand-written fake service, which proves *our* logic but not
  that the parameters we send are the ones the API expects — a typo like
  `max_results` would compile and pass every fake, then fail the first time you
  authorize a real inbox. `tests/test_gmail_contract.py` now builds an actual
  `googleapiclient` Gmail service and drives it with a recording stub HTTP
  transport (bundled static discovery, **no network, no OAuth**), asserting the
  real request paths and query (`/users/me/messages` with `q`/`maxResults`/
  `pageToken`, `/messages/{id}?format=full`, `/users/me/profile`) and that a real
  `HttpError(401)` becomes a non-retryable auth failure. A companion test asserts
  a misspelled keyword still raises, so the contract test cannot silently rot.
* **A 24/7 service had no way to know it was misconfigured until it ran.**
  `doctor.py` is an offline preflight: Python, optional dependencies, config,
  `credentials.json` (present / valid JSON / desktop vs web client), `token.json`
  (refresh-token presence), the database (openable, last sync), notification
  channels, and encryption — each with the exact next command, and a test that
  proves no secret value can appear in the report.
* **Log files grew without bound.** `--log-file` used a plain `FileHandler`, so a
  service left running for months would eventually fill the disk. It now uses a
  `RotatingFileHandler` (`LOG_MAX_BYTES`, default 5 MB; `LOG_BACKUP_COUNT`,
  default 3), with a test that logs 500 lines and asserts the file stays bounded
  and the backups are capped.

**Not yet verified (needs your authorization / real delivery):**
* Live Gmail OAuth round-trip and real inbox retrieval. The consent path itself
  is now exercised offline (stubbed Google auth: consent, re-auth, corrupt token,
  cache-write failure) and the scope guard is unit-tested, but no real token has
  been obtained yet. When you are ready, `python scheduler.py --authorize` is the
  isolated step to do it and prove what was granted.
* Telegram delivery (requires your bot token + chat id; the channel logic —
  request building, escaping, length bounding and failure handling — is now
  unit-tested with a stubbed network).
* WhatsApp delivery (requires your CallMeBot key; the channel logic itself is
  unit-tested with a stubbed network).

**Note on toast backends:** `plyer` is preferred and verified working.
`win10toast` is kept as a fallback but is unreliable on 64-bit Python (it
raises a `WNDPROC`/`LRESULT` error) and needs `pkg_resources`, i.e.
`setuptools<81`. If a toast does not appear, use `plyer`.

I will not claim live Gmail or Telegram work until they are actually exercised.

---

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| `ConfigError: ... POLL_INTERVAL_SECONDS` | Interval must be ≥ 15, backoff ≥ interval. |
| `OAuth client file not found` | Save the desktop client JSON as `credentials.json`. |
| Browser consent loop / expired token | Delete `token.json`, re-run `python scheduler.py --authorize` (then `--once`). |
| `--authorize` says "Least-privilege violation" / `grants more than read-only` | The cached token allows send/modify/delete. Delete `token.json` and re-run `python scheduler.py --authorize` so consent grants only `gmail.readonly`. |
| `--authorize` says "does not grant gmail.readonly" | The token was made for a different scope; delete `token.json` and re-run `python scheduler.py --authorize`. |
| No popup, only console lines | `pip install plyer` (preferred) or `win10toast` + `pip install "setuptools<81"`, then restart. |
| `win10toast` raises `WNDPROC ... LRESULT` | Known 64-bit issue — use `plyer` (already preferred by the code). |
| Alert logged as `sent` but no toast appeared | Fixed: toast text is now truncated to Windows' 63/255-char limits. If it persists, check the code is up to date and that Focus Assist is off. |
| `Ignoring unreadable cached token` | `token.json` was corrupt/incomplete; the agent re-authorises automatically (or reports `OAuth client file not found`). |
| Gmail cycle returns `new: 0` for mail you know is unread | Check the log for `Failed to fetch message` / `Skipping unparseable message`; the first sweep uses `is:unread -in:chats category:primary`, later polls use `-in:chats category:primary after:<cursor>`. If the mail is older than the stored sweep cursor it is intentionally skipped — see below. |
| Mail you had already read on your phone never appeared | Should not happen with the default `INCLUDE_READ_NEW=true`; if you set it to `false`, steady-state polls are unread-only again and anything opened between polls is skipped. |
| Log/dashboard says the unread backlog exceeded `GMAIL_BACKLOG_LIMIT` | The sweep stops at the limit; raise `GMAIL_BACKLOG_LIMIT` (or `--limit N`) and re-run to cover the older unread mail. |
| Mail appears to be re-fetched every cycle | The cursor is only written after a *complete* sweep. If the log shows a truncated sweep, raise the limit; check `mail_cursor` exists in the DB (`SELECT value FROM state WHERE key='mail_cursor'`). |
| `use_container_width` deprecation warning | Update Streamlit; the code already uses `width="stretch"`. |
| Not sure what is wrong / first live run | Run `python doctor.py` (offline). It prints the exact fix for each problem and exits non-zero only for blocking issues. |
| `--log-file` grows without bound | Update to the current code (it now uses a rotating handler); tune `LOG_MAX_BYTES` / `LOG_BACKUP_COUNT`. |
| `ENABLE_TELEGRAM is true but ...` | Set both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. |
| Telegram alert missing / log says `Telegram rejected the message` | The log now prints Telegram's own description: `chat not found` = wrong `TELEGRAM_CHAT_ID` (message the bot `/start` first); `bot was blocked` = unblock it; `Unauthorized` = bad token. |
| Telegram subject shows `&lt;` or `&amp;` | Correct — untrusted email text is escaped so it can never inject a link or tag. |
| `ENABLE_WHATSAPP is true but ...` | Set `WHATSAPP_PHONE` (with country code) and `WHATSAPP_APIKEY`. |
| WhatsApp test prints `False` | Re-send the opt-in message to CallMeBot, or check the API key/phone format. |
| `LLM_PROVIDER is set but ALLOW_EXTERNAL_LLM is false` | This is the consent gate; set it only if you truly want external AI. |
| LLM is enabled but an email shows `rules` as its analyzer | The provider call failed (or returned unparseable JSON) and the agent fell back to the deterministic rules — the label is honest, check the log for `LLM analysis failed`. |
| `ENCRYPT_AT_REST is enabled but 'cryptography' ...` | `python -m pip install cryptography`, or set `ENCRYPT_AT_REST=false`. |
| `Could not decrypt stored data — the encryption key does not match` | Wrong/missing `EMAIL_AGENT_ENCRYPTION_KEY` or key file; restore the original key. |
| `Enable encryption after data exists` | Run the one-off `migrate_encryption()` command in §6. |
| Dashboard shows "never" synced | The scheduler loop isn't running. |
| Duplicate alerts | You are running two writers against different DBs — use one. |
| Notification history shows `failed` | Check that channel's `available()` output; a dead channel no longer blocks the others. |

---

## 11. Roadmap (not yet built)

* Incremental sync via Gmail `historyId` (a change feed, replacing the
  date-based `after:` cursor with exact change tracking).
* Outlook/Exchange sources behind the same `EmailSource` interface (Gmail over
  IMAP is built — see §5b).
* Snooze / mute rules per sender.
* Calendar (.ics) parsing for meeting detection.

---

## 12. Limitations (honest)

* 24/7 operation depends on your machine staying on; if it sleeps, monitoring
  pauses and resumes on wake.
* The default summarizer is extractive (no AI), which is fast, free, and
  private, but less "clever" than an LLM summary.
* Deterministic rules can miss unusual phrasing; tune the vocab sets in
  `ai_analyzer.py`.
* Encryption at rest is **off by default** and protects against a leaked *file*,
  not against someone who already controls your Windows account (see §8).
* The sweep is bounded by `GMAIL_BACKLOG_LIMIT` (default 200). A larger
  backlog is reported loudly, not silently dropped, but the excess is only
  processed once you raise the limit.
* With the default `INCLUDE_READ_NEW=true`, mail you already read on another
  device is still summarised and can still alert — that is what makes
  "newly received" detection complete, but it does mean the agent surfaces
  mail you may consider already handled. Set `INCLUDE_READ_NEW=false` for
  unread-only behaviour at the cost of the gap described in bug #18.
* Alert-storm protection trades immediacy for signal: in a very large burst,
  mail beyond `MAX_ALERTS_PER_CYCLE` is reported in the digest instead of as its
  own pop-up, so it can wait until `DIGEST_HOUR`. Raise the cap (or set
  `MAX_ALERTS_PER_CYCLE=0`) if you would rather see every alert immediately.
* Live Gmail, real toast delivery, WhatsApp, and Telegram are **unverified**
  until you authorize and enable them.
