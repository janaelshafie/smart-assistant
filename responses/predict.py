"""The function the app calls.

Try it:  python -m responses.predict
"""
from functools import lru_cache

from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from responses.preprocess import form_to_text
from responses.train import MODEL_DIR, write_replies


@lru_cache(maxsize=1)
def _load():
    return AutoModelForSeq2SeqLM.from_pretrained(MODEL_DIR), AutoTokenizer.from_pretrained(MODEL_DIR)


def generate_response(form):
    """form is what actions.handler.handle returns."""
    model, tokenizer = _load()
    return write_replies(model, tokenizer, [form_to_text(form)], "cpu")[0]


if __name__ == "__main__":
    print(generate_response({
        "intent": "alarm_set", "status": "success", "missing": [], "results": [],
        "entities": {"time": ["9:00 AM"], "date": ["friday"]}}))
