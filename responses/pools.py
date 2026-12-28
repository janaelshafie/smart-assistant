"""The values we fill the dataset with. Each one is used in only one split, so the
test set shows whether T5 copies words it never saw in training."""

def _list(text):
    return [value.strip() for value in text.split("|")]


MEALS = ["breakfast", "lunch", "dinner"]

EVENTS = _list("""meeting|dentist appointment|doctor appointment|job interview|birthday party|
soccer game|piano lesson|team lunch|project review|math exam|physics lecture|study session|
haircut|yoga class|gym session|book club|movie night|flight|train ride|parent teacher conference|
wedding|graduation ceremony|concert|art class|cooking class|swimming lesson|chess tournament|
football match|basketball practice|group presentation|thesis defense|lab session|office hour|
conference call|budget review|client call|staff meeting|sales meeting|board meeting|workshop|
training session|charity run|family dinner|picnic|camping trip|road trip|museum visit|
theater show|dance recital|choir practice|band rehearsal|eye exam|blood test|vet appointment|
car inspection|oil change|house viewing|garage sale|baby shower|engagement party|farewell party|
game night|science fair|career fair|open day|orientation|tutoring session|driving test|
language exam|photo shoot|spa day|hiking trip|beach day|video call|performance review|
hackathon|webinar|seminar|debate|poetry reading|cheese tasting|karate class|tennis match""")

TASKS = _list("""call the babysitter|pay the rent|pick up the kids|water the plants|submit the report|
send the invoice|walk the dog|buy a gift|renew my passport|clean the garage|return the books|
book a hotel|charge the camera|wash the car|feed the cat|email the professor|print the tickets|
pack my suitcase|study for the final|back up my laptop|order new glasses|fix the bike|
visit grandma|take out the trash""")

# Many names on purpose: with only 30, T5 memorised them instead of copying.
PEOPLE = _list("""adam|sara|omar|laila|john|emma|michael|olivia|youssef|nour|david|sophia|karim|mona|daniel|
hana|james|mariam|lucas|amira|robert|julia|tarek|salma|peter|anna|hassan|dina|kevin|grace|
ali|farah|thomas|chloe|ibrahim|yasmin|mark|nina|sam|rania|victor|zeina|paul|lina|ahmed|
mohamed|mahmoud|mostafa|khaled|amr|sherif|hossam|walid|ramy|sameh|fady|hady|ziad|yehia|seif|
marwan|bassel|nader|wael|ashraf|gamal|samir|adel|magdy|hesham|tamer|ayman|osama|bilal|hamza|
anas|zaid|rashid|faisal|khalil|jamal|yara|malak|jana|habiba|menna|aya|esraa|heba|nada|noha|
reem|rana|ghada|maha|amal|iman|doaa|shaimaa|nesma|radwa|passant|farida|nadine|jude|layan|
shahd|sondos|hoda|samira|latifa|zahra|huda|leila|nadia|william|henry|oliver|jack|noah|liam|
ethan|mason|logan|jacob|aiden|owen|dylan|caleb|nathan|isaac|connor|hunter|tyler|jordan|
austin|brandon|justin|ryan|eric|brian|scott|jeff|greg|steve|tony|frank|carl|walter|harold|
george|edward|charles|andrew|matthew|joshua|christopher|patrick|sean|simon|martin|oscar|
felix|hugo|leo|max|theo|jasper|miles|elliot|charlotte|amelia|ava|isabella|mia|harper|evelyn|
abigail|emily|ella|scarlett|madison|lily|zoe|hannah|natalie|leah|audrey|claire|lucy|stella|
violet|hazel|ruby|alice|clara|eleanor|margaret|helen|susan|karen|linda|barbara|patricia|
jennifer|jessica|ashley|amanda|melissa|rebecca|laura|rachel|megan|nicole|katherine|diana|
monica|veronica|gloria|teresa|rosa|carmen|elena|sofia|camila|valentina|lucia|marta|ingrid|
astrid|freya|bianca|carlos|diego|javier|miguel|pablo|rafael|sergio|mateo|andres|luis|
giovanni|marco|luca|pierre|jean|antoine|klaus|dieter|stefan|lars|sven|bjorn|ivan|dmitri|
sergei|boris|olga|natasha|irina|svetlana|katya|wei|ming|jing|yuki|kenji|hiroshi|sakura|
haruto|priya|arjun|rahul|anjali|deepak|sanjay|kavita|ravi|neha|vikram|aisha|kwame|chidi|
amara|zuri|thabo|ngozi|mike stein|john smith|sara ahmed|omar hassan|emily clark|david lee|
maria garcia|adam khalil|nour adel|laura king|tom baker|lina farouk|james wilson|
hana mostafa|peter novak|yara samir|doctor brown|professor ali|mister jones|doctor salem|
coach miller|professor green|aunt mary|uncle joe""")

RELATIONS = _list("mom|dad|sister|brother|boss|wife|husband|uncle|aunt|cousin|roommate|manager|friend|son")

PLACES = _list("""starbucks|central park|city hall|room twelve|main street|union station|riverside cafe|
lincoln school|oak hospital|sunset mall|harbor hotel|green lake|the library|the office|the gym|
the stadium|the airport|the cinema""")

ITEMS = _list("""milk|eggs|bread|butter|cheese|apples|bananas|oranges|tomatoes|onions|rice|pasta|
chicken|yogurt|coffee|tea|sugar|flour|olive oil|cereal|shampoo|toothpaste|paper towels|
dish soap|light bulbs|batteries|dog food|cat litter|notebooks|pencils|printer paper|sunscreen|
headphones|phone charger|running shoes|winter coat|umbrella|sleeping bag|water bottle|
birthday candles|wrapping paper|ice cream|frozen peas|red peppers|garlic|lemons|chocolate|
orange juice|salad|peanut butter|honey|napkins|garbage bags|laundry detergent|vitamins|
wash the car|call the bank|mow the lawn|finish the essay|clean the kitchen|do the laundry|
fix the sink|return the package|book the flights|read chapter five""")

LISTS = _list("""shopping|grocery|to do|packing|chores|wish|birthday|party|work|school|travel|movie|
reading|gift|homework|hardware store|christmas|vacation|cleaning|recipe|workout|camping|
wedding guest|bucket|pharmacy|music|office supplies|garden|moving|project""")


def split(pool, shuffle, train_text=""):
    """Return {'train': 70%, 'dev': 15%, 'test': 15%} of a pool, without overlap.

    Values that appear in train_text always go to train.
    """
    values = list(pool)
    assert len(values) == len(set(values)), "The same value is listed twice"
    shuffle(values)
    values.sort(key=lambda value: f'"{value}"' in train_text)  # those go last, into train
    part = max(2, round(len(values) * 0.15))
    return {"test": values[:part], "dev": values[part:2 * part], "train": values[2 * part:]}
