"""Remembers the last question, so that a short answer like "9 am" or "yes" makes sense.

    chat = Dialogue(understand, generate_response)
    chat.reply("set an alarm")   # What time should I set the alarm for?
    chat.reply("9 am")           # Your alarm is set for 9:00 AM.

understand(text) returns (intent, entities): the work of Persons 1 and 2.

Try it without their models:  py -m dialogue.manager
"""
import re
from datetime import datetime

from actions import storage
from actions.handler import handle
from actions.normalize import AMBIGUOUS, ORDINALS, WEEKDAYS, parse_date, parse_time

# After these statuses, the assistant has asked something and waits for the answer.
QUESTIONS = ("missing_info", "ambiguous_time", "multiple_matches", "needs_confirmation")

YES = {"yes", "yeah", "yep", "sure", "ok", "okay", "confirm"}
NO = {"no", "nope", "not", "don't", "dont", "cancel", "stop", "never", "nevermind"}
GIVE_UP = {"no", "nope", "no thanks", "cancel", "cancel it", "cancel that", "stop",
           "never mind", "nevermind", "forget it"}
# A sentence that starts like this is a new request, not an answer.
NEW_REQUEST = re.compile(
    r"(please |can you |could you |i want to |i need to )*"
    r"(add|set|put|create|delete|remove|cancel|schedule|show|tell|wake|remind|"
    r"what|what's|when|which|is|are|do i|do we|make (a|an|me|my))\b")
# Small words around the real answer: "on friday", "it's my shopping".
AROUND = re.compile(r"^(((add|put|set|make|call|remove) it|it's|to|on|at|from|for|in|the|my|a|an) )+"
                    r"|( (on|at|in|for|the|please))+$")


class Dialogue:
    def __init__(self, understand, respond, path=storage.DEFAULT_PATH):
        self.understand, self.respond, self.path = understand, respond, path
        self.waiting = None  # the form of the question we asked, if any

    def reply(self, text, now=None):
        now = now or datetime.now()
        answer = " ".join(re.sub(r"[?!,\"]|\.(?=\s|$)", " ", text.lower()).split())
        if not answer:
            return "Sorry, I didn't catch that."

        form = self.waiting
        is_new = NEW_REQUEST.match(answer) and "it" not in answer.split()
        if form is None or (is_new and answer not in GIVE_UP):
            intent, entities = self.understand(text)
            form = handle(intent, entities, now, self.path)
        elif answer in GIVE_UP:
            self.waiting = None
            return "Okay, never mind."
        else:
            form = self._continue(form, answer, now)

        self.waiting = form if form["status"] in QUESTIONS else None
        return self.respond(form)

    def _continue(self, form, answer, now):
        """Call the handler again with the answer. If it is unclear, ask the same again."""
        intent, entities = form["intent"], form["entities"]
        if form["status"] == "needs_confirmation":
            words = set(answer.split())
            if not words & YES or words & NO:
                return form
            return handle(intent, entities, now, self.path, confirmed=True)
        if form["status"] == "multiple_matches":
            choice = _choose(form["results"], answer)
            if choice is None:
                return form
            return handle(intent, entities, now, self.path, choice=choice)
        return handle(intent, _fill(form, answer, now), now, self.path)


def _parts(text):
    """Every run of words in the text, longest first."""
    words = text.split()
    for size in range(len(words), 0, -1):
        for start in range(len(words) - size + 1):
            yield " ".join(words[start:start + size])


def _strip(text):
    return AROUND.sub("", AROUND.sub("", text)).strip()


def _find_date(answer, earlier, now):
    """Returns (the words that were the date, the date to use), or (None, None)."""
    today = now.date()
    spans = [(part, parse_date(part, today)) for part in _parts(answer)]
    days = [part for part, span in spans if span and span[0] == span[1]]
    weeks = [part for part, span in spans if span and span[0] != span[1]]
    if not days:
        return (weeks[0], weeks[0]) if weeks else (None, None)
    # "next week" and then "friday" means the friday of next week.
    weekday = _strip(days[0])
    if weekday in WEEKDAYS:
        for words in weeks + earlier:
            span = parse_date(words, today)
            if span and (span[1] - span[0]).days == 6:
                day = span[0].fromordinal(span[0].toordinal() + WEEKDAYS.index(weekday))
                if day >= today:
                    return days[0], f"{day:%B} {day.day}".lower()
    return days[0], days[0]


