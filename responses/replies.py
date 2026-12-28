"""Writes the reply we want T5 to learn for a form.

Every reply mentions all the details in the form. Most situations have several
wordings, and one is picked at random.
"""
import re

from responses.pools import MEALS, TASKS

NUMBERS = ["no", "one", "two", "three", "four", "five"]
NAMES = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
         "january", "february", "march", "april", "may", "june", "july", "august",
         "september", "october", "november", "december"}


# ------------------------------------------------- small pieces of a sentence

def join(values):
    """['a', 'b', 'c'] -> 'a, b and c'"""
    return " and ".join([", ".join(values[:-1]), values[-1]] if len(values) > 1 else values)


def title(text):
    """'adam and sara' -> 'Adam and Sara', but 'the gym' stays as it is."""
    if text.startswith("the "):
        return text
    return " ".join(w if w == "and" else w.capitalize() for w in text.split())


def date_words(date):
    return " ".join(w.capitalize() if w in NAMES else w for w in date.split())


def on(date):
    """'friday' -> ' on Friday', 'tomorrow' -> ' tomorrow', '' -> ''"""
    if not date:
        return ""
    first = date.split()[0].lower()
    if first in NAMES:
        return " on " + date_words(date)
    if " of " in date:  # "fifth of march"
        return " on the " + date_words(date)
    return " " + date_words(date)


def at(time):
    """'9:00 AM' -> ' at 9:00 AM', 'after lunch' -> ' after lunch'"""
    if not time:
        return ""
    return (" at " if re.search(r"\d [AP]M$", time) else " ") + time


def a(noun):
    return ("an " if noun[0] in "aeiou" else "a ") + noun


def what(details):
    """'meeting with Adam at Starbucks', from an entity dict or a results row."""
    name = details.get("event_name") or details.get("meal_type") or ""
    text = name
    if details.get("person"):
        text += " with " + title(details["person"])
    if details.get("relation"):
        text += " with your " + details["relation"]
    if details.get("place_name"):
        text += " at " + title(details["place_name"])
    return text


def has_name(details):
    return "event_name" in details or "meal_type" in details


def named(details, your=True):
    """'your meeting' or 'a meeting', but tasks are quoted: '"pay the rent"'."""
    name = details.get("event_name") or details.get("meal_type")
    if name in TASKS:
        return what(details).replace(name, f'"{name}"', 1)
    if your:
        return "your " + what(details)
    return what(details) if name in MEALS else a(what(details))


# ------------------------------------------------- one function per intent

def reply(form, pick):
    """pick chooses one wording from a list, such as random.choice."""
    e = {kind: values[0] if kind in ("time", "date", "timeofday", "list_name")
         else join(values) for kind, values in form["entities"].items()}
    # "on Friday morning", or just "tonight"
    e["when"] = on(" ".join(e[k] for k in ("date", "timeofday") if k in e))
    if len(form["entities"].get("date", [])) > 1:
        options = [WHICH_DAY.format(join([date_words(d) for d in form["entities"]["date"]]))]
    else:
        options = REPLIES[form["intent"]](form["status"], e, form)
    # Start every sentence with a capital letter.
    return re.sub(r"(^|[!?.] )([a-z])", lambda m: m[1] + m[2].upper(), pick(options))


WHICH_DAY = "I heard {}. Which day do you mean?"


def ask_date(e, subject):
    """The user gave a date we do not understand, or more than one day."""
    return [f"Which day do you mean by \"{e['date']}\"{subject}?",
            f"I need one exact day{subject}. Which day do you mean by \"{e['date']}\"?"]


def ask_time(e, subject):
    if re.search(r"\d [AP]M$", e["time"]):  # "today at 9:00 AM", but it is later now
        return [f"{e['time']}{e['when']} has already passed. What time should I use{subject}?"]
    return [f"What exact time do you mean by \"{e['time']}\"{subject}{e['when']}?",
            f"I didn't understand \"{e['time']}\". What time should I use{subject}{e['when']}?"]


