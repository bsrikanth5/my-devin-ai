"""Shared helpers used by every lesson.

- get_llm():           the Claude chat model
- LocalEmbeddings:     turns text into vectors on your own machine (free)
- build_notes_index(): reads the repo's lesson files into a searchable index

Keeping these here lets each lesson focus on one new idea.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

HERE = Path(__file__).parent      # the my-ai-tutor/ folder
REPO_ROOT = HERE.parent           # the whole my-devin-ai repo
DEFAULT_MODEL = "claude-haiku-4-5"


def get_llm(temperature=0.3):
    load_dotenv(HERE / ".env")  # reads ANTHROPIC_API_KEY (and CLAUDE_MODEL)
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")
    return ChatAnthropic(
        model=os.getenv("CLAUDE_MODEL", DEFAULT_MODEL),
        temperature=temperature,
    )


class LocalEmbeddings(Embeddings):
    """An embedding model turns text into a list of numbers (a vector).

    Texts with similar meaning get vectors that point in similar directions,
    which is how we search by meaning instead of by exact words. Anthropic
    doesn't offer embeddings, so we use a small free model (about 70 MB,
    downloaded once) that runs on your own computer via the fastembed package.
    """

    def __init__(self, model_name="BAAI/bge-small-en-v1.5"):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name, cache_dir=str(HERE / ".fastembed_cache"))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()


NOTE_SUFFIXES = {".md", ".py", ".java"}
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".fastembed_cache"}


def load_notes(root: Path = REPO_ROOT) -> list[Document]:
    """Read every lesson file (.md, .py, .java) under root into a Document."""
    docs = []
    for path in sorted(root.rglob("*")):
        if path.suffix not in NOTE_SUFFIXES or SKIP_DIRS & set(path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if text.strip():
            docs.append(Document(page_content=text,
                                 metadata={"source": str(path.relative_to(root))}))
    return docs


def build_notes_index(root: Path = REPO_ROOT) -> InMemoryVectorStore:
    """Load -> split into chunks -> embed -> store. The four steps of RAG indexing."""
    docs = load_notes(root)
    splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
    chunks = splitter.split_documents(docs)
    print(f"Indexed {len(docs)} files as {len(chunks)} chunks.")
    return InMemoryVectorStore.from_documents(chunks, LocalEmbeddings())
