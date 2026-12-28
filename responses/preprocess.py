"""Turns a form (contracts/response_form.md) into the line of text T5 reads.

    form_to_text(form)
    -> "intent: alarm set | status: success | time: 9:00 AM | date: friday"

T5 has no symbol for { or }, so we cannot give it JSON.
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "responses"


def form_to_text(form):
    parts = [f"intent: {form['intent']}", f"status: {form['status']}"]
    parts += [f"{kind}: {', '.join(values)}" for kind, values in form["entities"].items()]
    if form["missing"]:
        parts.append("missing: " + ", ".join(form["missing"]))
    if form["results"]:
        rows = [", ".join(f"{kind} = {value}" for kind, value in row.items())
                for row in form["results"]]
        parts.append("results: " + " ; ".join(rows))
    return re.sub(r"(?<=[a-z])_(?=[a-z])", " ", " | ".join(parts))


def missing_facts(form, response):
    """Values from the form that the response does not mention.

    This is our factual-consistency check: an empty list means nothing was left out.
    """
    values = [v for values in form["entities"].values() for v in values]
    values += [v for row in form["results"] for v in row.values()]
    response = response.lower()
    # "meetings" also counts as mentioned when the response says "meeting".
    return [v for v in values if v.lower().removesuffix("s") not in response]


def invented_facts(form, response):
    """Times and names in the response that are not in the form."""
    known = form_to_text(form).lower()
    times = re.findall(r"\d+:\d\d(?: [AP]M)?", response)
    # A capital letter in the middle of a sentence means a name, a weekday or a month.
    names = re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]+", response)
    if form["status"] == "ambiguous_time":  # there we offer both AM and PM
        times = [time[:-3] if time.endswith("M") else time for time in times]
    return [fact for fact in times + names if fact.lower() not in known]


def load_split(split):
    """split is 'train', 'dev' or 'test'."""
    with open(DATA / f"{split}.jsonl", encoding="utf-8") as file:
        return [json.loads(line) for line in file]
