# Response Form (version 1)

The action handler (`actions/`, Person 2) fills in this form.
The response model (`responses/`, Person 3) turns it into a sentence.

```json
{
  "intent": "calendar_query",
  "status": "success",
  "entities": {"date": ["tomorrow"]},
  "missing": [],
  "results": [
    {"event_name": "meeting", "person": "adam", "date": "tomorrow", "time": "3:00 PM"}
  ]
}
```

All five fields are always present. Empty ones are `{}` or `[]`.
More examples: [response_form_examples.json](response_form_examples.json).

## Fields

| Field | Meaning |
|---|---|
| `intent` | One of the 8 names in `intent/labels.py` |
| `status` | What happened (see below) |
| `entities` | Details the user said. Keys come from `ENTITY_TYPES` in `entities/preprocess.py`. Each value is **always a list**, even with one entry |
| `missing` | Details we still need from the user |
| `results` | What was found in storage. Each value is plain text, not a list |

## Statuses

| Status | When | `missing` | `results` |
|---|---|---|---|
| `success` | The action worked | empty | filled for queries, otherwise empty |
| `not_found` | Nothing matched, or the list is empty | empty | empty |
| `missing_info` | A required detail was not given | the missing details | empty |
| `ambiguous_time` | AM or PM is unclear ("nine") | `["time"]` | empty |
| `multiple_matches` | More than one thing could be removed | empty | the matches |
| `error` | Something else went wrong | empty | empty |

## Required details

| Intent | Required |
|---|---|
| `alarm_set` | `time` |
| `calendar_set` | `event_name`, `date` |
| `calendar_remove` | `event_name` or `date` (if both are absent, ask for `event_name`) |
| `lists_createoradd`, `lists_remove` | `list_name` |
| `alarm_query`, `calendar_query`, `lists_query` | nothing |

## Rules

- **Times** are written `9:00 AM`. The action handler converts them. If it cannot
  ("two hours from now"), it keeps the user's words. For `ambiguous_time` it also keeps
  the user's words (`nine`).
- **Dates** keep the user's words (`tomorrow`). If the user gave no date, results use
  a form like `March 5`. Real dates stay inside the action handler's storage.
- **`lists_createoradd`**: with `item_name` it adds the item; without it, it creates the list.
- **`lists_remove`**: with `item_name` it removes the item; without it, it deletes the list.
- **`lists_query`**: results hold `item_name` for one list's contents, or `list_name`
  when the user asks which lists exist.
- Any change to this form must be agreed by Persons 2 and 3, because the response
  dataset depends on it.
