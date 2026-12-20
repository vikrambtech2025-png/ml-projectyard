"""Streamlit dashboard for the Email Reader & Notification Agent.

Run with:  ``streamlit run app.py``

Safety: all message content is treated as untrusted. Streamlit renders Markdown
in ``markdown``/``caption``/``warning``/``error``/``expander`` widgets, so HTML
escaping alone is **not** enough — ``![x](http://evil/p.png)`` would render as an
image (the browser then fetches an attacker URL: a tracking pixel) and
``[pay](http://evil)`` would render as a clickable link. Every untrusted string
is therefore passed through :func:`md_safe`, which escapes both HTML and the
Markdown metacharacters, and free-form content uses the plain-text widgets
(``st.text``/``st.text_area``) which never interpret markup.
"""

from __future__ import annotations

import json
from datetime import datetime, time
from pathlib import Path

import streamlit as st

from config import Config
from database import Database
from email_client import MAX_CURSOR_STALL_SWEEPS

st.set_page_config(page_title="Email Agent", page_icon="📬", layout="wide")


@st.cache_resource
def get_db(
    path: str,
    encrypt_at_rest: bool = False,
    key: str = "",
    key_file: str = "",
) -> Database:
    """Open the database, building the at-rest cipher when it is enabled.

    Streamlit caches by the primitive arguments, so the cipher itself (which is
    not hashable) is created here rather than passed in.
    """
    cipher = None
    if encrypt_at_rest:
        from secure_store import build_cipher

        cipher = build_cipher(
            encrypt_at_rest=True, key=key, key_file=Path(key_file)
        )
    return Database(path, cipher=cipher)


# Markdown metacharacters that can create a link, an image, emphasis, code, a
# table or an autolink anywhere in the string.
_MD_INLINE = "\\`*_[]()!|~<>"
# Characters that only start a *block* construct, so they matter at position 0.
_MD_BLOCK_START = "#>+-=."


def md_safe(text: str) -> str:
    """Make untrusted text inert inside Streamlit's Markdown widgets.

    Streamlit renders Markdown, so ``html.escape`` alone still lets a malicious
    email subject or extracted deadline create an image (a remote fetch when the
    dashboard is opened) or a clickable link. Escaping the Markdown
    metacharacters leaves the text visible as literal characters instead.
    Newlines are collapsed so block-level constructs cannot be formed.
    """
    flat = " ".join(str(text if text is not None else "").split())
    if not flat:
        return ""
    out = []
    for index, char in enumerate(flat):
        if char in _MD_INLINE or (index == 0 and char in _MD_BLOCK_START):
            out.append("\\")
        out.append(char)
    return "".join(out)


def fmt(ts: str) -> str:
    if not ts:
        return "—"
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return ts


# --------------------------------------------------------------------------- #
# Settings-tab helpers
# --------------------------------------------------------------------------- #
# Saved dashboard settings win over the environment defaults; the widgets are
# pre-filled with the effective value so the user always edits what is running.
def _int_setting(saved: dict, key: str, fallback: int) -> int:
    try:
        return int(str(saved.get(key, "")).strip())
    except (TypeError, ValueError):
        return int(fallback)


def _time_setting(saved: dict, key: str, fallback: str) -> time:
    raw = str(saved.get(key, "") or fallback).strip()
    try:
        return time.fromisoformat(raw)
    except ValueError:
        return time.fromisoformat(fallback)


