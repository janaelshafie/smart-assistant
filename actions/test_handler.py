"""Run:  py -m unittest actions.test_handler"""
import json
import logging
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from actions import storage
from actions.handler import handle
from actions.normalize import AMBIGUOUS, parse_date, parse_time

EXAMPLES = Path(__file__).resolve().parents[1] / "contracts" / "response_form_examples.json"
NOW = datetime(2026, 12, 28, 14, 0)  # a monday, 2 PM


class Normalize(unittest.TestCase):
    def test_times(self):
        for words, expected in {
            "nine am": "9:00 AM", "9am": "9:00 AM", "9:00 AM": "9:00 AM", "two p. m.": "2:00 PM",
            "2 p.m": "2:00 PM", "seven thirty am": "7:30 AM", "eight forty five pm": "8:45 PM",
            "7:30 pm": "7:30 PM", "19:00": "7:00 PM", "noon": "12:00 PM", "twelve am": "12:00 AM",
            "nine": AMBIGUOUS, "7:30": AMBIGUOUS, "eight o'clock": AMBIGUOUS,
            "after lunch": None, "two hours": None, "two four p. m.": None, "25:00": None, "": None,
        }.items():
            with self.subTest(words):
                self.assertEqual(parse_time(words), expected)
        self.assertEqual(parse_time("nine", "tonight"), "9:00 PM")

    def test_dates(self):
        for words, first, last in [
            ("today", (2026, 12, 28), None), ("tomorrow's", (2026, 12, 29), None),
            ("tomorrow morning", (2026, 12, 29), None), ("monday", (2026, 12, 28), None),
            ("next monday", (2027, 1, 4), None), ("friday", (2027, 1, 1), None),
            ("march fifth", (2027, 3, 5), None), ("fifth of march", (2027, 3, 5), None),
            ("march twenty first", (2027, 3, 21), None), ("march 5th", (2027, 3, 5), None),
            ("this week", (2026, 12, 28), (2027, 1, 3)), ("next week", (2027, 1, 4), (2027, 1, 10)),
            ("this weekend", (2027, 1, 2), (2027, 1, 3)), ("next month", (2027, 1, 1), (2027, 1, 31)),
        ]:
            with self.subTest(words):
                self.assertEqual(parse_date(words, NOW.date()), (date(*first), date(*(last or first))))
        for words in ("memorial day", "february thirtieth", "march", ""):
            with self.subTest(words):
                self.assertIsNone(parse_date(words, NOW.date()))


