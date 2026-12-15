"""Chat UI for BITSense. Sends each question to the FastAPI backend (main.py) and shows
its progress from the streamed agent logs while the answer is being written."""
import json
import os
import re
import time

import requests
import streamlit as st

API_STREAM_URL = "http://127.0.0.1:8000/chat_stream"

USER_AVATAR = ":material/person:"
BOT_AVATAR = ":material/school:"

SUGGESTIONS = [
    (":material/restaurant:", "When is the night canteen open?"),
    (":material/history_edu:", "Give me past papers for Operating Systems"),
    (":material/grading:", "How is Data Structures & Algorithms graded?"),
    (":material/door_front:", "What happens if I come back to the hostel late?"),
]

# CrewAI prints a box with "Tool: <name>" when a tool starts and again when it finishes.
TOOL_LABELS = {
    "policy_rag_tool": "Searching the hostel manual and policy documents…",
    "course_links_tool": "Looking up past papers and handouts…",
    "student_data_analyst_tool": "Querying student records…",
}
TOOL_NAMES = {
    "policy_rag_tool": "policy search",
    "course_links_tool": "course links",
    "student_data_analyst_tool": "student records",
}
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

st.set_page_config(page_title="BITSense", page_icon="🎓")
st.markdown(
    """
    <style>
    [data-testid="stMainBlockContainer"] { padding-top: 2.5rem; }
    .st-key-suggestions button { justify-content: flex-start; min-height: 3.25rem; }
    .st-key-suggestions button > div { justify-content: flex-start; }
    .st-key-suggestions button * { white-space: normal; text-align: left; }
    .st-key-welcome h1 { padding-bottom: 0.25rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


class Progress:
    """Turns the backend's live log stream into a short status line."""

    def __init__(self):
        self.partial = ""
        self.phase = None
        self.label = "Thinking…"
        self.tools = []

    def feed(self, chunk):
        lines = (self.partial + ANSI_RE.sub("", chunk)).split("\n")
        self.partial = lines.pop()
        changed = False
        for line in lines:
            phase = re.search(r"Tool Execution (Started|Completed)", line)
            if phase:
                self.phase = phase.group(1)
                continue
            tool = re.search(r"Tool:\s*([a-z_]+)", line)
            if tool and self.phase:
                name = tool.group(1)
                if self.phase == "Started":
                    self.label = TOOL_LABELS.get(name, "Using a tool…")
                    if name not in self.tools:
                        self.tools.append(name)
                else:
                    self.label = "Writing the answer…"
                self.phase = None
                changed = True
        return changed


def conversation_so_far(messages):
    """Earlier messages for the backend, so it can follow up on them. Failed replies are left out."""
    return [{"role": m["role"], "content": m["content"]} for m in messages
            if m["role"] == "user" or m.get("kind", "answer") == "answer"]


def ask(question, status, history):
    """Send one question and return the assistant message to store in the chat."""
    progress = Progress()
    logs, result = "", None
    started = time.time()
    try:
        with requests.post(API_STREAM_URL, json={"query": question, "history": history}, stream=True, timeout=(5, 600)) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event["type"] == "log":
                    logs += event["content"]
                    if progress.feed(event["content"]):
                        status.update(label=progress.label)
                elif event["type"] in ("result", "error"):
                    result = event
    except requests.ConnectionError:
        return {"role": "assistant", "kind": "error",
                "content": "I can't reach the BITSense backend at 127.0.0.1:8000. Start it with "
                           "`uvicorn main:app` and ask again."}
    except Exception as e:
        return {"role": "assistant", "kind": "error", "content": f"Something went wrong talking to the backend: {e}"}

    message = {"role": "assistant", "kind": "answer", "logs": logs, "tools": progress.tools,
               "seconds": time.time() - started}
    if result is None:
        message.update(kind="error", content="The backend closed the connection without an answer.")
        return message

    text = result.get("response", "")
    if result["type"] == "error" or text.startswith("CRITICAL CRASH"):
        message.update(kind="error", logs=logs + "\n" + text,
                       content="Something went wrong while answering. Turn on **Developer details** "
                               "in the sidebar to see the error.")
    elif text.startswith("Gemini is overloaded"):
        message.update(kind="warning", content=text)
    else:
        message.update(content=text, sources=result.get("sources", []),
                       screenshots=result.get("screenshots", []), breakdown=result.get("breakdown", []))
    return message


def document_name(filename):
    """'19.08-BITS_Goa_Hostel_Manual-August-18-2026.pdf' -> 'BITS Goa Hostel Manual August 18 2026'"""
    name = re.sub(r"\.pdf$", "", os.path.basename(filename), flags=re.IGNORECASE)
    name = re.sub(r"^\d+\.\d+-", "", name)
    return re.sub(r"[_-]+", " ", name).strip()


def passage_text(content):
    """Drop the '[Document: ..., Last Modified: ...]' header ingestion adds to every page."""
    return re.sub(r"^\[Document:[^\]]*\]\s*", "", content.strip())


def render_sources(message):
    sources = message.get("sources") or []
    shots = [s for s in message.get("screenshots") or [] if os.path.exists(s)]
    if not sources and not shots:
        return
    docs = list(dict.fromkeys(s["source"] for s in sources))
    names = [document_name(d) for d in docs]
    label = "Sources: " + ", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else "") if names else "Sources"
    with st.expander(label, icon=":material/menu_book:"):
        for doc, name in zip(docs, names):
            st.markdown(f"**{name}**")
            for source in sources:
                if source["source"] == doc:
                    st.caption(passage_text(source["content"]))
        if shots:
            st.caption("Where to find this on the SWD portal")
            for shot in shots:
                st.image(shot)


def render_developer_details(message):
    details = []
    if message.get("seconds"):
        details.append(f"{message['seconds']:.1f} s")
    if message.get("tools"):
        details.append("used " + ", ".join(TOOL_NAMES.get(t, t) for t in message["tools"]))
    if details:
        st.caption(" · ".join(details))
    if message.get("logs"):
        with st.expander("Agent logs", icon=":material/terminal:"):
            for step in message.get("breakdown") or []:
                st.markdown(f"- {step['step']}: {step['time']:.2f} s")
            st.code(ANSI_RE.sub("", message["logs"]), language="text")


def render_message(message, developer):
    if message["role"] == "user":
        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(message["content"])
        return
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        kind = message.get("kind", "answer")
        if kind == "error":
            st.error(message["content"], icon=":material/error:")
        elif kind == "warning":
            st.warning(message["content"], icon=":material/hourglass_top:")
        else:
            st.markdown(message["content"])
            render_sources(message)
        if developer:
            render_developer_details(message)


def queue_question(question):
    st.session_state.queued = question


def render_welcome():
    with st.container(key="welcome"):
        st.title("Hi, I'm BITSense", anchor=False)
        st.markdown("Ask me about life at BITS Goa: hostel rules, academic policies, past papers, "
                    "course handouts and how a course is graded.")
        st.caption("Try one of these")
        with st.container(key="suggestions"):
            columns = st.columns(2)
            for i, (icon, question) in enumerate(SUGGESTIONS):
                columns[i % 2].button(question, icon=icon, width="stretch",
                                      on_click=queue_question, args=(question,))


def render_sidebar(messages):
    with st.sidebar:
        st.markdown("### :material/school: BITSense")
        st.caption("Campus assistant for BITS Pilani, K K Birla Goa Campus")
        if st.button("New chat", icon=":material/add_comment:", width="stretch", disabled=not messages):
            messages.clear()
            st.rerun()
        st.markdown("**What I can help with**")
        st.markdown(
            "- :material/home: Hostel rules and campus life\n"
            "- :material/gavel: Academic policies\n"
            "- :material/history_edu: Past papers and course handouts\n"
            "- :material/grading: How a course is graded\n"
            "- :material/query_stats: Figures from student records"
        )
        st.caption("Course links open with your BITS Goa Google account. Answers come from official "
                   "documents, so check the source before relying on one.")
        st.caption(":material/dark_mode: Light or dark mode: open the **⋮** menu at the top right.")
        st.divider()
        return st.toggle("Developer details", help="Show agent logs, tools used and timings under each answer.")


messages = st.session_state.setdefault("messages", [])
developer = render_sidebar(messages)
typed = st.chat_input("Ask about hostel rules, policies, past papers or grading…")
question = typed or st.session_state.pop("queued", None)

if not messages and not question:
    render_welcome()
for message in messages:
    render_message(message, developer)

if question:
    history = conversation_so_far(messages)
    messages.append({"role": "user", "content": question})
    render_message(messages[-1], developer)
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        status = st.status("Thinking…")
        reply = ask(question, status, history)
    messages.append(reply)
    st.rerun()
