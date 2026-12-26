intent_names = [
    "alarm_query",
    "alarm_set",
    "calendar_query",
    "calendar_remove",
    "calendar_set",
    "lists_createoradd",
    "lists_query",
    "lists_remove",
]

label2id = {name: i for i, name in enumerate(intent_names)}
id2label = {i: name for name, i in label2id.items()}