"""Run:  py -m unittest dialogue.test_manager"""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from actions import storage
from actions.handler import handle
from dialogue.manager import Dialogue

NOW = datetime(2026, 12, 28, 14, 0)  # a monday, 2 PM


class Conversations(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "storage.json"
        self.start()

    def start(self):
        self.request = None  # what the models would find in the next new request
        self.chat = Dialogue(lambda text: self.request, lambda form: form, self.path)

    def ask(self, intent, **entities):
        self.request = (intent, {k: v if isinstance(v, list) else [v] for k, v in entities.items()})
        return self.chat.reply("set something new", NOW)

    def say(self, text):
        self.request = None  # an answer must not reach the models
        return self.chat.reply(text, NOW)

    def add(self, **entities):
        handle("calendar_set", {k: [v] for k, v in entities.items()}, NOW, self.path)

    def saved(self, kind):
        return storage.load(self.path)[kind]

    def test_missing_time(self):
        for answer, time, day in [
            ("9 am", "9:00 AM", "2026-12-29"), ("At nine in the morning.", "9:00 AM", "2026-12-29"),
            ("make it 7:30 p.m.", "7:30 PM", "2026-12-28"), ("friday at 9 am", "9:00 AM", "2027-01-01"),
            ("tomorrow morning at 9", "9:00 AM", "2026-12-29"),
            ("tomorrow at nine in the evening", "9:00 PM", "2026-12-29"),
        ]:
            with self.subTest(answer):
                self.start()
                self.assertEqual(self.ask("alarm_set")["missing"], ["time"])
                self.assertEqual(self.say(answer)["status"], "success")
                alarm = self.saved("alarms")[-1]
                self.assertEqual((alarm["time"], alarm["date"]), (time, day))

    def test_am_or_pm(self):
        for answer, time in [("am", "9:00 AM"), ("in the evening", "9:00 PM"), ("morning please", "9:00 AM"),
                             ("9 pm", "9:00 PM"), ("nine am", "9:00 AM"), ("a.m.", "9:00 AM")]:
            with self.subTest(answer):
                self.start()
                self.assertEqual(self.ask("alarm_set", time="nine")["status"], "ambiguous_time")
                self.assertEqual(self.say(answer)["entities"]["time"], [time])
        self.start()
        self.ask("alarm_set", time="twelve")
        self.assertEqual(self.say("at night")["entities"]["time"], ["12:00 AM"])

    def test_two_questions_in_a_row(self):
        self.ask("alarm_set", date="friday")
        self.assertEqual(self.say("nine")["status"], "ambiguous_time")
        self.assertEqual(self.say("in the morning")["status"], "success")
        self.assertEqual(self.saved("alarms"), [{"date": "2027-01-01", "time": "9:00 AM"}])

    def test_unclear_answer_is_asked_again(self):
        self.ask("alarm_set")
        form = self.say("after lunch")
        self.assertEqual((form["status"], form["entities"]["time"]), ("missing_info", ["after lunch"]))
        self.assertEqual(self.say("1 pm")["status"], "success")

    def test_event_details(self):
        for answers, event in [
            (["dentist appointment", "march fifth"], {"event_name": "dentist appointment", "date": "2027-03-05"}),
            (["a meeting with adam on friday at 3 pm"],
             {"event_name": "meeting", "person": "adam", "date": "2027-01-01", "time": "3:00 PM"}),
            (["friday", "call the bank"], {"event_name": "call the bank", "date": "2027-01-01"}),
        ]:
            with self.subTest(answers):
                self.start()
                self.assertEqual(self.ask("calendar_set")["missing"], ["event_name", "date"])
                for answer in answers:
                    form = self.say(answer)
                self.assertEqual(form["status"], "success")
                self.assertEqual(self.saved("events")[-1], event)

    def test_friday_of_next_week(self):
        for first, answer in [("next week", "friday"), ("next week", "on friday"),
                              ("memorial day", "friday next week"), (["friday", "next week"], "friday")]:
            with self.subTest(answer):
                self.start()
                self.assertEqual(self.ask("calendar_set", event_name="lunch", date=first)["missing"], ["date"])
                self.assertEqual(self.say(answer)["status"], "success")
                self.assertEqual(self.saved("events")[-1]["date"], "2027-01-08")

    def test_missing_list(self):
        for answer in ("shopping", "my shopping list", "to the shopping list please", "add it to my shopping list"):
            with self.subTest(answer):
                self.start()
                self.ask("lists_createoradd", item_name="milk")
                self.assertEqual(self.say(answer)["status"], "success")
                self.assertEqual(self.saved("lists"), {"shopping": ["milk"]})

    def test_deleting_a_list_needs_a_yes(self):
        self.ask("lists_createoradd", list_name="shopping", item_name="milk")
        for answer in ("no", "never mind"):
            self.assertEqual(self.ask("lists_remove", list_name="shopping")["status"], "needs_confirmation")
            self.assertEqual(self.say(answer), "Okay, never mind.")
        self.ask("lists_remove", list_name="shopping")
        for answer in ("hmm", "no don't delete it", "okay no"):
            self.assertEqual(self.say(answer)["status"], "needs_confirmation")
        self.assertIn("shopping", self.saved("lists"))
        self.assertEqual(self.say("Yes, delete it!")["status"], "success")
        self.assertEqual(self.saved("lists"), {})

    def test_choosing_an_event(self):
        for answer, left in [("the one with adam", "sara"), ("the second one", "adam"), ("2 pm", "adam"),
                             ("the one at 10", "sara"), ("sara", "adam"), ("the last one", "adam")]:
            with self.subTest(answer):
                self.start()
                self.path.unlink(missing_ok=True)
                self.add(event_name="meeting", person="sara", date="friday", time="2 pm")
                self.add(event_name="meeting", person="adam", date="friday", time="10 am")
                self.assertEqual(self.ask("calendar_remove", date="friday")["status"], "multiple_matches")
                self.assertEqual(self.say("the meeting")["status"], "multiple_matches")
                self.assertEqual(self.say(answer)["status"], "success")
                self.assertEqual([e["person"] for e in self.saved("events")], [left])

    def test_choosing_between_events_that_differ_only_in_time(self):
        self.add(event_name="meeting", date="friday", time="2 pm")
        self.add(event_name="meeting", date="friday")
        self.ask("calendar_remove", event_name="meeting")
        self.assertEqual(self.say("the first one")["status"], "success")
        self.assertEqual([e.get("time") for e in self.saved("events")], ["2:00 PM"])

    def test_a_new_request_replaces_the_question(self):
        self.ask("alarm_set")
        self.assertEqual(self.ask("lists_query")["intent"], "lists_query")
        self.assertIsNone(self.chat.waiting)

    def test_i_am_does_not_mean_the_morning(self):
        self.ask("alarm_set", time="nine")
        self.assertNotEqual(self.say("i am not sure")["status"], "success")
        self.assertEqual(self.saved("alarms"), [])

    def test_empty_text_keeps_the_question(self):
        self.ask("alarm_set")
        self.say("  ")
        self.assertEqual(self.say("9 am")["status"], "success")


if __name__ == "__main__":
    unittest.main()
