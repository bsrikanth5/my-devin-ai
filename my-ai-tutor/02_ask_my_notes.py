"""
LESSON 2: ASK MY NOTES  (RAG: retrieval-augmented generation)

What it does:  Indexes the lesson files in this repo (Python, Java, LangGraph),
               then answers your questions using ONLY those notes, and cites
               which file each fact came from.

    INDEXING (once, at start-up):
        load files -> split into chunks -> embed each chunk -> vector store

    ASKING (every question):
        START -> retrieve --(found relevant chunks?)--> generate -> END
                         `--(nothing relevant)------> no_answer -> END

New ideas:
  1. Documents       - text plus metadata (here: which file it came from).
  2. Text splitter   - cuts long files into overlapping chunks, so we can send
                       Claude just the relevant parts.
  3. Embeddings      - turn text into vectors; similar meaning = nearby vectors.
  4. Vector store    - stores the vectors and finds the chunks closest to your
                       question (similarity search).
  5. Grounding       - tell Claude to answer only from the retrieved chunks and
                       cite them, so you can check the answer.

Run:  python 02_ask_my_notes.py          (type 'quit' to exit)
      python 02_ask_my_notes.py ../01-python-basics   (index just one folder)
"""
import sys
from pathlib import Path
from typing import TypedDict

from langchain_core.documents import Document
from langgraph.graph import END, START, StateGraph

from common import REPO_ROOT, build_notes_index, get_llm

TOP_K = 4          # how many chunks to retrieve per question
MIN_SCORE = 0.6    # similarity cut-off (0..1). This model scores even unrelated text
                   # around 0.45-0.55, so real matches are the ones above ~0.6.

llm = get_llm(temperature=0)

# --- 1. Indexing: load -> split -> embed -> store (see common.py).
notes_folder = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO_ROOT
vector_store = build_notes_index(notes_folder)


class State(TypedDict, total=False):
    question: str
    docs: list[Document]
    answer: str


# --- 2. Retrieve: find the chunks whose meaning is closest to the question.
def retrieve(state: State) -> dict:
    results = vector_store.similarity_search_with_score(state["question"], k=TOP_K)
    for doc, score in results:
        print(f"  [retrieve] {score:.2f}  {doc.metadata['source']}")
    return {"docs": [doc for doc, score in results if score >= MIN_SCORE]}


def route_after_retrieve(state: State) -> str:
    return "generate" if state["docs"] else "no_answer"


# --- 3. Generate: answer using ONLY the retrieved chunks, with citations.
def generate(state: State) -> dict:
    context = "\n\n".join(
        f"[{i}] (from {doc.metadata['source']})\n{doc.page_content}"
        for i, doc in enumerate(state["docs"], start=1)
    )
    reply = llm.invoke(
        "Answer the question using ONLY the numbered notes below. "
        "Cite the notes you used like [1] or [2]. If the notes don't contain the "
        "answer, say so instead of guessing. Keep it short and beginner-friendly.\n\n"
        f"NOTES:\n{context}\n\nQUESTION: {state['question']}"
    )
    sources = "\n".join(f"  [{i}] {doc.metadata['source']}"
                        for i, doc in enumerate(state["docs"], start=1))
    return {"answer": f"{reply.content}\n\nSources:\n{sources}"}


def no_answer(state: State) -> dict:
    return {"answer": "I couldn't find anything about that in your notes."}


builder = StateGraph(State)
builder.add_node("retrieve", retrieve)
builder.add_node("generate", generate)
builder.add_node("no_answer", no_answer)
builder.add_edge(START, "retrieve")
builder.add_conditional_edges("retrieve", route_after_retrieve, ["generate", "no_answer"])
builder.add_edge("generate", END)
builder.add_edge("no_answer", END)
graph = builder.compile()


def main():
    print("\nAsk about your notes - try: 'How does the Builder pattern work?' or "
          "'What does interrupt() do?'  Type 'quit' to exit.\n")
    while True:
        question = input("You: ").strip()
        if question.lower() in {"quit", "exit", "q"}:
            break
        if question:
            result = graph.invoke({"question": question})
            print(f"\n{result['answer']}\n")


if __name__ == "__main__":
    main()

# Try it:
#  1. Ask something that is NOT in your notes ("What is the capital of France?").
#     Watch the scores in [retrieve]: it should take the no_answer path.
#  2. Change MIN_SCORE to 0.3 and ask again. What goes wrong when the cut-off
#     is too low? And what happens at 0.8?
#  3. Change chunk_size in common.py to 200, then to 3000. Small chunks lose
#     context; huge chunks waste tokens and blur the search.
#  4. Print vector_store.embeddings.embed_query("hello")[:5] to see the first
#     five numbers of a real embedding vector.
