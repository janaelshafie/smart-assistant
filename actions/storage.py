"""Keeps alarms, events and lists in a JSON file, so they survive a restart."""
import json
import os
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "storage.json"


def load(path=DEFAULT_PATH):
    """alarms and events are lists of entries; lists is {list name: [items]}."""
    path = Path(path)
    if not path.exists():
        return {"alarms": [], "events": [], "lists": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save(data, path=DEFAULT_PATH):
    path = Path(path)
    # Write to a second file first, so a crash cannot leave half a file behind.
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)