def _bool_setting(saved: dict, key: str, fallback: bool) -> bool:
    raw = saved.get(key)
    if raw is None or str(raw).strip() == "":
        return fallback
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def main() -> None:
    try:
        config = Config.from_env()
    except Exception as exc:
        st.error(f"Configuration error: {exc}")
        st.stop()

    try:
        db = get_db(
            str(config.database_path),
            config.encrypt_at_rest,
            config.encryption_key,
            str(config.encryption_key_file),
        )
    except Exception as exc:  # e.g. a missing/mismatched encryption key
        st.error(f"Could not open the database: {exc}")
        st.stop()

    st.title("📬 Email Reader & Notification Agent")
    st.caption(
        "Read-only Gmail monitoring · deterministic analysis · local-first privacy"
    )

    # ---------------- Sidebar: status + filters ---------------- #
    with st.sidebar:
        st.header("Monitoring status")
        last_sync = db.get_state("last_sync")
        health_raw = db.get_state("health")
        health = {}
        if health_raw:
            try:
                health = json.loads(health_raw)
            except json.JSONDecodeError:
                health = {}
        st.metric("Last successful sync", fmt(last_sync) if last_sync else "never")
        st.caption(f"Source: **{config.use_mock_source and 'mock' or 'gmail'}** · "
                   f"interval: {config.poll_interval_seconds}s")
        if health:
            (st.success if health.get("ok") else st.error)(
                f"Health: {'OK' if health.get('ok') else 'FAILING'} — "
                f"{md_safe(health.get('detail', ''))}"
            )
        last_error = db.get_state("last_error")
        if last_error:
            st.warning(f"Last error: {md_safe(last_error)}")
        sweep = health.get("sweep") if isinstance(health, dict) else None
        if isinstance(sweep, dict):
            st.caption(
                f"Last sweep: {sweep.get('fetched', '?')}/{sweep.get('listed', '?')} "
                f"fetched · {'incremental' if sweep.get('incremental') else 'full'} "
                f"· {'unread only' if sweep.get('unread_only', True) else 'newly received'} "
                f"· limit {sweep.get('limit', config.gmail_backlog_limit)}"
            )
            if sweep.get("truncated"):
                st.warning(
                    "Sweep exceeded the limit "
                    f"({sweep.get('listed')} messages, limit {sweep.get('limit')}). "
                    "Raise GMAIL_BACKLOG_LIMIT (or rerun with `--limit`) to "
                    "sweep the rest."
                )
            if sweep.get("cursor_held"):
                stalled = sweep.get("stalled_sweeps", "?")
                ids = ", ".join(str(i) for i in (sweep.get("failed_ids") or [])[:5])
                st.warning(
                    "Cursor held: "
                    f"{sweep.get('unreachable', 0)} message(s) could not be "
                    "fetched, so the sync cursor has **not** moved past them. "
                    "They are retried on the next poll. This is deliberate — "
                    "advancing would lose that mail forever, because the agent "
                    "is read-only and cannot mark anything unread again."
                    + (f" Ids: `{ids}`." if ids else "")
                    + f" Held for {stalled} consecutive sweep(s); after "
                    f"{MAX_CURSOR_STALL_SWEEPS} the cursor is released so one "
                    "permanently broken message cannot stall new mail."
                )

        st.divider()
        st.subheader("Filters")
        category = st.selectbox(
            "Category",
            ["All", "Urgent", "Important", "Normal", "Promotional", "Potential Spam"],
        )
        priority = st.selectbox("Priority", ["All", "urgent", "important", "normal"])
        search = st.text_input("Search (subject/sender/summary)")

    emails = db.get_emails(
        limit=200,
        category=None if category == "All" else category,
        priority=None if priority == "All" else priority,
        search=search or None,
    )

    tab_emails, tab_actions, tab_notifs, tab_settings = st.tabs(
        ["📥 Emails", "⏰ Deadlines & Actions", "🔔 Notifications", "⚙️ Settings"]
    )

    with tab_emails:
        st.subheader(f"Latest emails ({len(emails)})")
        if not emails:
            st.info("No emails processed yet. Run `python scheduler.py --mock --once`.")
        for rec in emails:
            badge = {"Urgent": "🔴", "Important": "🟠", "Potential Spam": "⛔",
                     "Promotional": "🔵", "Normal": "⚪"}.get(rec.category, "⚪")
            with st.expander(
                f"{badge} [{rec.priority.upper()}] {md_safe(rec.subject) or '(no subject)'} "
                f"— {md_safe(rec.sender_name or rec.sender_email)}"
            ):
                st.markdown(f"**From:** {md_safe(rec.sender)}")
                st.markdown(f"**Received:** {fmt(rec.received_at)}")
                st.markdown(f"**Category:** {md_safe(rec.category)} · "
                            f"**Priority:** {md_safe(rec.priority)}")
                st.markdown("**Summary**")
                st.text(rec.summary or "(none)")
                if rec.phishing_flags:
                    st.error("Security flags: "
                             + ", ".join(md_safe(f) for f in rec.phishing_flags))
                if rec.deadlines:
                    st.warning("Deadlines: "
                               + ", ".join(md_safe(d) for d in rec.deadlines))
                if rec.action_items:
                    st.markdown("**Action items**")
                    for item in rec.action_items:
                        st.text(f"• {item}")
                if rec.body:
                    st.markdown("**Body (stored)**")
                    st.text_area("body", rec.body, height=160,
                                 label_visibility="collapsed")
                else:
                    st.caption(f"Snippet: {md_safe(rec.snippet) or '—'}")

    with tab_actions:
        st.subheader("Urgent deadlines & action items")
        urgent = [e for e in db.get_emails(limit=200) if e.deadlines or e.action_items]
        if not urgent:
            st.info("No deadlines or action items detected.")
        for rec in urgent:
            st.markdown(f"**{md_safe(rec.subject)}** — "
                        f"{md_safe(rec.sender_name or rec.sender)}")
            if rec.deadlines:
                st.markdown("Deadlines: "
                            + ", ".join(f"`{md_safe(d)}`" for d in rec.deadlines))
            for item in rec.action_items:
                st.markdown(f"- {md_safe(item)}")
            st.divider()

    with tab_notifs:
        st.subheader("Notification history")
        notifs = db.get_notifications(limit=200)
        if not notifs:
            st.info("No notifications sent yet.")
        else:
            import pandas as pd

            st.dataframe(
                [
                    {
                        "time": fmt(n["created_at"]),
                        "channel": n["channel"],
                        "priority": n["priority"],
                        "status": n["status"],
                        "title": n["title"],
                    }
                    for n in notifs
                ],
                width="stretch",
            )

    with tab_settings:
        st.subheader("Alert rules, quiet hours & polling")
        st.caption(
            "Saved settings override the environment defaults and are "
            "re-applied at the start of every monitoring cycle, so changes take "
            "effect without a restart. Environment variables still supply the "
            "initial values. Invalid values are ignored with a warning, and "
            "notification channel credentials can only be set in `.env`."
        )
        saved = db.get_all_settings()

        poll = st.number_input(
            "Polling interval (seconds)",
            min_value=15,
            value=_int_setting(saved, "poll_interval_seconds", config.poll_interval_seconds),
            step=15,
        )
        alert = st.selectbox(
            "Alert me for priorities at or above",
            ["important", "urgent"],
            index=0
            if saved.get("alert_min_priority", config.alert_min_priority) == "important"
            else 1,
        )

        st.markdown("**Quiet hours** — non-urgent alerts are batched instead of popped up")
        quiet_col_a, quiet_col_b = st.columns(2)
        with quiet_col_a:
            quiet_start = st.time_input(
                "Quiet from",
                value=_time_setting(saved, "quiet_hours_start", config.quiet_hours_start),
                step=900,
            )
        with quiet_col_b:
            quiet_end = st.time_input(
                "Quiet until",
                value=_time_setting(saved, "quiet_hours_end", config.quiet_hours_end),
                step=900,
            )
        st.caption("Set both to the same time to disable quiet hours.")

        st.markdown("**Digests** — routine mail is summarized in batches")
        enable_digest = st.checkbox(
            "Batch routine mail into a digest",
            value=_bool_setting(saved, "enable_digest", config.enable_digest),
        )
        digest_col_a, digest_col_b = st.columns(2)
        with digest_col_a:
            digest_hour = st.number_input(
                "Digest hour (0-23)",
                min_value=0,
                max_value=23,
                value=_int_setting(saved, "digest_hour", config.digest_hour),
            )
        with digest_col_b:
            digest_max_items = st.number_input(
                "Digest batch size",
                min_value=1,
                value=_int_setting(saved, "digest_max_items", config.digest_max_items),
            )

        max_alerts = st.number_input(
            "Max immediate alerts per cycle (0 = unlimited)",
            min_value=0,
            value=_int_setting(
                saved, "max_alerts_per_cycle", config.max_alerts_per_cycle
            ),
            help=(
                "A burst of mail is alerted most-urgent-first; the overflow is "
                "batched into the digest instead of popping up."
            ),
        )

        if st.button("Save settings"):
            db.set_setting("poll_interval_seconds", str(int(poll)))
            db.set_setting("alert_min_priority", alert)
            db.set_setting("quiet_hours_start", quiet_start.strftime("%H:%M"))
            db.set_setting("quiet_hours_end", quiet_end.strftime("%H:%M"))
            db.set_setting("enable_digest", "true" if enable_digest else "false")
            db.set_setting("digest_hour", str(int(digest_hour)))
            db.set_setting("digest_max_items", str(int(digest_max_items)))
            db.set_setting("max_alerts_per_cycle", str(int(max_alerts)))
            st.success(
                "Saved. The running monitor applies these at the start of its "
                "next cycle."
            )

        st.divider()
        st.caption(
            f"Privacy: email bodies stored = {config.store_email_body} · "
            f"encryption at rest = {db.encryption_enabled} · "
            f"external LLM = {config.external_llm_enabled}"
        )
        if db.encryption_enabled:
            st.success("Email content is encrypted at rest with your local key.")
        else:
            st.info(
                "Email content is stored as plain text in SQLite. Set "
                "ENCRYPT_AT_REST=true to encrypt it (see README §8)."
            )
        if config.external_llm_enabled:
            st.warning("External LLM processing is ENABLED — email content leaves this machine.")
        else:
            st.success("External LLM processing is disabled (recommended).")


if __name__ == "__main__":
    main()
