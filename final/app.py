"""IP Threat Triage Agent - MCP client.

Starts the ``threat_server.py`` MCP server over STDIO, loads its tools into a
LangGraph ReAct agent backed by Google Gemini, and gives the agent the
``ip-triage`` skill as its operating procedure.

Usage:
    python app.py                       # interactive chat
    python app.py --query "Triage 8.8.8.8"  # single question, then exit
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.prebuilt import create_react_agent
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE_DIR = Path(__file__).resolve().parent
SERVER_SCRIPT = BASE_DIR / "threat_server.py"
SKILL_FILE = BASE_DIR / "skills" / "ip-triage" / "SKILL.md"
DEFAULT_MODEL = "gemini-3.5-flash"
EXIT_COMMANDS = {"exit", "quit", "q"}

BASE_PROMPT = (
    "You are a defensive security analyst assistant. You help the user decide whether "
    "IP addresses seen in their logs or alerts are malicious, using only the tools provided. "
    "Follow the skill below whenever the request involves IPs or log files."
)


def load_skill(path: Path) -> str:
    """Return the body of a SKILL.md file without its YAML frontmatter.

    Args:
        path: Path to the SKILL.md file.

    Returns:
        The Markdown instructions that follow the frontmatter block.
    """
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        # The frontmatter is delimited by the first two "---" lines.
        text = text.split("---", 2)[2]
    return text.strip()


def build_system_prompt() -> str:
    """Combine the base role prompt with the ip-triage skill instructions."""
    return f"{BASE_PROMPT}\n\n{load_skill(SKILL_FILE)}"


def print_new_messages(messages: list) -> None:
    """Print the tool calls the agent made and its final answer.

    Args:
        messages: Messages produced during the latest agent turn.
    """
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        for call in message.tool_calls:
            print(f"  [tool] {call['name']}({call['args']})")
        if message.text:
            print(f"\nAgent:\n{message.text}\n")


async def run_agent(single_query: str | None) -> None:
    """Connect to the MCP server, build the agent and answer user questions.

    Args:
        single_query: If given, answer only this question and return;
            otherwise run an interactive loop until the user types "exit".
    """
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
        env=dict(os.environ),  # forwards the API keys loaded from .env to the server
    )
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await load_mcp_tools(session)
            print(f"Connected to MCP server with tools: {', '.join(tool.name for tool in tools)}")

            # max_retries rides out short Gemini overloads (HTTP 503 "high demand").
            model = ChatGoogleGenerativeAI(
                model=os.getenv("GEMINI_MODEL") or DEFAULT_MODEL, max_retries=6
            )
            agent = create_react_agent(model=model, tools=tools, prompt=build_system_prompt())

            failed = False  # set when a single-question run could not get an answer
            history: list = []  # conversation memory across turns
            while True:
                query = single_query or input("You: ").strip()
                if query.lower() in EXIT_COMMANDS:
                    break
                if not query:
                    continue
                try:
                    result = await agent.ainvoke({"messages": history + [("user", query)]})
                except Exception as exc:  # model overload, network error, bad key, ...
                    # Keep the session alive: one failed call must not lose the history.
                    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
                        exc = exc.exceptions[0]  # unwrap the task-group wrapper
                    reason = (str(exc).strip() or type(exc).__name__)[:200].replace("\n", " ")
                    print(f"\nGemini call failed ({reason}). Please try again.\n")
                    if single_query:
                        failed = True
                        break
                    continue
                print_new_messages(result["messages"][len(history):])
                history = result["messages"]
                if single_query:
                    break
    if failed:
        sys.exit(1)  # single-question mode: tell the shell the question was not answered


def main() -> None:
    """Parse command-line arguments, check configuration and start the agent."""
    load_dotenv(BASE_DIR / ".env")
    parser = argparse.ArgumentParser(description="IP Threat Triage Agent (MCP client)")
    parser.add_argument("--query", help="answer a single question and exit")
    args = parser.parse_args()

    if not os.getenv("GOOGLE_API_KEY"):
        sys.exit("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your keys.")
    try:
        asyncio.run(run_agent(args.query))
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")


if __name__ == "__main__":
    main()
