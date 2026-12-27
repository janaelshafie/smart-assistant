# Data Issues and Limitations

Dataset: MASSIVE (en-US), filtered to 8 intents and 3,600 sentences
(train 2,539 / dev 442 / test 619).

Based on counts and sampled sentences, not a full manual review.

## Issues to fix

### 1. List items have no label
- **Example:** `remove grocery shopping from my [list_name : to do] list`
- **Effect:** the assistant knows which list, but not which item.
- **Affects:** `lists_createoradd`, `lists_remove` and some `lists_query`.
- **Fix:** added an `item_name` label in train, dev and test, and to `entities/preprocess.py`.
  Missing or inconsistent list names were corrected too. See `data/DATA_CHANGES.md`.
- **Status:** labelled on 2026-12-27; still needs a team review and retraining

### 2. No digits in the data
- **Finding:** no sentence in train, dev or test contains a digit.
  Times are written as words (`nine am`).
- **Effect:** the test score says nothing about inputs like `7:30`.
- **Observed:** informal tests by Person 2 suggest the model does recognise numbers.
- **Proposed fix:** label 30-50 sentences with digits and report F1 separately.
- **Status:** open

### 3. No out-of-scope examples
- **Example:** "tell me a joke" would be forced into one of the 8 intents.
- **Proposed fix:** add an `out_of_scope` intent or reject low-confidence predictions.
- **Status:** open

### 4. "p.m." is handled differently in training and prediction
- **Finding:** training text has `p. m.`, but `entities/predict.py` removes
  dots before a space or at the end, giving `p m` or `p.m`.
- **Effect:** not measured yet; may cause errors on times.
- **Proposed fix:** test such sentences and make the cleaning match the training text.
- **Status:** open

## Known limitations

### 5. Unbalanced intents (train)
| Intent | Examples |
|---|---|
| calendar_set | 810 |
| calendar_query | 566 |
| calendar_remove | 312 |
| lists_query | 198 |
| alarm_set | 182 |
| lists_createoradd | 177 |
| lists_remove | 164 |
| alarm_query | 130 |

Macro F1 should be reported alongside accuracy. Class weights are an option.

### 6. Some questionable labels
- **Example:** in "current events for the day", `day` is labelled as a time.

### 7. Rare entity types are ignored
- Types outside the 11 chosen ones, such as `alarm_type`, are treated as "no entity"
  because they have few examples.

## Not a problem
- Sentences without entities ("please list active alarms") are kept on purpose
  as negative examples, so the model learns not to invent entities.
- Duplicates are rare (checked 2026-12-28): 4 of 619 test sentences and 1 of 442 dev
  sentences also appear in train. This is too few to change the scores noticeably.

Limits of the assistant itself are in [limitations.md](limitations.md).