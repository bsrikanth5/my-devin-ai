# Primer: tools, RAG and memory

In `my-langgraph` you learned that a **graph** is boxes (nodes) that share a notebook (state), joined by arrows (edges) that can branch, loop and pause. This project adds the three things that turn a chatbot into a useful assistant.

| Problem with a plain chatbot | Fix | Lesson |
| --- | --- | --- |
| It can't *do* anything, it only writes text | **Tools** | 1 |
| It doesn't know *your* documents | **RAG** | 2 |
| It forgets everything when the program stops | **Persistent memory** | 3 |

Lesson 4 combines all three.

## 1. Tools and agents

A **tool** is a normal Python function that you offer to Claude:

```python
@tool
def calculator(expression: str) -> str:
    """Evaluate an arithmetic expression such as '(17 * 23) / 4'."""
```

`@tool` turns the name, the docstring and the type hints into a description that Claude can read. `llm.bind_tools([calculator])` attaches that "menu" to every request.

**Claude never runs your code.** It replies with a *tool call*, a request like "please run `calculator` with `expression='17*23'`". Your program runs the function and sends the result back as a `ToolMessage`. Then Claude continues.

```
You: What is 17 * 23?
Claude: tool_call calculator(expression="17*23")     <- AIMessage with tool_calls
You (the program): "391"                              <- ToolMessage
Claude: 17 * 23 is 391.                               <- AIMessage, no tool_calls: done
```

An **agent** is simply that loop drawn as a graph:

```
START -> agent --(tool calls?)--> tools -> back to agent
               `--(no tool calls)--> END
```

- `ToolNode` is a ready-made node that runs whatever tools Claude asked for.
- `tools_condition` is a ready-made router: go to `tools` if there are tool calls, otherwise `END`.
- `MessagesState` is a ready-made state with one key, `messages`. Returning new messages **adds** them to the list instead of replacing it.

Because Claude decides which tool to use, **the docstring is the most important part of a tool.** Vague docstrings lead to wrong tool choices.

## 2. RAG (retrieval-augmented generation)

Claude knows a lot, but not the contents of your files. You could paste every file into the prompt, but that's slow, costly and soon too big. RAG sends **only the relevant pieces**.

**Indexing**, once:

1. **Load** files into `Document`s (text plus metadata such as the file name).
2. **Split** them into chunks of about 800 characters that overlap a little, so a sentence isn't lost at a boundary.
3. **Embed** each chunk: an embedding model turns text into a list of numbers (a *vector*). Texts with similar *meaning* get similar vectors, even with different words: "loop over a list" lands near "iterate through an array".
4. **Store** the vectors in a **vector store**.

**Asking**, every question:

1. Embed the question.
2. **Retrieve** the chunks with the most similar vectors (*similarity search*, which gives a score from 0 to 1).
3. **Generate**: send Claude the question plus those chunks, and tell it to answer only from them and cite them.

```
question -> embed -> find the 4 closest chunks -> Claude(question + chunks) -> answer [1][2]
```

Anthropic doesn't offer an embedding model, so this project uses a small free one that runs on your computer (`fastembed` with `BAAI/bge-small-en-v1.5`). No second API key is needed. The vector store is `InMemoryVectorStore`, rebuilt at start-up; real projects use a database such as Chroma or pgvector so they don't re-embed every time.

**Why cite sources?** Models can confidently make things up ("hallucinate"). Citations let you check the answer against the original file.

## 3. Memory that survives restarts

LangGraph has two kinds of memory:

| | Short-term: **checkpointer** | Long-term: **store** |
| --- | --- | --- |
| Holds | the full state of one conversation | facts you choose to save |
| Organised by | `thread_id` (one per conversation) | namespace + key, like `("weak_spots", "asha")` / `"Q1?"` |
| Shared across conversations? | no | yes |
| In these lessons | `SqliteSaver` | `SqliteStore` |
| Example | "your quiz is paused at question 2" | "you got the `append` question wrong last week" |

`my-langgraph` used `InMemorySaver`, which disappears when the program ends. `SqliteSaver` writes the same checkpoints to a file, so you can quit, come back tomorrow, and `graph.get_state(config)` shows exactly where you were.

A node gets the store by declaring a `store` parameter. LangGraph fills it in because the graph was compiled with `store=...`:

```python
def grade(state: State, *, store: BaseStore) -> dict:
    store.put(("weak_spots", state["user"]), state["question"], {"your_answer": ...})
```

## 4. Putting it together (the capstone)

In lesson 4, retrieval and memory become **tools**, so Claude decides when to use them:

- `search_notes(query)`: RAG on demand ("agentic RAG") instead of on every message.
- `save_memory(fact)`: Claude saves things like "finds Java generics hard".
- Each turn, the agent node loads saved memories into the system message, so Claude "remembers" you.

Some tool arguments are **injected**: `save_memory` also takes `config` and `store`, but LangGraph fills those in, and Claude only ever sees `fact`.

## Vocabulary

| Term | Meaning |
| --- | --- |
| tool call | Claude's request to run a tool with specific arguments |
| `ToolMessage` | the tool's result, sent back to Claude |
| agent | a model in a loop that chooses its own actions (tools) until it's done |
| ReAct | "reason + act": think, call a tool, look at the result, repeat |
| chunk | a small piece of a document |
| embedding / vector | a list of numbers that represents a text's meaning |
| similarity search | find the stored vectors closest to the question's vector |
| retriever | anything that returns relevant documents for a query |
| grounding | making the answer rely on retrieved documents, not memory |
| thread | one saved conversation, identified by `thread_id` |
| store | long-term key-value memory shared by all threads |

## What's next

After these lessons, the natural next step is **evaluating and shipping**: trace runs with LangSmith, build a small test set of questions and score the answers, compare prompts, and put the tutor behind a Streamlit or FastAPI web UI.
