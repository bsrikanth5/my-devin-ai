# my-ai-tutor

The next stage after [`my-langgraph`](../my-langgraph/): build an **AI study tutor** that uses tools, searches your own notes, and remembers you between runs. Every lesson uses Claude.

Read **[PRIMER.md](PRIMER.md)** first. It explains tools, agents, RAG, embeddings and memory in plain language.

## Lessons

| # | File | What you build | Main ideas |
| --- | --- | --- | --- |
| 1 | [`01_research_agent.py`](01_research_agent.py) | An assistant that decides when to use a calculator, Wikipedia or the date | `@tool`, `bind_tools`, `ToolNode`, the agent loop |
| 2 | [`02_ask_my_notes.py`](02_ask_my_notes.py) | Ask questions about this repo's lessons and get answers with file citations | RAG: chunking, embeddings, vector store, retrieval |
| 3 | [`03_persistent_tutor.py`](03_persistent_tutor.py) | A quiz that resumes after you quit and focuses on questions you got wrong | `SqliteSaver` checkpoints, threads, a long-term `Store` |
| 4 | [`04_study_tutor.py`](04_study_tutor.py) | **Capstone:** a chat tutor that combines all three | RAG and memory as tools, injected arguments |

Shared code: [`common.py`](common.py) (Claude model, local embeddings, notes index) and [`tools.py`](tools.py) (calculator, Wikipedia, date). Each lesson starts with a comment explaining the new ideas and ends with **Try it** exercises.

## Setup (once)

You need Python 3.10+ and an [Anthropic API key](https://console.anthropic.com/settings/keys).

```bash
cd my-ai-tutor
python3 -m venv .venv
source .venv/bin/activate          # do this in every new terminal
pip install -r requirements.txt

cp .env.example .env               # then open .env and paste your key
```

If `ANTHROPIC_API_KEY` is already exported in your shell (for example from the macOS Keychain, see [`my-langgraph/README.md`](../my-langgraph/README.md)), you can skip `.env`.

Lessons 2 and 4 download a small free embedding model (about 70 MB) the first time they run. It's cached in `.fastembed_cache/`, so later runs work offline.

## Run a lesson

```bash
python 01_research_agent.py
python 02_ask_my_notes.py                     # indexes the whole repo
python 02_ask_my_notes.py ../01-python-basics  # or just one folder
python 03_persistent_tutor.py
python 04_study_tutor.py
```

Lessons 2 and 4 search whatever lesson files are in your checkout (`.md`, `.py`, `.java`), so they find more after the design-pattern and LangGraph lessons are merged.

## Where the memory lives

Lessons 3 and 4 save to SQLite files in this folder. They're git-ignored. Delete them to make the tutor forget everything.

| File | Holds |
| --- | --- |
| `quiz_checkpoints.sqlite` | Lesson 3: where each user's quiz is paused |
| `quiz_memory.sqlite` | Lesson 3: questions each user got wrong |
| `tutor_checkpoints.sqlite` | Lesson 4: each user's chat history |
| `tutor_memory.sqlite` | Lesson 4: facts the tutor saved about each user |

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `ANTHROPIC_API_KEY is not set` | Add the key to `.env`, or export it in your shell |
| `ModuleNotFoundError` | The venv isn't active: run `source .venv/bin/activate` |
| Lesson 2 says "couldn't find anything" for a real topic | Lower `MIN_SCORE` in `02_ask_my_notes.py`, or check the file is in your checkout |
| The agent stops with `GraphRecursionError` | It used too many steps; ask a simpler question or raise `recursion_limit` |
