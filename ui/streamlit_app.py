"""Streamlit chat UI with a live Agent Activity Panel.

Functional and transparent (not styled) per the requirement. Reads the FastAPI SSE
stream and updates two regions incrementally: the answer column and the activity panel.

Run:  uv run streamlit run ui/streamlit_app.py
"""
from __future__ import annotations

import json
import os
import uuid

import httpx
import streamlit as st

API = os.environ.get("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="org-agent", layout="wide")


def _headers() -> dict:
    return {"X-User-Token": st.session_state.get("token", "")}


def login(token: str) -> dict | None:
    try:
        r = httpx.get(f"{API}/login", headers={"X-User-Token": token}, timeout=10)
        if r.status_code == 200:
            return r.json()
    except httpx.HTTPError:
        return None
    return None


def stream_chat(message: str, thread_id: str, answer_box, activity_box, endpoint: str = "/chat", payload_extra: dict | None = None):
    """POST /chat (or /chat/resume) and consume SSE, updating the answer and activity regions live."""
    answer = ""
    events: list[dict] = []
    approval_required = False
    payload = {"thread_id": thread_id, **(payload_extra or {})}
    if endpoint == "/chat":
        payload["message"] = message
    with httpx.stream(
        "POST", f"{API}{endpoint}", json=payload, headers=_headers(), timeout=120
    ) as resp:
        if resp.status_code == 429:
            answer_box.error("Rate limit exceeded. Slow down and retry.")
            return answer, events, False
        if resp.status_code != 200:
            answer_box.error(f"API error {resp.status_code}")
            return answer, events, False
        for line in resp.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
            except json.JSONDecodeError:
                continue
            etype = event.get("type")
            if etype == "token":
                answer += event.get("text", "")
                answer_box.markdown(answer + "▌")
            elif etype == "done":
                answer = event.get("answer", answer) or answer
                answer_box.markdown(answer)
            elif etype == "approval_required":
                approval_required = True
                events.append(event)
                _render_activity(activity_box, events)
            else:
                events.append(event)
                _render_activity(activity_box, events)
    answer_box.markdown(answer)
    return answer, events, approval_required


def _render_activity(box, events: list[dict]):
    lines = ["### Agent Activity"]
    for e in events:
        t = e.get("type")
        node = e.get("node", "")
        status = e.get("status", "")
        if t == "activity" and node == "tool":
            tool_name = e.get("tool", "")
            if status == "calling":
                via = " *(direct)*" if e.get("via") == "direct" else ""
                lines.append(f"- 🔧 **{tool_name}**{via} · calling…")
            elif status == "done":
                extra = {k: v for k, v in e.items() if k not in ("type", "node", "status", "tool")}
                lines.append(f"- ✅ **{tool_name}** · done {extra or ''}")
            elif status == "failed":
                lines.append(f"- ❌ **{tool_name}** · failed")
        elif t == "activity" and node == "memory":
            if status == "loaded":
                topics = e.get("recent_topics", [])
                lines.append(f"- 🧠 **memory** · loaded: {', '.join(str(tp) for tp in topics) or 'none'}")
            elif status == "saved":
                lines.append(f"- 💾 **memory** · saved: *{e.get('topic', '')[:50]}*")
        elif t == "activity":
            extra = {k: v for k, v in e.items() if k not in ("type", "node", "status")}
            lines.append(f"- **{node}** · `{status}` {extra or ''}")
        elif t == "guardrail":
            lines.append(f"- 🛡️ **guardrail** blocked: `{e.get('category')}`")
        elif t == "approval_required":
            lines.append("- ⏸️ **approval required** (admin action)")
    box.markdown("\n".join(lines))


# ----------------------------- UI -----------------------------
st.title("org-agent — Enterprise AI Assistant")

if "token" not in st.session_state:
    st.session_state.token = ""
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())
if "history" not in st.session_state:
    st.session_state.history = []
if "pending_approval" not in st.session_state:
    st.session_state.pending_approval = False
if "memory_topics" not in st.session_state:
    st.session_state.memory_topics = []


def _fetch_memory(token: str) -> list[str]:
    try:
        r = httpx.get(f"{API}/memory", headers={"X-User-Token": token}, timeout=10)
        if r.status_code == 200:
            return r.json().get("recent_topics", [])
    except httpx.HTTPError:
        pass
    return []


