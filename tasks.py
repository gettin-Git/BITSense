from crewai import Task

# How much of the conversation goes along with a new message: enough to make sense of a
# follow-up like "what about DSA?" without making every prompt long.
MAX_HISTORY_MESSAGES = 6
MAX_MESSAGE_CHARS = 1500

STEPS = [
    "Analyze the query to determine if it requires policy information, student data analysis, course links (past papers, handouts, grading), or a mix.",
    "Use the appropriate tool(s) to retrieve the necessary information.",
    "Synthesize your findings into a clear, comprehensive, and accurate final answer.",
]
FOLLOW_UP_STEP = (
    "If the new message refers back to the conversation (for example \"what about DSA?\" or "
    "\"and on weekends?\"), first work out the complete question it asks, and use that complete "
    "question when you call tools. Answer only the new message."
)


def format_history(history):
    """The last few messages as 'User: ...' / 'Assistant: ...' lines, oldest first."""
    lines = []
    for turn in (history or [])[-MAX_HISTORY_MESSAGES:]:
        text = " ".join(str(turn.get("content", "")).split())
        if not text:
            continue
        if len(text) > MAX_MESSAGE_CHARS:
            text = text[:MAX_MESSAGE_CHARS] + " …"
        role = "User" if turn.get("role") == "user" else "Assistant"
        lines.append(f"{role}: {text}")
    return "\n".join(lines)


def describe_query(query, history=None):
    conversation = format_history(history)
    steps = ([FOLLOW_UP_STEP] if conversation else []) + STEPS
    numbered = "\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1))
    if conversation:
        head = (f"This message is part of a conversation. Earlier messages, oldest first:\n{conversation}\n\n"
                f"Address the user's new message comprehensively:\n\"{query}\"")
    else:
        head = f"Address the following user query comprehensively:\n\"{query}\""
    return f"{head}\n\nInstructions:\n{numbered}\n"


def create_user_task(query: str, agent, history=None):
    return Task(
        agent=agent,
        description=describe_query(query, history),
        expected_output="A comprehensive final answer that directly addresses the user's query, incorporating relevant policy details, accurate data statistics, and course links where relevant."
    )
