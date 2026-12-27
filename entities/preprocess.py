"""Step 1: turn MASSIVE's annot_utt into one BIO tag per word, then per token.

Check it:  python -m entities.preprocess
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"

# Entity types we learn. The other types are very rare here and become "O".
ENTITY_TYPES = [
    "date", "time", "timeofday", "general_frequency", "event_name",
    "list_name", "item_name", "person", "relation", "place_name",
    "meal_type",
]
LABELS = ["O"] + [f"{p}-{t}" for t in ENTITY_TYPES for p in ("B", "I")]
label2id = {name: i for i, name in enumerate(LABELS)}
id2label = {i: name for name, i in label2id.items()}

SLOT = re.compile(r"\[\s*([^\[\]:]+?)\s*:\s*([^\[\]]+?)\s*\]")


def to_bio(annot_utt):
    """'wake me at [time : five am]' -> words and one tag per word."""
    words, tags, end = [], [], 0
    for match in SLOT.finditer(annot_utt):
        before = annot_utt[end:match.start()].split()
        words += before
        tags += ["O"] * len(before)

        kind, value = match.group(1), match.group(2).split()
        words += value
        if kind in ENTITY_TYPES:
            tags += [f"B-{kind}"] + [f"I-{kind}"] * (len(value) - 1)
        else:
            tags += ["O"] * len(value)
        end = match.end()

    rest = annot_utt[end:].split()
    return words + rest, tags + ["O"] * len(rest)


def load_split(split):
    """split is 'train', 'dev' or 'test'."""
    examples = []
    with open(DATA / f"{split}.jsonl", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            record = json.loads(line)
            words, tags = to_bio(record["annot_utt"])
            assert words == record["utt"].split(), f"Mismatch in id {record['id']}"
            examples.append({"id": record["id"], "words": words, "tags": tags})
    return examples


def tokenize_and_align(tokenizer, words, tags, max_length=64):
    """Label only the FIRST subword of each word.

    Special tokens and later subwords get -100, which the loss ignores.
    """
    encoding = tokenizer(words, is_split_into_words=True,
                         truncation=True, max_length=max_length)
    labels, previous = [], None
    for word_id in encoding.word_ids():
        if word_id is None or word_id == previous:
            labels.append(-100)
        else:
            labels.append(label2id[tags[word_id]])
        previous = word_id
    encoding["labels"] = labels
    return encoding


if __name__ == "__main__":
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained("distilbert-base-uncased")
    for split in ("train", "dev", "test"):
        print(f"{split}: {len(load_split(split))} examples OK")

    for example in load_split("train")[:3]:
        encoding = tokenize_and_align(tokenizer, example["words"], example["tags"])
        print()
        for token, label in zip(encoding.tokens(), encoding["labels"]):
            print(f"  {token:15} {id2label.get(label, '(ignored)')}")
