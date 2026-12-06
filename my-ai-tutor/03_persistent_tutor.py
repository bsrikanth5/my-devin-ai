"""
LESSON 3: PERSISTENT TUTOR  (memory that survives restarts)

What it does:  A quiz tutor that remembers you between runs:
               - Quit in the middle of a quiz (Ctrl+C) and run it again: it
                 resumes at the same question.  (short-term memory: checkpoints)
               - Questions you got wrong are saved, and future quizzes focus on
                 those weak spots.                (long-term memory: a store)

    START -> ask_question -> get_answer (pause) -> grade --(more?)--> ask_question
                                                         `--(done)---> END

New ideas:
  1. SqliteSaver  - the same checkpointer idea as my-langgraph lesson 3, but it
                    saves to a file (quiz_checkpoints.sqlite) instead of RAM, so
                    state survives the program closing.
  2. thread_id    - one saved conversation per user. Different name = fresh start.
  3. get_state()  - look at a thread's saved state, e.g. "is a quiz paused?"
  4. Store        - long-term memory that is shared across ALL threads, organised
                    by a namespace (like a folder) and a key (like a file name).
  5. Injected store - a node that declares a `store` parameter gets the store
                    passed in automatically by LangGraph.

Run:  python 03_persistent_tutor.py
      (Ctrl+C mid-quiz, then run it again with the same name to resume.)
"""
import sqlite3
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.store.sqlite import SqliteStore
from langgraph.types import Command, interrupt

from common import HERE, get_llm

NUM_QUESTIONS = 3
# Two git-ignored files. Delete them to wipe the tutor's memory.
CHECKPOINTS_DB = HERE / "quiz_checkpoints.sqlite"   # short-term: where each quiz is paused
MEMORY_DB = HERE / "quiz_memory.sqlite"             # long-term: your weak spots

llm = get_llm(temperature=0.7)


class State(TypedDict, total=False):
    user: str
    topic: str
    question_num: int
    question: str
    asked: list[str]
    answer: str
    score: int


def weak_spots_namespace(user: str) -> tuple:
    # A namespace is like a folder path in the store: ("weak_spots", "asha").
    return ("weak_spots", user)


# --- Nodes. `store` is filled in by LangGraph because we compile with store=...
def ask_question(state: State, *, store: BaseStore) -> dict:
    num = state["question_num"] + 1
    missed = [item.value["question"]
              for item in store.search(weak_spots_namespace(state["user"]), limit=5)]
    focus = (f"The student previously got these wrong, so test the same ideas in a "
             f"new way: {missed}. " if missed else "")
    reply = llm.invoke(
        f"Write quiz question #{num} about {state['topic']} for a beginner. {focus}"
        "It must have a short answer (a word or a phrase). Reply with the question "
        f"only. Don't repeat any of these: {state['asked'] or 'none yet'}"
    )
    print(f"\nQuestion {num}: {reply.content}")
    return {"question_num": num, "question": reply.content,
            "asked": state["asked"] + [reply.content]}


def get_answer(state: State) -> dict:
    return {"answer": interrupt("Your answer: ")}


def grade(state: State, *, store: BaseStore) -> dict:
    reply = llm.invoke(
        f"Question: {state['question']}\nStudent answer: {state['answer']}\n"
        "Is the answer correct? Reply CORRECT, or WRONG followed by the right answer "
        "in a few words."
    ).content.strip()
    namespace = weak_spots_namespace(state["user"])
    if reply.upper().startswith("CORRECT"):
        print("Correct!")
        return {"score": state["score"] + 1}
    print(f"Not quite: {reply.removeprefix('WRONG').strip(' :.-')}")
    # Long-term memory: save the miss. The key is the question text, so the same
    # question is stored only once.
    store.put(namespace, state["question"], {"topic": state["topic"],
                                             "question": state["question"],
                                             "your_answer": state["answer"]})
    return {}


def after_grade(state: State) -> str:
    return "ask_question" if state["question_num"] < NUM_QUESTIONS else END


builder = StateGraph(State)
builder.add_node("ask_question", ask_question)
builder.add_node("get_answer", get_answer)
builder.add_node("grade", grade)
builder.add_edge(START, "ask_question")
builder.add_edge("ask_question", "get_answer")
builder.add_edge("get_answer", "grade")
builder.add_conditional_edges("grade", after_grade, ["ask_question", END])

# --- Open both memories. check_same_thread=False lets LangGraph use the
#     connection from its worker threads.
checkpointer = SqliteSaver(sqlite3.connect(CHECKPOINTS_DB, check_same_thread=False))
store = SqliteStore(sqlite3.connect(MEMORY_DB, check_same_thread=False,
                                    isolation_level=None))  # the store manages its own transactions
store.setup()                           # creates the store's tables the first time
graph = builder.compile(checkpointer=checkpointer, store=store)


def main():
    # Store namespaces can't contain periods, so "A. Patel" becomes "a patel".
    user = input("Your name: ").strip().lower().replace(".", "") or "me"
    config = {"configurable": {"thread_id": user}}   # one saved thread per user

    snapshot = graph.get_state(config)
    if snapshot.next:   # the saved thread has an unfinished quiz
        values = snapshot.values
        print(f"\nWelcome back, {user}! Resuming your {values['topic']} quiz.")
        if snapshot.interrupts:   # paused, waiting for an answer
            print(f"Question {values['question_num']}: {values['question']}")
            result = {"__interrupt__": snapshot.interrupts}
        else:                     # stopped in the middle of a step (e.g. grading)
            result = graph.invoke(None, config)   # None = carry on from the checkpoint
    else:
        missed = store.search(weak_spots_namespace(user), limit=5)
        if missed:
            print("\nLast time you missed:")
            for item in missed:
                print(f"  - {item.value['question']}  (you said: {item.value['your_answer']})")
        topic = input("\nQuiz topic (e.g. Python lists): ").strip() or "Python lists"
        start = {"user": user, "topic": topic, "question_num": 0, "asked": [], "score": 0}
        result = graph.invoke(start, config)

    try:
        while "__interrupt__" in result:
            answer = input(result["__interrupt__"][0].value)
            result = graph.invoke(Command(resume=answer), config)
    except (KeyboardInterrupt, EOFError):
        print("\n\nProgress saved. Run again with the same name to resume.")
        return
    print(f"\nFinished! Score: {result['score']}/{NUM_QUESTIONS}")


if __name__ == "__main__":
    main()

# Try it:
#  1. Start a quiz, answer one question, press Ctrl+C, then run again with the
#     same name. Then try a different name: a separate thread, so a fresh start.
#  2. Answer a question wrong on purpose, finish, and start a new quiz. The
#     "Last time you missed" list and the next questions should reflect it.
#  3. Peek inside the memory file:
#       sqlite3 quiz_memory.sqlite "select prefix, key from store;"
#  4. Remove a weak spot once you've mastered it: in grade(), when the answer is
#     correct, call store.delete(namespace, key) for a matching question.
#  5. Print every saved checkpoint of a thread:
#       for snap in graph.get_state_history(config): print(snap.next, snap.values.get("score"))
