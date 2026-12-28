"""Builds the response dataset: forms paired with the reply we want.

Run:  py -m responses.build_dataset

1. Invent a situation, such as two events tomorrow and the question "what's on tomorrow?".
2. Let the real action handler fill in the form, so forms are never made up by hand.
3. Write a reply with responses/replies.py.
4. Check that the reply mentions every detail in the form.
"""
import json
import logging
import random
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from actions import storage
from actions.handler import handle
from actions.normalize import parse_date
from responses import pools
from responses.preprocess import DATA, form_to_text, missing_facts
from responses.replies import reply

SIZES = {"train": 3000, "dev": 400, "test": 400}
EXAMPLES = Path(__file__).resolve().parents[1] / "contracts" / "response_form_examples.json"

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
DAYS = ["first", "second", "third", "fifth", "eighth", "tenth", "twelfth", "fifteenth",
        "eighteenth", "twentieth", "twenty first", "twenty fifth", "5", "14", "22"]
PERIODS = ["this week", "next week", "this weekend", "this month", "next month"]
UNCLEAR_TIMES = ["one", "three", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                 "6", "7", "8", "9", "10", "7:30", "8:15", "9:45", "six thirty", "ten fifteen"]
VAGUE_TIMES = ["after lunch", "after work", "before class", "after school", "before dinner"]
WAITS = ["in two hours", "in ten minutes", "in half an hour", "in an hour"]
PARTS = {"morning": (6, 11), "afternoon": (12, 17), "evening": (18, 22)}
UNKNOWN_DATES = ["memorial day", "in three days", "the fifteenth", "my birthday", "next year",
                 "friday next week", "the end of the month"]


