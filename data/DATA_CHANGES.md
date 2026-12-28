# Data Changes

A record of everything done to the dataset, newest last.

## 1. Filtering and splitting (2026-12-26, Person 1)

- **Source:** MASSIVE, `en-US`.
- Kept 8 intents: `alarm_query`, `alarm_set`, `calendar_query`, `calendar_remove`,
  `calendar_set`, `lists_createoradd`, `lists_query`, `lists_remove`.
- Result: 3,600 sentences in `processed/en-US-filtered.jsonl`, also split into
  train (2,539), dev (442) and test (619).

This entry was written afterwards from the files and git history.

## 2. List items labelled (2026-12-27)

**Why:** MASSIVE does not label the items on a list. In "add milk to my shopping list",
only `shopping` was labelled, so the assistant could not know what to add or remove.

**How:** all 793 sentences with a `lists_*` intent were read and labelled by an AI
assistant (Claude), then applied with a script. **The labels have not yet been reviewed by
a team member.**

**Result:** 183 sentences changed. Sentence text, intents, ids and splits did not change.

| Split | List sentences | Sentences changed | `item_name` labels added | Sentences with changed list names |
|---|---|---|---|---|
| train | 539 | 131 | 112 | 42 |
| dev | 112 | 25 | 21 | 7 |
| test | 142 | 27 | 24 | 8 |

Every change, before and after, is in [label_changes.csv](label_changes.csv).
The same changes were made in `en-US-filtered.jsonl`.

### Rules for `item_name`

| Rule | Example |
|---|---|
| Several items get separate labels | `add [item_name : pasta] and [item_name : milk] to the ...` |
| Tasks are labelled whole | `add [item_name : pick up kids from school] to my ...` |
| Quantities are included, leading "a" or "the" is not | `[item_name : one gallon of two percent milk]` |
| Items count even if no list is mentioned | `we need [item_name : milk]` |
| Vague words and positions are not labelled | "item", "this", "something", "item three", "the last item" |
| Broad filters are not labelled | "all food items with the prefix dry" |
| An item that had another label becomes `item_name` | `[person : ashley]` -> `[item_name : ashley]` |

The last rule changed `person`, `relation`, `event_name`, `meal_type`, `drink_type` and
`song_name` labels in a few list sentences.

### Corrections to `list_name`

- Missing names were added: `add diapers in [list_name : cosmetic] list`.
- The word "list" was moved outside the label, as in most of the original data:
  `[list_name : grocery list]` -> `[list_name : grocery] list`.
- A few incomplete or wrong labels were fixed:
  `things [list_name : to do] list` -> `[list_name : things to do] list`.

### Code change

`item_name` was added to `ENTITY_TYPES` in `entities/preprocess.py`
(10 -> 11 entity types, 21 -> 23 BIO labels).

### What this means for results

- **Entity models trained before this change must be retrained.** Their label list is different.
- **Do not compare entity scores from before and after**, because the test labels changed too.
- With only 21 dev and 24 test items, the `item_name` F1 will be a rough estimate.
- The report should state that the original MASSIVE labels were modified.
- The intent classifier is not affected.

## 3. Response dataset created (2026-12-28)

**Why:** MASSIVE has requests but no replies, so the T5 model needs a dataset of its own.

**What:** `data/responses/` holds pairs of a form and the reply we want:
train (3,000), dev (400) and test (400). Each line has:

| Field | Meaning |
|---|---|
| `input` | The form as one line of text, which is what T5 reads |
| `target` | The reply T5 should learn to write |
| `form` | The original form, used to check facts |

**How:** `py -m responses.build_dataset` invents a situation, lets the real action handler
fill in the form, and writes the reply from templates in `responses/replies.py`. The
21 agreed examples in `contracts/` are included in train. Running it again gives the same files.

**The data is synthetic.** The names, items and replies were written by an AI assistant
(Claude), not collected from people. No sentences from MASSIVE are used.

**Checks:**
- Every reply mentions every detail in its form, and no clock time that is not in it.
- No input appears in more than one split.
- Event names, people, list items and list names in dev and test never appear in train, so the
  test shows whether T5 copies new words correctly.

**Limits:**
- The wordings are the same in all splits. The test measures copying and correct facts, not
  whether T5 can handle new situations or write more varied replies than the templates.
- At most 4 events or alarms, and 5 list items, appear in one reply.
- Some combinations are unlikely in real life, such as onions on a school list.

**Changed after the first training (2026-12-28).** The first model had 88.2% of dev replies with
all facts correct, and all 5 of the mistakes it printed were wrong names ("Ibrahim" instead of
"Amira"). Train had only 30 names, all in lowercase, so T5 memorised them. Names, places and
dates now have capital letters in the input, and train has about 210 names. Scores from before
and after this change are on different dev and test sets, so compare them with care.

If the form or the templates change, rebuild the dataset and retrain T5.
