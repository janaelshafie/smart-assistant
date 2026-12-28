"""Fine-tunes T5 to turn a form into a reply.

Train:            python -m responses.train
Final test score: python -m responses.train --test   (only when you are done tuning)
Quick try:        python -m responses.train --limit 50 --epochs 1
"""
import argparse
import csv
import json
from pathlib import Path

import torch
from rouge_score.rouge_scorer import RougeScorer
from torch.utils.data import DataLoader
from transformers import (AutoModelForSeq2SeqLM, AutoTokenizer,
                          DataCollatorForSeq2Seq, set_seed)

from responses.preprocess import invented_facts, load_split, missing_facts

MODEL_DIR = Path(__file__).resolve().parent / "model"
RESULTS_DIR = Path(__file__).resolve().parents[1] / "evaluation"
# The longest input in the dataset is 167 tokens and the longest reply is 77.
MAX_INPUT, MAX_REPLY = 256, 96


def make_loader(rows, tokenizer, model, batch_size, shuffle=False):
    encoded = [dict(tokenizer(row["input"], text_target=row["target"],
                              max_length=MAX_INPUT, truncation=True)) for row in rows]
    return DataLoader(encoded, batch_size=batch_size, shuffle=shuffle,
                      collate_fn=DataCollatorForSeq2Seq(tokenizer, model=model))


@torch.no_grad()
def average_loss(model, loader, device):
    model.eval()
    return sum(model(**batch.to(device)).loss.item() for batch in loader) / len(loader)


@torch.no_grad()
def write_replies(model, tokenizer, inputs, device, batch_size=32):
    model.eval()
    replies = []
    for start in range(0, len(inputs), batch_size):
        batch = tokenizer(inputs[start:start + batch_size], padding=True, truncation=True,
                          max_length=MAX_INPUT, return_tensors="pt").to(device)
        output = model.generate(**batch, max_new_tokens=MAX_REPLY, do_sample=False)
        replies += tokenizer.batch_decode(output, skip_special_tokens=True)
    return replies


def score(rows, replies):
    """Quality (ROUGE-L) and factual consistency, plus one line per example."""
    scorer = RougeScorer(["rougeL"], use_stemmer=True)
    lines = []
    for row, reply in zip(rows, replies):
        lines.append({
            "intent": row["form"]["intent"], "status": row["form"]["status"],
            "input": row["input"], "expected": row["target"], "reply": reply,
            "rougeL": round(scorer.score(row["target"], reply)["rougeL"].fmeasure, 3),
            "missing": ", ".join(missing_facts(row["form"], reply)),
            "invented": ", ".join(invented_facts(row["form"], reply)),
        })
    total = len(lines)
    results = {
        "examples": total,
        "rougeL": round(sum(line["rougeL"] for line in lines) / total, 3),
        "nothing_missing": round(sum(not line["missing"] for line in lines) / total, 3),
        "nothing_invented": round(sum(not line["invented"] for line in lines) / total, 3),
        "facts_all_correct": round(
            sum(not line["missing"] and not line["invented"] for line in lines) / total, 3),
    }
    return results, lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="google-t5/t5-small")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--limit", type=int, help="use only this many examples, for a quick try")
    parser.add_argument("--test", action="store_true",
                        help="score the saved model on the test split")
    args = parser.parse_args()

    set_seed(42)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("Device:", device)

    if args.test:
        tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
        model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_DIR).to(device)
        rows = load_split("test")[:args.limit]
        results, lines = score(rows, write_replies(
            model, tokenizer, [row["input"] for row in rows], device))
        print(json.dumps(results, indent=2))
        (RESULTS_DIR / "response_results.json").write_text(json.dumps(results, indent=2))
        with open(RESULTS_DIR / "response_predictions.csv", "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, lines[0])
            writer.writeheader()
            writer.writerows(lines)
        return

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForSeq2SeqLM.from_pretrained(args.model).to(device)
    dev = load_split("dev")[:args.limit]
    train_loader = make_loader(load_split("train")[:args.limit], tokenizer, model,
                               args.batch_size, shuffle=True)
    dev_loader = make_loader(dev, tokenizer, model, args.batch_size)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)

    best = float("inf")
    for epoch in range(1, args.epochs + 1):
        model.train()
        total = 0.0
        for batch in train_loader:
            loss = model(**batch.to(device)).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            optimizer.zero_grad()
            total += loss.item()
        dev_loss = average_loss(model, dev_loader, device)
        print(f"epoch {epoch}: train loss {total / len(train_loader):.3f}  dev loss {dev_loss:.3f}")
        if dev_loss < best:  # keep the best epoch, judged on dev
            best = dev_loss
            model.save_pretrained(MODEL_DIR)
            tokenizer.save_pretrained(MODEL_DIR)

    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_DIR).to(device)
    results, lines = score(dev, write_replies(model, tokenizer, [r["input"] for r in dev], device))
    print("dev:", json.dumps(results, indent=2))
    print("\nSome dev replies with wrong facts:")
    for line in [x for x in lines if x["missing"] or x["invented"]][:5]:
        print(f"  {line['input']}\n    -> {line['reply']}")


if __name__ == "__main__":
    main()
