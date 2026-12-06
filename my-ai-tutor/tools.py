"""Tools: plain Python functions that Claude may ASK us to run.

The @tool decorator reads three things and sends them to Claude:
  - the function name     -> the tool's name
  - the docstring         -> when Claude should use it (write it carefully!)
  - the type hints        -> what arguments it takes

Claude never runs code itself. It replies "please call calculator with
expression='2+2'", our program runs the function, and sends the result back.
"""
import ast
import json
import operator
import urllib.parse
import urllib.request
from datetime import date

from langchain_core.tools import tool

MAX_EXPONENT = 1000
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg,
}


def _evaluate(node):
    # Walk the parsed expression and allow only numbers and basic maths.
    # (Never use eval() on text that came from an LLM or a user.)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            # stops e.g. 9**9**9, which would run for hours
            raise ValueError(f"exponents above {MAX_EXPONENT} are not allowed")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_evaluate(node.operand))
    raise ValueError("only numbers and + - * / // % ** are allowed")


@tool
def calculator(expression: str) -> str:
    """Evaluate an arithmetic expression such as '(17 * 23) / 4'.
    Use this for any maths instead of calculating in your head."""
    try:
        return str(_evaluate(ast.parse(expression, mode="eval").body))
    except Exception as error:  # the error text goes back to Claude, so it can retry
        return f"Error: {error}"


def _get_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "my-ai-tutor-lesson/1.0"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


@tool
def wikipedia_summary(topic: str) -> str:
    """Look up a topic on Wikipedia and return a short summary.
    Use this for facts about people, places, history or technology."""
    try:
        query = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": topic,
                                        "srlimit": 1, "format": "json"})
        hits = _get_json(f"https://en.wikipedia.org/w/api.php?{query}")["query"]["search"]
        if not hits:
            return f"No Wikipedia page found for {topic!r}."
        title = urllib.parse.quote(hits[0]["title"].replace(" ", "_"))
        page = _get_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}")
        return f"{page['title']}: {page.get('extract', '')[:1200]}"
    except Exception as error:
        return f"Error: could not reach Wikipedia ({error})"


@tool
def today() -> str:
    """Return today's date. Use this when a question depends on the current date."""
    return date.today().isoformat()