with st.sidebar:
    st.header("Login")
    token = st.text_input("User token", value=st.session_state.token, placeholder="viewer / analyst / admin")
    if st.button("Sign in"):
        info = login(token)
        if info:
            # Clear previous user's state when switching users
            if token != st.session_state.token:
                st.session_state.thread_id = str(uuid.uuid4())
                st.session_state.history = []
                st.session_state.pending_approval = False
            st.session_state.token = token
            st.session_state.user = info
            # Load this user's long-term memory topics at login
            st.session_state.memory_topics = _fetch_memory(token)
            st.success(f"{info['identity']} ({info['role']})")
            st.rerun()
        else:
            st.error("Invalid token. Try viewer / analyst / admin.")
    if st.session_state.get("user"):
        u = st.session_state["user"]
        st.caption(f"Role: {u['role']}")
        st.caption(f"Permissions: {', '.join(u['permissions'])}")
        st.caption(f"Departments: {', '.join(u['departments'])}")
        st.caption(f"Thread: `{st.session_state.thread_id[:8]}…`")
        if st.session_state.memory_topics:
            st.caption("🧠 Recent topics: " + " · ".join(st.session_state.memory_topics[:3]))
        if st.button("New conversation"):
            st.session_state.thread_id = str(uuid.uuid4())
            st.session_state.history = []
            st.session_state.pending_approval = False

        st.divider()
        st.subheader("Thread History")
        try:
            _tr = httpx.get(f"{API}/threads", headers=_headers(), timeout=5)
            if _tr.status_code == 200:
                _threads = _tr.json()
                if not _threads:
                    st.caption("No previous threads.")
                for _t in _threads[:10]:
                    _label = (_t.get("title") or _t["thread_id"])[:40]
                    _summary = (_t.get("summary") or "")[:80]
                    _tid = _t["thread_id"]
                    _active = "▶ " if _tid == st.session_state.thread_id else ""
                    if st.button(f"{_active}{_label}", key=f"th_{_tid}", use_container_width=True):
                        st.session_state.thread_id = _tid
                        st.session_state.history = []
                        st.session_state.pending_approval = False
                        st.rerun()
                    if _summary:
                        st.caption(_summary)
            else:
                st.caption("History unavailable.")
        except Exception:
            st.caption("History unavailable.")

if not st.session_state.get("user"):
    st.info("Sign in from the sidebar to start. Demo tokens: viewer, analyst, admin.")
    st.stop()

chat_col, activity_col = st.columns([2, 1])

with chat_col:
    for turn in st.session_state.history:
        with st.chat_message(turn["role"]):
            st.markdown(turn["content"])

with activity_col:
    activity_box = st.empty()
    # Show memory topics in activity panel at login (before any message is sent)
    if st.session_state.memory_topics and not st.session_state.history:
        _render_activity(activity_box, [{
            "type": "activity", "node": "memory", "status": "loaded",
            "user": st.session_state.get("user", {}).get("identity", ""),
            "recent_topics": st.session_state.memory_topics,
        }])

if st.session_state.pending_approval:
    with chat_col:
        st.info("⏸️ An admin action requires your approval before proceeding.")
        col_approve, col_reject, _ = st.columns([1, 1, 6])
        if col_approve.button("✅ Approve", type="primary"):
            st.session_state.pending_approval = False
            with st.chat_message("assistant"):
                answer_box = st.empty()
                answer, events, _ = stream_chat(
                    "", st.session_state.thread_id, answer_box, activity_box,
                    endpoint="/chat/resume", payload_extra={"decision": "approve"}
                )
            st.session_state.history.append({"role": "assistant", "content": answer})
            st.rerun()
        if col_reject.button("❌ Reject"):
            st.session_state.pending_approval = False
            with st.chat_message("assistant"):
                answer_box = st.empty()
                answer, events, _ = stream_chat(
                    "", st.session_state.thread_id, answer_box, activity_box,
                    endpoint="/chat/resume", payload_extra={"decision": "reject"}
                )
            st.session_state.history.append({"role": "assistant", "content": answer})
            st.rerun()

prompt = st.chat_input("Ask about incidents, runbooks, services…", disabled=st.session_state.pending_approval)
if prompt:
    with chat_col:
        with st.chat_message("user"):
            st.markdown(prompt)
        st.session_state.history.append({"role": "user", "content": prompt})
        with st.chat_message("assistant"):
            answer_box = st.empty()
            answer, events, approval_required = stream_chat(
                prompt, st.session_state.thread_id, answer_box, activity_box
            )
        if approval_required:
            st.session_state.pending_approval = True
            st.rerun()
        st.session_state.history.append({"role": "assistant", "content": answer})

    col_up, col_down, _ = st.columns([1, 1, 6])
    if col_up.button("👍", key=f"up_{len(st.session_state.history)}"):
        httpx.post(
            f"{API}/feedback",
            json={"thread_id": st.session_state.thread_id, "rating": 1},
            headers=_headers(),
            timeout=10,
        )
    if col_down.button("👎", key=f"down_{len(st.session_state.history)}"):
        httpx.post(
            f"{API}/feedback",
            json={"thread_id": st.session_state.thread_id, "rating": -1},
            headers=_headers(),
            timeout=10,
        )
