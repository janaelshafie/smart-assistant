# Response Form (version 1.2)

The action handler (`actions/`) fills in this form.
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
| `needs_confirmation` | The user asked to delete a whole list | empty | empty |
| `error` | Something else went wrong | empty | empty |

## Required details

| Intent | Required |
|---|---|
| `alarm_set` | `time` |
| `calendar_set` | `event_name` or `meal_type` ("lunch"), and `date` |
| `calendar_remove` | `event_name`, `meal_type` or `date` (if all are absent, ask for `event_name`) |
| `lists_createoradd`, `lists_remove` | `list_name` |
| `alarm_query`, `calendar_query`, `lists_query` | nothing |

## Rules

- **Times** are written `9:00 AM`. The action handler converts them. If it cannot
  ("after lunch"), it keeps the user's words. For `ambiguous_time` it also keeps
  the user's words (`nine`).
- **Alarms need a real time.** For "after lunch" or "in two hours", an alarm asks for
  the `time` again.
  If an alarm without a date falls on the next day, `date: ["tomorrow"]` is added.
- **Dates** keep the user's words (`tomorrow`). If the user gave no date, or
  gave more than one day ("this week"), results use a form like `March 5`. Real dates stay inside the action handler's storage.
- **Unclear dates** ("memorial day", or "next week" for a new event) give `missing_info`
  with `date` missing.
- **One date per request.** If the user gives several, we ask for the `date` again.
- **One time and one list per request.** If the user gives more, the first is used.
- **Repeating is not supported.** "Every friday" is saved once, so the form says `friday`,
  and `general_frequency` is left out when something is saved.
- **`lists_createoradd`**: with `item_name` it adds the item; without it, it creates the list.
- **`lists_remove`**: with `item_name` it removes the item; without it, it deletes the list,
  but only after a yes. The first call gives `needs_confirmation`. If the user agrees, `dialogue/`
  calls `handle(...)` again with the same intent and entities and `confirmed=True`.
  If only some items were on the list, `item_name` holds only the ones removed.
- **`calendar_remove`**: if several events match, the first call gives `multiple_matches`. When the
  user picks one, `dialogue/` calls `handle(...)` again with `choice` set to its position in
  `results`, counting from 0. The form then describes that event.
- **`lists_query`**: results hold `item_name` for one list's contents, or `list_name`
  when the user asks which lists exist.
- Any change to this form must be agreed by Persons 2 and 3, because the response
  dataset depends on it.