class Handler(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "storage.json"

    def do(self, intent, now=NOW, confirmed=False, **entities):
        entities = {k: v if isinstance(v, list) else [v] for k, v in entities.items()}
        return handle(intent, entities, now, self.path, confirmed)

    def test_contract_examples(self):
        """Every agreed example must come out exactly as written."""
        for example in json.loads(EXAMPLES.read_text(encoding="utf-8")):
            form = example["form"]
            with self.subTest(example["user"], status=form["status"]):
                self.path.unlink(missing_ok=True)
                self.prepare(form)
                self.assertEqual(handle(form["intent"], form["entities"], NOW, self.path,
                                        example.get("confirmed", False)), form)

    def prepare(self, form):
        """Save whatever the example expects to be there already."""
        intent, wanted = form["intent"], form["entities"]
        add = {"alarm": "alarm_set", "calendar": "calendar_set",
               "lists": "lists_createoradd"}[intent.split("_")[0]]
        for row in form["results"]:
            self.do(add, **({**wanted, **row} if add == "lists_createoradd" else row))
        if intent.endswith("remove") and form["status"] in ("success", "needs_confirmation"):
            self.do(add, **wanted)
        if form["status"] == "error":
            self.break_storage()

    def break_storage(self):
        self.path.write_text("broken", encoding="utf-8")
        logging.disable()
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_accepts_the_entity_models_output(self):
        form = handle("alarm_set", [{"type": "time", "value": "nine pm"}], NOW, self.path)
        self.assertEqual(form["entities"], {"time": ["9:00 PM"]})

    def test_alarms(self):
        self.assertEqual(self.do("alarm_set", time="nine am")["entities"]["date"], ["tomorrow"])
        self.assertEqual(self.do("alarm_set", time="nine am", date="today")["missing"], ["time"])
        self.assertEqual(self.do("alarm_set", time="in two hours")["missing"], ["time"])
        self.do("alarm_set", time="six am", date="monday")  # it is monday, 2 PM
        self.assertEqual(self.do("alarm_query")["results"], [
            {"date": "December 29", "time": "9:00 AM"}, {"date": "January 4", "time": "6:00 AM"}])
        later = datetime(2027, 2, 1)
        self.assertEqual(self.do("alarm_query", now=later)["status"], "not_found")

    def test_calendar_set_needs_one_exact_day(self):
        for words in ("next week", "yesterday", "memorial day"):
            with self.subTest(words):
                form = self.do("calendar_set", event_name="trip", date=words, time="three pm")
                self.assertEqual((form["status"], form["missing"]), ("missing_info", ["date"]))
                self.assertEqual(form["entities"]["time"], ["3:00 PM"])

    def test_two_dates_ask_again(self):
        self.do("calendar_set", event_name="trip", date="friday")
        for intent in ("calendar_set", "calendar_query", "calendar_remove"):
            with self.subTest(intent):
                form = self.do(intent, event_name="trip", date=["friday", "next week"])
                self.assertEqual((form["status"], form["missing"]), ("missing_info", ["date"]))
        self.assertEqual(len(storage.load(self.path)["events"]), 1)

    def test_repeating_is_not_promised(self):
        form = self.do("calendar_set", event_name="class", date="every friday",
                       general_frequency="weekly")
        self.assertEqual(form["entities"], {"event_name": ["class"], "date": ["friday"]})

    def test_calendar_query(self):
        self.do("calendar_set", event_name="party", date="tomorrow", time="eight pm")
        self.do("calendar_set", event_name="meeting", person="adam", date="tomorrow", time="ten am")
        self.do("calendar_set", event_name="lunch", date="friday", time="after class")
        names = lambda **e: [r["event_name"] for r in self.do("calendar_query", **e)["results"]]
        self.assertEqual(names(), ["meeting", "party", "lunch"])
        self.assertEqual(names(date="tomorrow"), ["meeting", "party"])
        self.assertEqual(names(event_name="meetings"), ["meeting"])
        self.assertEqual(names(person="sara"), [])
        self.assertEqual(self.do("calendar_query", date="this week", person="adam")["results"][0]["date"],
                         "December 29")

    def test_remove_never_guesses(self):
        self.do("calendar_set", event_name="meeting", date="friday", time="ten am")
        for entities in ({}, {"time": "five pm"}, {"event_name": "party"},
                         {"event_name": "meeting", "time": "after lunch"},
                         {"event_name": "meeting", "time": "five pm"},
                         {"event_name": "meeting", "date": "memorial day"},
                         {"event_name": "meeting", "date": "tomorrow"}):
            with self.subTest(entities):
                self.assertNotEqual(self.do("calendar_remove", **entities)["status"], "success")
        self.assertEqual(self.do("calendar_remove", event_name="meeting")["status"], "success")
        self.assertEqual(self.do("calendar_query")["status"], "not_found")

    def test_lists(self):
        self.do("lists_createoradd", list_name="to-do", item_name=["wash the car", "eggs"])
        self.do("lists_createoradd", list_name="to do", item_name="eggs")  # already there
        self.do("lists_createoradd", list_name="to do")  # must not empty the list
        self.assertEqual(self.do("lists_query", list_name="to do")["results"],
                         [{"item_name": "wash the car"}, {"item_name": "eggs"}])
        self.assertEqual(self.do("lists_query", item_name="egg")["results"],
                         [{"list_name": "to do", "item_name": "eggs"}])
        form = self.do("lists_remove", list_name="to do", item_name=["eggs", "milk"])
        self.assertEqual(form["entities"]["item_name"], ["eggs"])  # only what was removed
        self.assertEqual(storage.load(self.path)["lists"], {"to do": ["wash the car"]})

        self.assertEqual(self.do("lists_remove", list_name="to do")["status"], "needs_confirmation")
        self.assertEqual(storage.load(self.path)["lists"], {"to do": ["wash the car"]})
        self.assertEqual(self.do("lists_remove", list_name="to do", confirmed=True)["status"], "success")
        self.assertEqual(storage.load(self.path)["lists"], {})
        self.assertEqual(self.do("lists_remove", list_name="to do")["status"], "not_found")

    def test_broken_storage_is_not_overwritten(self):
        self.break_storage()
        self.assertEqual(self.do("alarm_set", time="nine pm")["status"], "error")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "broken")


if __name__ == "__main__":
    unittest.main()
