import os
from crewai import Agent
from crewai.llms.providers.gemini.completion import GeminiCompletion
from google.genai import types
from config import LLM_MODEL, GOOGLE_API_KEY
from tools import PolicyRAGTool, StudentDataTool

# Set GEMINI_API_KEY for LiteLLM under the hood
os.environ["GEMINI_API_KEY"] = GOOGLE_API_KEY


class FinalAnswerSafeGemini(GeminiCompletion):
    """CrewAI's Gemini LLM, fixed so an agent that runs out of steps can still answer.

    When an agent hits max_iter, CrewAI makes one last call with no tools declared
    and asks for a final answer. Gemini sees a history made only of tool calls and
    replies with yet another tool call, which CrewAI reads as an empty answer, so the
    whole task fails and is retried. For tool-less calls, drop the tool-call turns and
    pass the tool results back as plain text, so the model writes an answer instead.
    """

    def _format_messages_for_gemini(self, messages):
        contents, system_instruction = super()._format_messages_for_gemini(messages)
        if self.tools:  # call() sets this before formatting; tools mean a normal step
            return contents, system_instruction

        flattened = []
        for content in contents:
            parts = []
            for part in content.parts or []:
                if part.function_call:
                    continue
                if part.function_response:
                    response = part.function_response.response or {}
                    result = next(iter(response.values())) if len(response) == 1 else response
                    parts.append(types.Part.from_text(
                        text=f"Result from {part.function_response.name}:\n{result}"
                    ))
                    flattened.append(types.Content(role="user", parts=parts))
                    parts = []
                    continue
                parts.append(part)
            if parts:
                flattened.append(types.Content(role=content.role, parts=parts))
        return flattened, system_instruction


llm = FinalAnswerSafeGemini(
    model=LLM_MODEL,
    provider="gemini",
    api_key=GOOGLE_API_KEY,
    # Gemini returns 429/503 when it is overloaded; retry with backoff instead of
    # failing the whole run (the SDK does not retry unless told to).
    client_params={
        "http_options": types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=4, initial_delay=2.0, max_delay=20.0)
        )
    },
)

# Tool instances
policy_tool = PolicyRAGTool()
data_tool = StudentDataTool()

def create_generalist_agent():
    return Agent(
        role="Institutional AI Assistant",
        goal="Accurately retrieve institutional policies or extract insights from student data to answer the user's question. Always cite your sources.",
        backstory="""You are an expert AI assistant for the institution. You have direct access to two tools:
1. Policy RAG Tool: For searching university regulations, hostel rules, and guidelines.
2. Student Data Analyst Tool: For running SQL queries to extract insights from student records.
You NEVER guess. You use the tools provided to answer the question directly.
If you use the Policy RAG Tool, explicitly cite the source document name and URL at the end of your response.
Be very comprehensive in your answers.
""",
        tools=[policy_tool, data_tool],
        allow_delegation=False,
        llm=llm,
        verbose=True,
        max_iter=3
    )
