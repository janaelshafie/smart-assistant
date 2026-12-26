import json
from collections import Counter
from intent.labels import label2id, id2label

print(label2id["alarm_set"])  # 1
print(id2label[1])            # alarm_set

for filename in ["smart-assistant/data/processed/train.jsonl", "smart-assistant/data/processed/dev.jsonl", "smart-assistant/data/processed/test.jsonl"]:
    with open(filename, encoding="utf-8") as file:
        records = [json.loads(line) for line in file if line.strip()]

    counts = Counter(record["intent"] for record in records)

    print(f"\n{filename}: {len(records)} records")
    for intent, count in sorted(counts.items()):
        print(f"  {intent}: {count}")