def alarm_set(status, e, form):
    reason = f" for your {e['event_name']}" if "event_name" in e else ""
    when, time = e["when"], e.get("time", "")
    if status == "success":
        return [f"Your alarm{reason} is set for {time}{when}.",
                f"Done! I set an alarm{reason} for {time}{when}.",
                f"Okay, your alarm{reason} will be at {time}{when}."]
    if status == "ambiguous_time":
        return [f"Should I set the alarm{reason}{when} for {time} AM or {time} PM?",
                f"Do you want the alarm{reason}{when} at {time} in the morning or in the evening?"]
    if status == "missing_info":
        if form["missing"] == ["date"]:
            return ask_date(e, f" for the {time} alarm{reason}")
        if time:
            return ask_time(e, f" for the alarm{reason}")
        return [f"What time should I set the alarm for{reason and ' your ' + e['event_name']}{when}?",
                f"Sure, what time do you want the alarm{reason}{when}?"]
    return [f"Sorry, something went wrong and I couldn't set your alarm{reason} for {time}{when}."]


def alarm_query(status, e, form):
    when = e["when"]
    if status == "success":
        same_day = "date" in e and all(r["date"] == e["date"] for r in form["results"])
        rows = [r["time"] + (f" for your {r['event_name']}" if "event_name" in r else "")
                + ("" if same_day else on(r["date"])) for r in form["results"]]
        when = when if "date" in e else ""
        if len(rows) == 1:
            return [f"You have one alarm{when}, at {rows[0]}.", f"Your alarm{when} is at {rows[0]}."]
        return [f"You have {NUMBERS[len(rows)]} alarms{when}, at {join(rows)}.",
                f"Your alarms{when} are at {join(rows)}."]
    if status == "not_found":
        return [f"You don't have any alarms{when}.", f"There are no alarms set{when}."]
    if status == "missing_info":
        return ask_date(e, "")
    return [f"Sorry, something went wrong and I couldn't check your alarms{when}."]


def calendar_set(status, e, form):
    when, time = e["when"], e.get("time", "")
    yours = named(e) if has_name(e) else ""
    if status == "success":
        return [f"I added {yours}{when}{at(time)}.",
                f"Done! {yours} is on your calendar{when}{at(time)}.",
                f"Okay, I put {yours} on your calendar{when}{at(time)}."]
    if status == "ambiguous_time":
        return [f"Is {yours}{when} at {time} AM or {time} PM?",
                f"Should I add {yours}{when} at {time} in the morning or in the evening?"]
    if status == "missing_info":
        if form["missing"] == ["date"] and "date" in e:
            return ask_date(e, f" for {yours}{at(time)}")
        if form["missing"] == ["date"]:
            return [f"What day is {yours}{at(time)}?",
                    f"What day should I add {yours}{at(time)}?"]
        if form["missing"] == ["event_name"]:
            return [f"What should I add to your calendar{when}{at(time)}?",
                    f"What is the event{when}{at(time)} called?"]
        return [f"What should I add to your calendar{at(time)}, and on what day?"]
    return [f"Sorry, something went wrong and I couldn't add {yours}{when}{at(time)}."]


def calendar_rows(e, form):
    """Describe the events found. The date is left out if the user named that day."""
    same_day = "date" in e and all(r["date"] == e["date"] for r in form["results"])
    return [named(r, your=False) + ("" if same_day else on(r["date"])) + at(r.get("time"))
            for r in form["results"]]


def calendar_query(status, e, form):
    when = e["when"]
    if status == "success":
        rows = calendar_rows(e, form)
        if len(rows) == 1:
            row = form["results"][0]
            event = named(row, your=False) + on(row["date"]) + at(row.get("time"))
            if "date" in e and row["date"] != e["date"]:  # "this week"
                return [f"{when.strip()}, you have {event}.", f"You have one event{when}: {event}."]
            return [f"You have {event}.", f"There is one event: {event}."]
        return [f"You have {NUMBERS[len(rows)]} events{when}: {join(rows)}.",
                f"Here is what I found{when}: {join(rows)}."]
    if status == "not_found":
        if has_name(e):
            plural = e.get("event_name", "").endswith("s")
            thing = f"any {what(e)}" if plural else named(e, your=False)
            return [f"You don't have {thing}{when}.", f"I couldn't find {thing}{when}."]
        with_whom = what(e)
        return [f"You have nothing scheduled{with_whom}{when}.",
                f"There is nothing on your calendar{with_whom}{when}."]
    if status == "missing_info":
        return ask_date(e, "")
    return [f"Sorry, something went wrong and I couldn't check your calendar{when}."]


