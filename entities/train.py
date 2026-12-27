"""Step 2: fine-tune DistilBERT for token classification.

Train:            python -m entities.train
Final test score: python -m entities.train --test   (only when you are done tuning)
"""
import argparse
from pathlib import Path

import torch
from seqeval.metrics import classification_report, f1_score
from torch.utils.data import DataLoader
from transformers import (AutoModelForTokenClassification, AutoTokenizer,
                          DataCollatorForTokenClassification, set_seed)

from entities.preprocess import (LABELS, id2label, label2id, load_split,
                                 tokenize_and_align)

MODEL_DIR = Path(__file__).resolve().parent / "model"


def make_loader(split, tokenizer, batch_size, shuffle=False):
    rows = [dict(tokenize_and_align(tokenizer, e["words"], e["tags"]))
            for e in load_split(split)]
    return DataLoader(rows, batch_size=batch_size, shuffle=shuffle,
                      collate_fn=DataCollatorForTokenClassification(tokenizer))


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    gold, predicted = [], []
    for batch in loader:
        labels = batch.pop("labels")
        logits = model(**{k: v.to(device) for k, v in batch.items()}).logits
        for guess_row, true_row in zip(logits.argmax(-1).cpu().tolist(), labels.tolist()):
            keep = [(g, t) for g, t in zip(guess_row, true_row) if t != -100]
            predicted.append([id2label[g] for g, _ in keep])
            gold.append([id2label[t] for _, t in keep])
    return gold, predicted


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="distilbert-base-uncased")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--test", action="store_true",
                        help="score the saved model on the test split")
    args = parser.parse_args()

    set_seed(42)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("Device:", device)

    if args.test:
        tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
        model = AutoModelForTokenClassification.from_pretrained(MODEL_DIR).to(device)
        gold, predicted = evaluate(
            model, make_loader("test", tokenizer, args.batch_size), device)
        print(classification_report(gold, predicted, digits=3, zero_division=0))
        return

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForTokenClassification.from_pretrained(
        args.model, num_labels=len(LABELS),
        id2label=id2label, label2id=label2id).to(device)

    train_loader = make_loader("train", tokenizer, args.batch_size, shuffle=True)
    dev_loader = make_loader("dev", tokenizer, args.batch_size)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)

    best_f1 = -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for batch in train_loader:
            loss = model(**{k: v.to(device) for k, v in batch.items()}).loss
            loss.backward()
            optimizer.step()
            optimizer.zero_grad()
            total_loss += loss.item()

        gold, predicted = evaluate(model, dev_loader, device)
        score = f1_score(gold, predicted, zero_division=0)
        print(f"epoch {epoch}: loss {total_loss / len(train_loader):.3f}  dev F1 {score:.3f}")

        if score > best_f1:  # keep the best epoch, judged on dev
            best_f1 = score
            model.save_pretrained(MODEL_DIR)
            tokenizer.save_pretrained(MODEL_DIR)

    best = AutoModelForTokenClassification.from_pretrained(MODEL_DIR).to(device)
    gold, predicted = evaluate(best, dev_loader, device)
    print(classification_report(gold, predicted, digits=3, zero_division=0))


if __name__ == "__main__":
    main()