def _find_time(text, answer, earlier):
    """Returns the time in text, the answer without its date. earlier is an unclear time ("nine")."""
    half = None
    if re.search(r"(?<!\bi )\b(a\.?m|morning)\b", answer):
        half = "am"
    elif re.search(r"\b(p\.?m|afternoon|evening|night|tonight)\b", answer):
        half = "pm"
    times = [part for part in _parts(text) if parse_time(part)]
    time = times[0] if times else earlier if half else None
    if time and parse_time(time) == AMBIGUOUS and half:
        if "night" in answer and time.startswith(("12", "twelve")):
            half = "am"
        time = f"{time} {half}"
    return time


def _fill(form, answer, now):
    """Add the details in the answer to the ones we already had."""
    entities, missing = dict(form["entities"]), form["missing"]
    if "list_name" in missing:
        return {**entities, "list_name": [_strip(answer).removesuffix(" list")]}

    rest = answer
    if "date" in missing or "date" not in entities:
        words, day = _find_date(answer, entities.get("date", []), now)
        if day:
            entities["date"] = [day]
            rest = " ".join(answer.replace(words, " ", 1).split())
        elif "date" in missing and "event_name" not in missing:
            entities["date"] = [_strip(answer)]  # the handler will ask about these words

    if "time" in missing:
        unclear = entities["time"][0] if form["status"] == "ambiguous_time" else None
        time = _find_time(rest, answer, unclear)
        if time or rest:
            entities["time"] = [time or _strip(rest)]
    else:  # not asked for, so only take it if it is clearly a time
        clear = [part for part in _parts(rest) if parse_time(part)
                 and (re.search(r"[ap]\.?m$|:|noon|midnight", part) or f"at {part}" in rest)]
        if clear:
            entities["time"] = [clear[0]]
            rest = " ".join(rest.replace(clear[0], " ", 1).split())

    if "event_name" in missing and _strip(rest):
        name, _, person = _strip(rest).partition(" with ")
        entities["event_name"] = [name]
        if person:
            entities["person"] = [person]
    return entities


def _choose(results, answer):
    """The position of the event the user means, or None if that is unclear."""
    words = [w for w in answer.split()
             if w not in ("the", "one", "with", "at", "on", "my", "a", "an", "in", "please")]
    if not words:
        return None
    time = next((part for part in _parts(" ".join(words)) if parse_time(part)), None)
    if time:  # "10" fits both 10:00 AM and 10:00 PM
        clock = parse_time(time)
        clocks = [clock] if clock != AMBIGUOUS else [parse_time(f"{time} am"), parse_time(f"{time} pm")]
        rest = " ".join(words).replace(time, " ", 1).split()
        matches = [i for i, row in enumerate(results) if row.get("time") in clocks
                   and set(rest) <= set(" ".join(row.values()).lower().split())]
    else:
        matches = []
    matches = matches or [i for i, row in enumerate(results)
                          if set(words) <= set(" ".join(row.values()).lower().split())]
    if len(matches) == 1:
        return matches[0]
    if len(words) == 1 and not matches:  # "the second one"
        position = len(results) if words[0] == "last" else ORDINALS.get(words[0], 0)
        if 1 <= position <= len(results):
            return position - 1
    return None


if __name__ == "__main__":
    from responses.predict import generate_response

    def typed(text):
        """Stands in for the two models: "alarm_set date=friday time='9 am'"."""
        import shlex
        intent, *details = shlex.split(text)
        return intent, [dict(zip(("type", "value"), d.split("=", 1))) for d in details]

    print("Type a request like:  alarm_set date=friday   (Ctrl+C to stop)")
    print("Then answer the questions in normal words.")
    chat = Dialogue(typed, generate_response)
    while True:
        try:
            print("Assistant:", chat.reply(input("You: ")))
        except KeyError:
            print("Start with one of the 8 intents, such as alarm_set.")
        except (EOFError, KeyboardInterrupt):
            break