def calendar_remove(status, e, form):
    when, time = e["when"], e.get("time", "")
    yours = named(e) if has_name(e) else "your event" + what(e)
    if status == "success":
        return [f"I removed {yours}{when}{at(time)}.",
                f"Done! {yours}{when}{at(time)} is off your calendar.",
                f"Okay, I cancelled {yours}{when}{at(time)}."]
    if status == "not_found":
        return [f"I couldn't find {yours}{when}{at(time)}.",
                f"I looked for {yours}{when}{at(time)}, but it isn't on your calendar."]
    if status == "multiple_matches":
        rows = calendar_rows(e, form)
        return [f"I found {NUMBERS[len(rows)]} events{when}: {join(rows)}. Which one should I remove?",
                f"Which one should I remove{when}: {', '.join(rows[:-1])} or {rows[-1]}?"]
    if status == "ambiguous_time":
        return [f"Is {yours}{when} at {time} AM or {time} PM?"]
    if status == "missing_info":
        if form["missing"] == ["event_name"]:
            return ["Which event should I remove?", "What should I remove from your calendar?"]
        if form["missing"] == ["time"]:
            return ask_time(e, f" for {yours}")
        return ask_date(e, f" for {yours}")
    return [f"Sorry, something went wrong and I couldn't remove {yours}{when}{at(time)}."]


def lists_createoradd(status, e, form):
    items, name = e.get("item_name"), e.get("list_name")
    if status == "success" and items:
        return [f"I added {items} to your {name} list.",
                f"Done! I put {items} on your {name} list."]
    if status == "success":
        return [f"I created your {name} list.", f"Done! Your {name} list is ready."]
    if status == "missing_info":
        if items:
            return [f"Which list should I add {items} to?", f"Where should I put {items}?"]
        return ["What should I call the list?", "Which list do you mean?"]
    if items:
        return [f"Sorry, something went wrong and I couldn't add {items} to your {name} list."]
    return [f"Sorry, something went wrong and I couldn't create your {name} list."]


def lists_query(status, e, form):
    items, name = e.get("item_name"), e.get("list_name")
    results = form["results"]
    if status == "success" and not items:
        if not name:
            names = join([r["list_name"] for r in results])
            if len(results) == 1:
                return [f"You have one list: {names}."]
            return [f"You have {NUMBERS[len(results)]} lists: {names}.", f"Your lists are {names}."]
        found = join([r["item_name"] for r in results])
        return [f"Your {name} list has {found}.", f"On your {name} list, you have {found}."]
    if status == "success":
        found = [r["item_name"] for r in results]
        absent = [i for i in form["entities"]["item_name"] if i not in found]
        but = f", but not {join(absent)}" if absent else ""
        if name:
            return [f"Yes, I found {join(found)} on your {name} list{but}." if not absent
                    else f"I found {join(found)} on your {name} list{but}."]
        places = join([f"your {r['list_name']} list" for r in results])
        return [f"Yes, I found {items} on {places}."]
    if status == "not_found":
        if items:
            where = f"your {name} list" if name else "any of your lists"
            return [f"No, I couldn't find {items} on {where}."]
        if name:
            return [f"I couldn't find anything on your {name} list.",
                    f"There is nothing on your {name} list."]
        return ["You don't have any lists yet."]
    where = f"your {name} list" if name else "your lists"
    return [f"Sorry, something went wrong and I couldn't check {where}{f' for {items}' if items else ''}."]


def lists_remove(status, e, form):
    items, name = e.get("item_name"), e.get("list_name")
    if status == "success":
        if items:
            return [f"I removed {items} from your {name} list.",
                    f"Done! I took {items} off your {name} list."]
        return [f"I deleted your {name} list.", f"Done! Your {name} list is gone."]
    if status == "needs_confirmation":
        return [f"Are you sure you want to delete your whole {name} list?",
                f"This will delete your whole {name} list. Are you sure?"]
    if status == "not_found":
        if items:
            return [f"I couldn't find {items} on your {name} list."]
        return [f"I couldn't find your {name} list.", f"You don't have a {name} list."]
    if status == "missing_info":
        if items:
            return [f"Which list should I remove {items} from?"]
        return ["Which list do you mean?"]
    if items:
        return [f"Sorry, something went wrong and I couldn't remove {items} from your {name} list."]
    return [f"Sorry, something went wrong and I couldn't delete your {name} list."]


REPLIES = {f.__name__: f for f in (alarm_set, alarm_query, calendar_set, calendar_query,
                                   calendar_remove, lists_createoradd, lists_query, lists_remove)}
