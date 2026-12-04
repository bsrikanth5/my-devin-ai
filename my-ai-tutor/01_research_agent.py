"""
LESSON 1: RESEARCH AGENT  (tool calling + the agent loop)

What it does:  Ask a question. Claude decides by itself whether it needs a
               tool (calculator, Wikipedia, today's date), asks us to run it,
               reads the result, and repeats until it can answer.

    START -> agent --(Claude asked for tools?)--> tools --.
               ^                                          |
               `------------------------------------------'
             agent --(no tool calls: final answer)--> END

New ideas:
  1. Tools        - Python functions Claude may ask us to call (see tools.py).
  2. bind_tools() - tells Claude which tools exist and what arguments they take.
  3. Tool calls   - Claude's reply contains `tool_calls` instead of (or as well
                    as) text. Claude never runs code; WE run the tool.
  4. ToolNode     - a ready-made node that runs every requested tool and adds
                    the results to the conversation as ToolMessages.
  5. MessagesState + add_messages - a state whose `messages` list is APPENDED
                    to (not replaced) when a node returns new messages.
  6. The agent loop - this graph IS what people mean by "an agent".

Run:  python 01_research_agent.py      (type 'quit' to exit)
"""
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from common import get_llm
from tools import calculator, today, wikipedia_summary

TOOLS = [calculator, wikipedia_summary, today]

# --- 1. Give Claude the tool "menu". It now knows each tool's name,
#        description (the docstring) and arguments (the type hints).
llm_with_tools = get_llm(temperature=0).bind_tools(TOOLS)

SYSTEM = SystemMessage(
    "You are a careful research assistant for a beginner. Use tools for maths, "
    "facts and dates instead of guessing. Keep answers short and say which "
    "tools you used."
)


# --- 2. The agent node: send the whole conversation to Claude.
#        MessagesState already has a `messages` key with an "append" reducer,
#        so returning {"messages": [reply]} ADDS the reply to the list.
def agent(state: MessagesState) -> dict:
    reply = llm_with_tools.invoke([SYSTEM] + state["messages"])
    return {"messages": [reply]}


# --- 3. Wire up the loop.
builder = StateGraph(MessagesState)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(TOOLS))  # runs the tools Claude asked for

builder.add_edge(START, "agent")
# tools_condition: "tools" if the last message has tool_calls, otherwise END.
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")  # <- send the tool results back to Claude

graph = builder.compile()


def show(node_name: str, update: dict) -> None:
    """Print what each node added, so you can watch the agent think."""
    for message in update["messages"]:
        if message.type == "ai" and message.tool_calls:
            for call in message.tool_calls:
                print(f"  [agent] wants {call['name']}({call['args']})")
        elif message.type == "tool":
            print(f"  [tools] {message.name} -> {message.content[:150]}")
        elif message.type == "ai":
            print(f"\nAgent: {message.content}\n")


def main():
    print("Research agent - try: 'What is 17% of 2350?' or 'Who created Python, "
          "and how many years ago was it released?'  Type 'quit' to exit.\n")
    while True:
        question = input("You: ").strip()
        if question.lower() in {"quit", "exit", "q"}:
            break
        if not question:
            continue
        # recursion_limit caps the number of steps, in case the agent loops forever.
        for step in graph.stream({"messages": [HumanMessage(question)]},
                                 {"recursion_limit": 12}):
            for node_name, update in step.items():
                show(node_name, update)


if __name__ == "__main__":
    main()

# Try it:
#  1. Ask "what is 2 + 2?" and then "what is 1234 * 5678?". Does Claude use the
#     calculator for both? Change the SYSTEM text and see if behaviour changes.
#  2. Write a new tool in tools.py, e.g. word_count(text: str) -> str, add it to
#     TOOLS and ask a question that needs it. The docstring is what makes Claude
#     pick it, so try a vague docstring and then a clear one.
#  3. Ask something that needs two tools at once. Claude can request several
#     tool calls in one reply; ToolNode runs them all.
#  4. The shortcut: `from langgraph.prebuilt import create_react_agent` and
#     `graph = create_react_agent(get_llm(), TOOLS)` builds this same graph in
#     one line. Now you know what's inside it.
