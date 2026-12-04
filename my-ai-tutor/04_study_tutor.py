"""
LESSON 4: CAPSTONE - YOUR AI STUDY TUTOR  (tools + RAG + memory)

What it does:  A chat tutor that:
               - searches YOUR notes when you ask about your lessons   (lesson 2)
               - uses a calculator, Wikipedia and the date as tools   (lesson 1)
               - remembers the conversation and facts about you
                 across runs                                          (lesson 3)

    START -> agent --(tool calls?)--> tools --.
               ^                              |
               `------------------------------'
             agent --(final answer)--> END

    Tools: search_notes, save_memory, calculator, wikipedia_summary, today

New ideas (everything else you have already seen):
  1. RAG as a tool - instead of ALWAYS retrieving, Claude decides when to search
                     your notes. This is sometimes called "agentic RAG".
  2. Memory as a tool - Claude calls save_memory("prefers Java examples") when
                     it learns something worth keeping.
  3. Injected arguments - InjectedStore and RunnableConfig parameters are filled
                     in by LangGraph, so Claude never sees or chooses them.
  4. Memory in the prompt - the agent node loads saved memories into the system
                     message on every turn.

Run:  python 04_study_tutor.py
      Commands:  /memories  (show what it knows)   /forget  (clear them)   quit
"""
import sqlite3
from typing import Annotated
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import InjectedStore, ToolNode, tools_condition
from langgraph.store.base import BaseStore
from langgraph.store.sqlite import SqliteStore

from common import HERE, build_notes_index, get_llm
from tools import calculator, today, wikipedia_summary

# Git-ignored files. Delete them to wipe the tutor's memory.
CHECKPOINTS_DB = HERE / "tutor_checkpoints.sqlite"   # the chat history, per user
MEMORY_DB = HERE / "tutor_memory.sqlite"             # saved facts about you

vector_store = build_notes_index()


def memory_namespace(config: RunnableConfig) -> tuple:
    return ("memories", config["configurable"]["user_id"])


# --- Tool 1: RAG over your notes, now as a tool Claude can choose to use.
@tool
def search_notes(query: str) -> str:
    """Search the student's own lesson notes (Python basics, Java design patterns,
    LangChain/LangGraph and AI tutor lessons). Use this for any question about
    their lessons or code. Returns excerpts with their file names."""
    docs = vector_store.similarity_search(query, k=4)
    return "\n\n".join(f"(from {doc.metadata['source']})\n{doc.page_content}" for doc in docs)


# --- Tool 2: long-term memory. Claude only fills in `fact`; LangGraph injects
#     `config` (to know the user) and `store` (where memories are saved).
@tool
def save_memory(fact: str, config: RunnableConfig,
                store: Annotated[BaseStore, InjectedStore()]) -> str:
    """Save a short fact about the student to remember in future sessions,
    e.g. their goals, what they find hard, or how they like explanations."""
    store.put(memory_namespace(config), str(uuid4()), {"fact": fact})
    return f"Saved: {fact}"


TOOLS = [search_notes, save_memory, calculator, wikipedia_summary, today]
llm_with_tools = get_llm(temperature=0.3).bind_tools(TOOLS)


def agent(state: MessagesState, config: RunnableConfig, *, store: BaseStore) -> dict:
    facts = [item.value["fact"] for item in store.search(memory_namespace(config), limit=20)]
    system = SystemMessage(
        "You are a friendly programming tutor for a beginner. Explain simply with "
        "small examples. Use search_notes for questions about the student's lessons "
        "and cite the file names. Use tools for maths and facts. When you learn "
        "something lasting about the student, call save_memory.\n"
        f"What you remember about this student: {facts or 'nothing yet'}"
    )
    return {"messages": [llm_with_tools.invoke([system] + state["messages"])]}


builder = StateGraph(MessagesState)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(TOOLS))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

checkpointer = SqliteSaver(sqlite3.connect(CHECKPOINTS_DB, check_same_thread=False))
store = SqliteStore(sqlite3.connect(MEMORY_DB, check_same_thread=False,
                                    isolation_level=None))  # the store manages its own transactions
store.setup()
graph = builder.compile(checkpointer=checkpointer, store=store)


def chat(inputs, config) -> None:
    """Run one turn and print tool calls and the tutor's reply as they happen."""
    for step in graph.stream(inputs, config):
        for message in step.get("agent", step.get("tools", {})).get("messages", []):
            if message.type == "ai" and message.tool_calls:
                for call in message.tool_calls:
                    print(f"  [{call['name']}] {call['args']}")
            elif message.type == "ai":
                print(f"\nTutor: {message.content}")


def main():
    # Store namespaces can't contain periods, so "A. Patel" becomes "a patel".
    user = input("Your name: ").strip().lower().replace(".", "") or "me"
    config = {"configurable": {"thread_id": user, "user_id": user}, "recursion_limit": 15}
    snapshot = graph.get_state(config)
    past = snapshot.values.get("messages", [])
    print(f"\nHi {user}! " + (f"(continuing our chat: {len(past)} earlier messages)"
                             if past else "Ask me about your lessons."))
    if snapshot.next:   # last run stopped mid-turn (e.g. Ctrl+C during a tool call)
        try:
            chat(None, config)   # None = finish that turn from the checkpoint
        except Exception as error:   # don't let one bad turn lock you out of the tutor
            print(f"  (couldn't finish the last turn: {error})")
            last = graph.get_state(config).values["messages"][-1]
            if last.type == "ai" and last.tool_calls:   # Claude needs a result for every call
                cancelled = [ToolMessage("cancelled", tool_call_id=call["id"])
                             for call in last.tool_calls]
                graph.update_state(config, {"messages": cancelled}, as_node="tools")
    while True:
        text = input("\nYou: ").strip()
        if text.lower() in {"quit", "exit", "q"}:
            break
        if text == "/memories":
            for item in store.search(memory_namespace(config), limit=20):
                print(f"  - {item.value['fact']}")
            continue
        if text == "/forget":
            while items := store.search(memory_namespace(config), limit=100):
                for item in items:
                    store.delete(item.namespace, item.key)
            print("  Memories cleared.")
            continue
        if not text:
            continue
        chat({"messages": [HumanMessage(text)]}, config)


if __name__ == "__main__":
    main()

# Try it:
#  1. Say "I'm learning Java and I find generics confusing", quit, run again and
#     type /memories. Then ask "what should I study next?"
#  2. Ask "explain the Observer pattern from my notes" and watch search_notes run.
#  3. Long chats send every old message to Claude each turn. Keep only the last
#     20 messages in agent() with langchain_core.messages.trim_messages.
#  4. Add a quiz_me(topic) tool that reuses the idea from lesson 3.