class Situations:
    """Invents requests and storage contents from one split's values."""

    def __init__(self, split, values, seed):
        self.random = random.Random(seed)
        self.values = {name: pool[split] for name, pool in values.items()}
        self.path = Path(tempfile.mkdtemp()) / "storage.json"

    def pick(self, options):
        return self.random.choice(options)

    def chance(self, probability):
        return self.random.random() < probability

    # ---------------------------------------------- values

    def some(self, pool, most):
        return self.random.sample(self.values[pool], self.random.randint(1, most))

    def day(self):
        """Words for one day."""
        return self.pick(["today", "tomorrow", "tomorrow", self.pick(WEEKDAYS),
                          "next " + self.pick(WEEKDAYS), f"{self.pick(MONTHS)} {self.pick(DAYS)}",
                          f"{self.pick(DAYS[:12])} of {self.pick(MONTHS)}"])

    def time(self, entities=None, first=7, last=21):
        """A clock time that agrees with "morning" or "evening" if the user said it."""
        part = (entities or {}).get("timeofday", [None])[0]
        first, last = PARTS.get(part, (first, last))
        minute = self.pick([0, 0, 0, 15, 30, 45, self.random.randrange(60)])
        hour = self.random.randint(first, last)
        return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"

    def event(self, extras=0.35):
        """Entities that name an event, such as a meeting with adam."""
        if self.chance(0.1):
            details = {"meal_type": [self.pick(pools.MEALS)]}
        elif self.chance(0.2):
            return {"event_name": [self.pick(self.values["tasks"])]}
        else:
            details = {"event_name": [self.pick(self.values["events"])]}
        if self.chance(extras):
            details["person"] = self.some("people", 2)
        elif self.chance(extras / 2):
            details["relation"] = [self.pick(self.values["relations"])]
        if self.chance(extras / 2):
            details["place_name"] = [self.pick(self.values["places"])]
        return details

    def maybe(self, probability, **entity):
        return {k: [v] for k, v in entity.items()} if self.chance(probability) else {}

    def when(self, date=0.5):
        found = self.maybe(date, date=self.day())
        if found and self.chance(0.15) and "today" not in found["date"][0] \
                and " of " not in found["date"][0]:
            found["timeofday"] = [self.pick(["morning", "afternoon", "evening"])]
        return found

    # ---------------------------------------------- running the real handler

    def form(self, intent, entities, data=None, broken=False, confirmed=False):
        if broken:
            self.path.write_text("broken", encoding="utf-8")
        else:
            storage.save({"alarms": [], "events": [], "lists": {}, **(data or {})}, self.path)
        return handle(intent, entities, self.now, self.path, confirmed)

    def saved(self, details, date=None, with_time=0.85):
        """A stored event or alarm, on a day that fits the user's date words."""
        first, last = parse_date(date, self.now.date()) if date else (
            self.now.date() + timedelta(days=1), self.now.date() + timedelta(days=25))
        first = max(first, min(last, self.now.date()))
        day = first + timedelta(days=self.random.randint(0, (last - first).days))
        entry = {kind: " and ".join(values) for kind, values in details.items()}
        entry["date"] = day.isoformat()
        if self.chance(with_time):
            entry["time"] = self.time()
        return entry

    # ---------------------------------------------- one function per intent

    def alarm_set(self, broken=False):
        entities = self.when()
        if self.chance(0.2):
            entities["event_name"] = [self.pick(self.values["events"])]
        clock = self.time(entities, 0, 23)
        time = self.pick([clock] * 7 + [self.pick(UNCLEAR_TIMES)] * 3
                         + [self.pick(VAGUE_TIMES + WAITS), None, None])
        if broken:
            time = clock
        if time:
            entities["time"] = [time]
        if not broken and self.chance(0.05):
            entities["date"] = [self.pick(UNKNOWN_DATES + PERIODS)]
            entities["time"] = [self.time()]
            entities.pop("timeofday", None)
        return self.form("alarm_set", entities, broken=broken)

    def alarm_query(self, broken=False):
        date = self.pick([None, self.day(), self.day(), self.pick(PERIODS)])
        entities = {"date": [date]} if date else {}
        if not broken and self.chance(0.08):
            return self.form("alarm_query", {"date": [self.pick(UNKNOWN_DATES)]})
        alarms = []
        if self.chance(0.75):
            for _ in range(self.random.randint(1, 4)):
                reason = self.maybe(0.2, event_name=self.pick(self.values["events"]))
                alarms.append(self.saved(reason, date, with_time=1))
        return self.form("alarm_query", entities, {"alarms": alarms}, broken)

    def calendar_set(self, broken=False):
        kind = "good" if broken else self.pick(["good"] * 6 + ["no date", "no date", "no name",
                                                              "nothing", "unclear", "unclear", "bad date"])
        entities = {} if kind in ("no name", "nothing") else self.event()
        if kind not in ("no date", "nothing"):
            entities.update(self.when(1))
        if kind == "bad date":
            entities["date"] = [self.pick(UNKNOWN_DATES + PERIODS)]
            entities.pop("timeofday", None)
        if kind == "unclear":
            entities["time"] = [self.pick(UNCLEAR_TIMES)]
        elif self.chance(0.75):
            vague = self.chance(0.08) and "timeofday" not in entities
            entities["time"] = [self.pick(VAGUE_TIMES) if vague else self.time(entities)]
        return self.form("calendar_set", entities, broken=broken)

    def calendar_query(self, broken=False):
        if broken:
            return self.form("calendar_query", self.maybe(0.8, date=self.day()), broken=True)
        if self.chance(0.08):
            dates = self.pick([[self.pick(UNKNOWN_DATES)], self.random.sample(WEEKDAYS, 2)])
            return self.form("calendar_query", {"date": dates})
        date = self.pick([None, self.day(), self.day(), self.day(), self.pick(PERIODS)])
        entities = {"date": [date]} if date else {}
        shared = {}  # what the user asked about: "my meetings with adam"
        if self.chance(0.4):
            shared = self.pick([{"person": [self.pick(self.values["people"])]},
                                {"event_name": [self.pick(self.values["events"])]}])
        events = []
        if self.chance(0.75):
            for _ in range(self.random.randint(1, 4)):
                events.append(self.saved({**self.event(), **shared}, date))
                events[-1].pop("meal_type" if "event_name" in shared else "relation", None)
        if "event_name" in shared and self.chance(0.4):  # "do i have any meetings"
            shared = {"event_name": [shared["event_name"][0] + "s"]}
        return self.form("calendar_query", {**shared, **entities}, {"events": events})

    def calendar_remove(self, broken=False):
        event = self.event(0.25)
        date = self.day() if self.chance(0.6) else None
        entities = {**event, **({"date": [date]} if date else {})}
        kind = "one" if broken else self.pick(
            ["one"] * 4 + ["many"] * 3 + ["none"] * 2 + ["unclear", "vague", "nothing", "bad date"])
        events = [self.saved(event, date)]
        if kind == "many":
            if date and self.chance(0.4):  # "cancel my events tomorrow"
                entities = {"date": [date]}
                events = [self.saved(self.event(), date) for _ in range(self.random.randint(2, 4))]
            else:
                name = {k: v for k, v in event.items() if k in ("event_name", "meal_type")}
                entities = {**name, **({"date": [date]} if date else {})}
                events = [self.saved({**name, "person": [person]}, date, with_time=1)
                          for person in self.some("people", 3)]
        elif kind == "none":
            events = []
        elif kind == "unclear":
            entities["time"] = [self.pick(UNCLEAR_TIMES)]
        elif kind == "vague":
            entities["time"] = [self.pick(VAGUE_TIMES)]
        elif kind == "nothing":
            entities = {}
        elif kind == "bad date":
            entities["date"] = [self.pick(UNKNOWN_DATES)]
        elif self.chance(0.4) and "time" in events[0]:
            entities["time"] = [events[0]["time"]]
        elif self.chance(0.15) and date:
            entities = {"date": [date]}
        return self.form("calendar_remove", entities, {"events": events}, broken)

    def list_and_items(self, no_name=0.2, no_items=0.3):
        entities = {}
        if not self.chance(no_items):
            entities["item_name"] = self.some("items", 3)
        if not self.chance(no_name):
            entities["list_name"] = [self.pick(self.values["lists"])]
        return entities

    def lists_createoradd(self, broken=False):
        return self.form("lists_createoradd", self.list_and_items(0 if broken else 0.2), broken=broken)

    def lists_query(self, broken=False):
        entities = self.list_and_items(0.35, 0.7)
        name, items = entities.get("list_name", [None])[0], entities.get("item_name", [])
        lists = {}
        if self.chance(0.8):
            for other in self.some("lists", 4):
                lists[other] = self.some("items", 4)
            if name:
                lists[name] = self.some("items", 5)
            if items:
                target = lists[name or self.pick(list(lists))]
                target[:] = [i for i in target if i not in items] + items[:self.random.randint(1, len(items))]
                if not name:
                    entities["item_name"] = items = items[:1]
        return self.form("lists_query", entities, {"lists": lists}, broken)

    def lists_remove(self, broken=False):
        entities = self.list_and_items(0 if broken else 0.15, 0.4)
        lists = {}
        if self.chance(0.75) and "list_name" in entities:
            lists[entities["list_name"][0]] = self.some("items", 3) + entities.get("item_name", [])
        return self.form("lists_remove", entities, {"lists": lists}, broken, self.chance(0.4))

    def make(self):
        """One random form with its reply."""
        self.now = datetime(2027, 1, 1, 8) + timedelta(hours=self.random.randrange(365 * 24))
        intents = [self.alarm_set, self.alarm_query, self.calendar_set, self.calendar_query,
                   self.calendar_query, self.calendar_remove, self.lists_createoradd,
                   self.lists_query, self.lists_remove]
        form = self.pick(intents)(broken=self.chance(0.05))
        return form, reply(form, self.pick)


