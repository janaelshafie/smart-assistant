"""Step 3: the function your teammates call.

Try it:  python -m entities.predict "schedule a meeting with adam tomorrow"
"""
import json
import re
import sys
from functools import lru_cache

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

from entities.train import MODEL_DIR


@lru_cache(maxsize=1)
def _load():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModelForTokenClassification.from_pretrained(MODEL_DIR).eval()
    return tokenizer, model


def group_entities(words, tags):
    """Merge B-/I- tags into [{'type': ..., 'value': ...}]."""
    entities, current = [], None
    for word, tag in zip(words, tags):
        if tag == "O":
            current = None
            continue
        prefix, kind = tag.split("-", 1)
        if prefix == "I" and current and current["type"] == kind:
            current["value"] += " " + word
        else:  # B-, or a stray I- that we treat as a new entity
            current = {"type": kind, "value": word}
            entities.append(current)
    return entities


def extract_entities(text):
    # Training text is lowercase with no sentence punctuation, so match that.
    cleaned = re.sub(r"[?!,\"]|\.(?=\s|$)", " ", text.lower())
    words = cleaned.split()
    if not words:
        return []

    tokenizer, model = _load()
    encoding = tokenizer(words, is_split_into_words=True, truncation=True,
                         max_length=64, return_tensors="pt")
    with torch.no_grad():
        guesses = model(**encoding).logits.argmax(-1)[0].tolist()

    tags = ["O"] * len(words)
    seen = set()
    for word_id, guess in zip(encoding.word_ids(), guesses):
        if word_id is not None and word_id not in seen:
            tags[word_id] = model.config.id2label[guess]
            seen.add(word_id)
    return group_entities(words, tags)


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or "set an alarm for seven am tomorrow"
    print(json.dumps({"text": text, "entities": extract_entities(text)}, indent=2))
