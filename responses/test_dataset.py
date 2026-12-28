"""Run:  py -m unittest responses.test_dataset"""
import re
import unittest

from actions.handler import ACTIONS
from responses.preprocess import form_to_text, invented_facts, load_split, missing_facts

SPLITS = {split: load_split(split) for split in ("train", "dev", "test")}


class Dataset(unittest.TestCase):
    def test_form_to_text(self):
        form = {"intent": "calendar_query", "status": "success", "entities": {"date": ["tomorrow"]},
                "missing": [], "results": [{"event_name": "meeting", "time": "3:00 PM"},
                                           {"event_name": "party"}]}
        self.assertEqual(form_to_text(form), "intent: calendar query | status: success | date: tomorrow"
                         " | results: event name = meeting, time = 3:00 PM ; event name = party")

    def test_names_can_be_copied_exactly(self):
        """People, places and dates are written the same way in the input and the reply."""
        for rows in SPLITS.values():
            for row in rows:
                for name in re.findall(r"(?<=[a-z,] )[A-Z][a-z]+", row["target"]):
                    self.assertIn(name, row["input"])

    def test_every_reply_has_all_the_facts(self):
        for rows in SPLITS.values():
            for row in rows:
                self.assertEqual(missing_facts(row["form"], row["target"]), [], row["target"])
                self.assertEqual(row["input"], form_to_text(row["form"]))

    def test_no_reply_invents_facts(self):
        for rows in SPLITS.values():
            for row in rows:
                self.assertEqual(invented_facts(row["form"], row["target"]), [], row["target"])

    def test_wrong_facts_are_noticed(self):
        form = {"intent": "alarm_set", "status": "success", "missing": [], "results": [],
                "entities": {"time": ["7:30 AM"], "date": ["friday"]}}
        reply = "Your alarm is set for 7:00 AM on Monday."
        self.assertEqual(missing_facts(form, reply), ["7:30 AM", "friday"])
        self.assertEqual(invented_facts(form, reply), ["7:00 AM", "Monday"])

    def test_similar_names_are_not_the_same(self):
        form = {"intent": "calendar_query", "status": "not_found", "missing": [], "results": [],
                "entities": {"person": ["sam", "lucas"]}}
        reply = "You have nothing scheduled with Samir and Luca."
        self.assertEqual(missing_facts(form, reply), ["sam", "lucas"])

    def test_splits_do_not_share_inputs(self):
        inputs = [{row["input"] for row in rows} for rows in SPLITS.values()]
        self.assertFalse(inputs[0] & inputs[1] or inputs[0] & inputs[2] or inputs[1] & inputs[2])

    def test_names_in_test_are_new(self):
        """People, events, items and lists in dev and test never appear in train."""
        def names(split):
            return {value.removesuffix("s") if kind == "event_name" else value
                    for row in SPLITS[split]
                    for kind in ("event_name", "person", "item_name", "list_name")
                    for value in row["form"]["entities"].get(kind, [])
                    + [result.get(kind) for result in row["form"]["results"] if kind in result]}
        self.assertFalse(names("train") & (names("dev") | names("test")))

    def test_every_intent_is_in_every_split(self):
        for split, rows in SPLITS.items():
            self.assertEqual({row["form"]["intent"] for row in rows}, set(ACTIONS), split)


if __name__ == "__main__":
    unittest.main()