def row(form, target):
    lost = missing_facts(form, target)
    assert not lost, f"The reply forgets {lost}: {target}\n{form}"
    return {"input": form_to_text(form), "target": target, "form": form}


def build():
    logging.disable()  # we break the storage on purpose to get "error" forms
    shuffle = random.Random(42).shuffle
    text = EXAMPLES.read_text(encoding="utf-8")  # these examples go into train
    values = {name.lower(): pools.split(getattr(pools, name), shuffle, text)
              for name in ("EVENTS", "TASKS", "PEOPLE", "RELATIONS", "PLACES", "ITEMS", "LISTS")}

    agreed = json.loads(text)
    data = {"train": [row(e["form"], e["response"]) for e in agreed], "dev": [], "test": []}
    used = set()
    for seed, (split, size) in enumerate(SIZES.items()):
        situations = Situations(split, values, seed)
        seen = Counter(r["input"] for r in data[split])
        while len(data[split]) < size:
            new = row(*situations.make())
            # At most 3 wordings per input, and nothing in dev or test that was used before.
            if new["input"] in used or seen[new["input"]] >= 3 or new in data[split]:
                continue
            seen[new["input"]] += 1
            data[split].append(new)
        used |= set(seen)
        random.Random(seed).shuffle(data[split])
    return data


if __name__ == "__main__":
    data = build()
    DATA.mkdir(parents=True, exist_ok=True)
    for split, rows in data.items():
        with open(DATA / f"{split}.jsonl", "w", encoding="utf-8", newline="\n") as file:
            file.writelines(json.dumps(r) + "\n" for r in rows)
        print(f"{split}: {len(rows)} examples")
