# Contributing

Thanks for your interest. This project is a local-first, privacy-respecting
email assistant. Contributions that keep it **safe, deterministic by default,
and honest** are welcome.

## Ground rules

1. **Never commit secrets.** `.env`, `credentials.json`, `token.json`, the
   `data/` directory, and any `*.db*` file are git-ignored. Do not remove those
   rules, and do not paste real credentials into an issue or a pull request.
2. **Email content is untrusted data.** Code must never execute, follow, or
   trust instructions found in a message. Links are scanned as data, never
   fetched; attachments are reported by name, never downloaded.
3. **Stay read-only.** The agent must never gain the ability to send, delete,
   or modify mail. Keep the mailbox opened with `readonly=True` (IMAP) or the
   `gmail.readonly` scope (API).
4. **Deterministic first.** Rules do the work by default. Any LLM use stays
   opt-in, behind `ALLOW_EXTERNAL_LLM=true`.

## Development setup

```bash
git clone https://github.com/vikrambtech2025-png/email-agent.git
cd email-agent
python -m venv .venv
# Windows
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Nothing above needs real credentials: the suite and the mock source run fully
offline.

## Before you open a pull request

Run all four:

```bash
python -m unittest discover -t . -s tests   # all tests must pass
python -m compileall -q -x "\.venv" .       # syntax gate
python doctor.py --mock                     # offline preflight
```

## Test-first is expected

For a bug fix, add a **failing test that reproduces the bug first**, then fix it.
The project keeps a running list of fixed defects in the README's coverage
table, each with the test that guards it. Match that style.

## Commit messages

Use clear, imperative subjects, e.g.:

```
Fix IMAP search to use UID addressing instead of a raw UID filter

imaplib.search(None, "UID ALL") emitted "UID UID ALL", which Gmail
rejected with "SEARCH command error: BAD". Route search and fetch
through conn.uid(...) and add a regression test.
```

## Reporting a bug

Open an issue using the template. Include your OS, Python version, the exact
command, and the error text. **Redact anything private** — senders, subjects,
tokens, and passwords must not appear in an issue.
