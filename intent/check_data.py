import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from intent.labels import label2id

data_path = ROOT / "data" / "processed" / "train.jsonl"

with data_path.open(encoding="utf-8") as file:
    records = [json.loads(line) for line in file if line.strip()]

for record in records:
    assert record["intent"] in label2id, (
        f"Unknown intent: {record['intent']}"
    )
    assert record["utt"].strip(), "Found an empty sentence"

print(f"Loaded {len(records)} training examples.")

for record in records[:5]:
    print(f"\nText: {record['utt']}")
    print(f"Intent: {record['intent']}")
    print(f"Label ID: {label2id[record['intent']]}")