"""Turns a form (contracts/response_form.md) into the line of text T5 reads.

    form_to_text(form)
    -> "intent: alarm set | status: success | time: 9:00 AM | date: Friday"

T5 has no symbol for { or }, so we cannot give it JSON.
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "responses"

NAMES = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
         "january", "february", "march", "april", "may", "june", "july", "august",
         "september", "october", "november", "december"}


def title(text):
    """'adam and sara' -> 'Adam and Sara', but 'the gym' stays as it is."""
    if text.startswith("the "):
        return text
    return " ".join(w if w == "and" else w.capitalize() for w in text.split())


def date_words(date):
    return " ".join(w.capitalize() if w in NAMES else w for w in date.split())


def capitals(kind, value):
    """Names get their capital letters here, so T5 only has to copy them.

    T5 reads "amira" and "Amira" as different pieces, and it used to replace names
    it did not know with names it did ("Ibrahim").
    """
    if kind in ("person", "place_name"):
        return title(value)
    return date_words(value) if kind == "date" else value


def form_to_text(form):
    parts = [f"intent: {form['intent']}", f"status: {form['status']}"]
    parts += [f"{kind}: {', '.join(capitals(kind, v) for v in values)}"
              for kind, values in form["entities"].items()]
    if form["missing"]:
        parts.append("missing: " + ", ".join(form["missing"]))
    if form["results"]:
        rows = [", ".join(f"{kind} = {capitals(kind, value)}" for kind, value in row.items())
                for row in form["results"]]
        parts.append("results: " + " ; ".join(rows))
    return re.sub(r"(?<=[a-z])_(?=[a-z])", " ", " | ".join(parts))


def missing_facts(form, response):
    """Values from the form that the response does not mention.

    This is our factual-consistency check: an empty list means nothing was left out.
    """
    facts = [(kind, v) for kind, values in form["entities"].items() for v in values]
    facts += [fact for row in form["results"] for fact in row.items()]

    def mentioned(kind, value):
        # Whole words only, so "Samir" does not count as "Sam". For events,
        # "meetings" also counts as mentioned when the response says "meeting".
        ending = "s?" if kind == "event_name" else ""
        words = re.escape(value.removesuffix("s") if ending else value)
        return re.search(rf"(?<!\w){words}{ending}(?!\w)", response, re.IGNORECASE)

    return [value for kind, value in facts if not mentioned(kind, value)]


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
