# Known Limitations

What the Smart Assistant cannot do yet, or does imperfectly, as of 2026-12-28.
Problems in the dataset itself are in [data_issues.md](data_issues.md), and changes made
to it are in [DATA_CHANGES.md](../data/DATA_CHANGES.md).

The action handler points were confirmed by running the code.

## Most important

1. **The full pipeline has not been tested.** The handler was tested with the dataset's
   correct labels, not with predictions from the models. Mistakes by the intent and entity
   models will carry through to the final response.
2. **Follow-up questions were not tested with the intent and entity models.** `dialogue/` works
   with the handler and T5, but its new requests were entered by hand.

## Understanding the request

- **Only 8 intents.** Anything else, such as "tell me a joke", is forced into one of them
  (data issue 3).
- **English only**, trained on short, lowercase requests.
- **Numbers written as digits are not measured.** The data has none, so the test score says
  nothing about inputs like `7:30` (data issue 2). The handler itself accepts both styles.
- **The `item_name` score will be a rough estimate**, with only 24 labelled items in the
  test set. The labels were made by an AI assistant and still need a team review.

## Action handler

### Times and dates
Share of the labelled phrases in the full dataset (train, dev and test) that it understands:

| Type | Understood | Share |
|---|---|---|
| Dates | 1,127 of 1,306 | 86% |
| Times | 534 of 746 | 72% |

"Understood" includes times such as "nine", where it still has to ask for AM or PM.

- **Not understood:** "in two hours", "eight hundred am", "quarter past six", "between three
  and four", "in three days", "the fifteenth", "friday next week", "memorial day", and dates
  with a year. Alarms ask for the time again. Events keep the user's words for a time, but ask
  again for a date.
- **"Next friday" means the same as "friday"**, the first one coming up. Some people mean
  the friday of the following week.
- **Weeks start on monday, and the weekend is saturday and sunday.**

### Alarms and calendar
- **Alarms do not ring.** They are only saved. Ringing would be the app's job.
- **There is no way to delete an alarm.** The 8 intents do not include one.
- **Repeating is not supported.** "Every friday" is saved once, for the next friday.
- **One time per request.** "Set alarms for six am and seven am" saves only the first.
- **One date per request.** If there are several, it asks for the date again.
- **Calendar questions ignore the time.** "What do I have at 3 PM tomorrow?" lists
  everything tomorrow.
- **"Cancel all my meetings" asks which one**, because the word "all" is not an entity and
  never reaches the handler.
- **The same event can be saved twice**, and overlapping events give no warning.

### Lists
- **"What's on my list?" returns the names of the lists**, not the items, because no list
  was named.
- **One list per request.**

### Storage
- **One user only.** Everything is in one JSON file on one computer, without encryption.
- **Old alarms and events are never cleaned up.**

## Dialogue

- **It only remembers its last question.** "Move it to friday" after an alarm is set will not work.
- **Answers are read with simple rules, not a model.** An answer that starts like a request
  ("show and tell") is treated as a new request, and an unusual request may be taken as an answer.
- **"No, I meant friday" is not understood.** After a question, "no" on its own drops the request.
- **The question is lost when the app closes.**

## Fixed

- **Confirming a list deletion was only half built** (fixed 2026-12-28). `dialogue/` now handles
  the user's "yes".

- **A missed item could delete a whole list** (fixed 2026-12-28). If the entity model missed
  `milk` in "remove milk from my shopping list", the list was deleted. The handler now
  returns `needs_confirmation` first.
- **Two date labels could give the wrong day** (fixed 2026-12-28). "Friday" and "next week"
  labelled separately used to mean this friday. The handler now asks for the date again.

## Response generation

Fine-tuned `t5-small`, measured on 400 unseen synthetic test examples:

| Score | Result |
|---|---|
| All facts correct | 99% (396 of 400) |
| No invented times or names | 100% |
| ROUGE-L | 0.877 |

The scores are in [response_results.json](response_results.json), and every reply is in
[response_predictions.csv](response_predictions.csv).

- **Events phrased as actions are its weak spot.** Of the 34 test replies that should quote an
  event such as "visit grandma", 16 did not quote it correctly. Most are only awkward
  ("I cancelled your visit grandma"), but 3 of the 4 factual mistakes are of this kind.
- **The fourth mistake left out an item.** Asked about ice cream and running shoes, it did not
  say that the running shoes were missing from the list.
- **One reply is broken.** With no lists saved, "what lists do I have?" gets "There are no lists on
  your." We found this by trying conversations by hand.
- **The fact check is limited.** It does not judge whether a reply sounds natural, and it looks for
  invented times and names only, so "return grandma" counted as missing, not as invented.
- **The first version memorised names.** It got 88.2% of the dev facts right, often replacing new names
  with "Ibrahim". Capitalised input and more training names fixed this (see
  [DATA_CHANGES.md](../data/DATA_CHANGES.md)). The dev set changed too, so the scores are not
  an exact comparison.
- **The training replies come from templates**, because MASSIVE has no replies. T5 learns to
  imitate them, so its replies will not be more varied than the templates.
- **The templates alone could already answer every form.** They are a fair baseline to compare T5 with.
- **Long lists are not covered.** The dataset has at most 4 events or alarms, and 5 list items, per reply.
- **The test set is synthetic too.** Forms from real conversations should also be tried by hand.
