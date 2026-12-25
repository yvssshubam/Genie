"""Which of the seven allergens a person says they can't have: "a snack, no peanuts".

Our code reads this before any AI does, so the same message never gets a dish with peanuts. It
only finds allergies to add. When a sentence is not clear, it rather finds one too many: a wrong
one is removed with a tap on the cart page, but a missed one can hurt the person.
"""

import re
from functools import lru_cache

from app.policy.food_rules import exact_meaning, is_typo, meaning_of

# Many ways to write the same thing, changed into one.
SAME = [
    ("’", "'"),
    (r"\bcan not\b", "cannot"),
    (r"\bw/o\b", "without"),
    (r"\b(?:leave|keep) out\b|\bstay away from\b", "avoid"),
    (r"\b(anything|everything) but\b", "except"),
    (r"\btree[ -]?nut", "treenut"),
    (r"\b(pea|ground)[ -]nut", r"\1nut"),
    (r"\bpeanut butter\b", "peanut"),  # it has no butter in it
    (r"\b(soy|soya|almond|cashew) milk\b", r"\1"),
    (r"\begg ?less\b", "egg free"),
    (r"\b(nut|peanut|gluten|dairy|egg|soy|lactose|milk|shellfish)free\b", r"\1 free"),
    (r"\bco?eliacs?\b", "gluten allergy"),
    (r"\banaphyla\w+", "allergic"),
    (r"\b(?:make|give)s? (?:me|him|her|us|them) (?:\w+ )?(?:sick|ill|hives|rash)\b", "allergy"),
    (r"\b(?:doesn't|doesnt|don't|dont) (?:suit|agree with) (?:me|him|her|us|them)\b", "allergy"),
    (r"\b(?:(?:is|are) not|isn't|aren't) (?:allowed|ok|okay)\b", "allergy"),
    (r"\bgets? (?:a |an )?(?:sick|ill|hives|rash|reaction) from\b", "allergic to"),
]
WORDS = re.compile(r"[^\W_]+(?:'[^\W_]+)?|[,/&+:]|[.;!?\n]")
END = "."  # also in the place of ";", "!", "?" and a new line

ALLERGY = re.compile(r"[ae]l+[ae]r[gj](?!en)\w*|intoleran\w*|sensitiv\w*|reacts?|reaction")
NO_ALLERGY = set("no not never don't dont isn't isnt doesn't doesnt remove delete drop".split())
NO_ALLERGY |= set("forget clear ignore cancel".split())
BEFORE_ALLERGY = set("have has had really longer any a an the my about known food got even".split())
AFTER_ALLERGY = set("to is are hai : any all kind kinds of every both the a an anything".split())
AFTER_ALLERGY |= set(
    "everything with containing food foods like reaction badly eating mostly".split()
)

# "No peanuts", "without any nuts", "no dish that has egg"
NO = {"no", "non", "zero", "nothing", "none"}
WITHOUT = {"without", "avoid", "avoiding", "except", "excluding", "minus", "bina"}
SMALL = set("any added kind kinds of type types food foods dish dishes item items snack".split())
SMALL |= set("snacks thing things with containing contains contain that which has have".split())
SMALL |= {"trace", "traces", "single"}
# "Don't give me anything with nuts", "can't eat egg"
NOT = set("not never cannot can't cant don't dont doesn't doesnt shouldn't mustn't".split())
VERBS = set("eat eats eating having take include includes add put use want need give show".split())
VERBS |= set("suggest offer me us him her them touch drink tolerate digest handle be do".split())
VERBS |= set("anything something in a an longer supposed allowed to".split())
# After the word, as in Hindi: "peanut nahi", "peanut na ho"
NAHI = {"nahi", "nahin", "nhi", "nai", "mat"}
NA_VERBS = {"ho", "dal", "daal", "dalo", "dalna", "daalna", "dena"}

JOINERS = {",", "/", "&", "+", "and", "or", "nor", "aur", "ya"}
IN_A_LIST = {"any", "all", "to", "also", "other", "even"}
AFTER_FOOD = {"product", "products", "oil", "sauce", "powder", "flour", "items", "stuff"}
# "No onion or peanuts": food that we can't check may stand in the list too.
OTHER_FOOD = set("onion onions garlic mushroom mushrooms sesame mustard coconut corn sugar".split())
OTHER_FOOD |= set("tomato tomatoes potato potatoes fish chicken mutton meat rice".split())
# "No peanuts, paneer please": the second one is what they want.
IS_WANTED = {"please", "pls", "is", "are", "instead", "chahiye", "do", "dedo", "ok", "okay"}

# "No butter chicken" is about a dish, and not about butter. A test compares this list with the
# names of all dishes.
DISH_WORDS = set("chicken masala biryani fried tikka chikki curry upma rice roll dosa fry".split())
DISH_WORDS |= set(
    "bhurji omelette paratha naan pakora sandwich salad soup noodles one ones".split()
)

# A typo in one of these counts everywhere. For others, "better" would be butter.
TYPED = ["peanut", "groundnut", "cashew", "almond", "walnut", "pistachio", "dairy", "lactose"]
TYPED += ["gluten", "shellfish", "shrimp", "prawn"]
NO_TYPO = {"daily", "fairy", "hairy", "drawn"}


def allergies_said(text: str) -> list[str]:
    words = split(text)
    found: set[str] = set()
    for place, word in enumerate(words):
        after = words[place + 1 : place + 2]
        if is_allergy(word):
            found |= around_allergy(words, place)
        elif word in NO:
            found |= read_list(words, place + 1, SMALL)
        elif word in WITHOUT:
            found |= read_list(words, place + 1, SMALL | {"the", "a", "eating"})
            if word == "bina":
                found |= read_back(words, place - 1, {"ke", "k"})
        elif word in NOT:
            found |= read_list(words, place + 1, SMALL | VERBS)
        elif word == "free":
            found |= read_back(words, place - 1, set())
            if after == ["from"] or after == ["of"]:
                found |= read_list(words, place + 2, SMALL)
        elif (word in NAHI and after != ["hai"]) or (word == "na" and NA_VERBS & set(after)):
            found |= read_back(words, place - 1, {"bilkul", "product", "products"})
    return sorted(found)


def split(text: str) -> list[str]:
    """The words and commas in their order, with an END at both sides."""
    text = text.casefold()
    for pattern, same in SAME:
        text = re.sub(pattern, same, text)
    words = [END if word in ".;!?\n" else word for word in WORDS.findall(text)]
    return [END, *words, END, END]


def is_allergy(word: str) -> bool:
    return bool(ALLERGY.fullmatch(word)) or any(
        is_typo(word, known) for known in ("allergic", "allergy", "allergies")
    )


@lru_cache(4096)  # a long message has the same words many times
def allergens_of(word: str) -> list[str]:
    singular = word.removesuffix("s")
    if singular == "treenut":
        return ["tree_nut"]
    if exact := exact_meaning(word):
        return exact
    if len(word) < 5 or word in NO_TYPO:
        return []
    return [name for known in TYPED if is_typo(singular, known) for name in exact_meaning(known)]


def around_allergy(words: list[str], place: int) -> set[str]:
    """ "Allergic to peanuts and milk", "a nut allergy". `place` is that of the allergy word."""
    if is_denied(words, place):
        # "Not allergic to peanuts but to soy"
        rest = words[place : words.index(END, place)]
        if "but" not in rest:
            return set()
        return read_list(words, place + rest.index("but") + 1, {"to", "only", "just"})
    before = read_back(words, place - 1, {"se", "ki", "ka", "ke", "product", "products"}, True)
    is_linked = words[place + 1] in AFTER_ALLERGY
    if before and not is_linked:
        return before
    named = before | read_list(words, place + 1, AFTER_ALLERGY, after_allergic=is_linked)
    if named or not words[place].endswith("ic"):
        return named
    # "Does it have peanuts? I'm allergic."
    after = words[place + 1 : place + 3]
    if after[0] == END or after in (["to", "it"], ["to", "them"], ["to", "that"], ["to", "those"]):
        places = [one for one in range(place) if not is_dish_name(words, one)]
        named = {name for one in places for name in allergens_of(words[one])}
    return named


def is_denied(words: list[str], place: int) -> bool:
    """ "I'm not allergic", "no nut allergy", "remove the peanut allergy"."""
    place -= 1
    while words[place] in BEFORE_ALLERGY | {"and", "or"} or allergens_of(words[place]):
        place -= 1
    return words[place] in NO_ALLERGY


def is_dish_name(words: list[str], place: int) -> bool:
    """True at "butter" in "butter chicken"."""
    while allergens_of(words[place]):
        place += 1
    return words[place] in DISH_WORDS


def read_list(
    words: list[str], place: int, small: set[str], after_allergic: bool = False
) -> set[str]:
    """The allergens in "any peanuts, milk or egg", from this place on, until the list ends.

    `small` are the words that may stand before the first one. After "allergic to", a dish name
    and any other food count as a part of the list too.
    """
    found: set[str] = set()
    joiner = ""
    while True:
        while words[place] in small:
            place += 1
        read = meaning_of if after_allergic and not joiner else allergens_of
        named: set[str] = set()
        start = place
        while words[place] not in (END, ",") and (one := read(words[place])):
            named.update(one)
            place += 1
        if named:
            if words[place] in DISH_WORDS and (joiner or not after_allergic):
                break
            if joiner == "," and words[place] in IS_WANTED:
                break
            if place == start + 1 and not words[start].endswith("s") and is_allergy(words[place]):
                break  # "no nut allergy"
            found |= named
        elif words[place] in OTHER_FOOD or (after_allergic and words[place][0].isalnum()):
            place += 1
        else:
            break
        while words[place] in AFTER_FOOD:
            place += 1
        if words[place] not in JOINERS:
            break
        while words[place] in JOINERS:
            joiner = words[place]
            place += 1
        small = IN_A_LIST
    return found


def read_back(words: list[str], place: int, small: set[str], after_comma: bool = False) -> set[str]:
    """The allergens before "free" or "allergy": "nut and dairy free". Only a comma between two
    can also be the end of something else: "a lassi, nut free"."""
    found: set[str] = set()
    while words[place] in small:
        place -= 1
    while named := allergens_of(words[place]):
        found.update(named)
        place -= 1
        if words[place] in JOINERS and (words[place] != "," or after_comma):
            after_comma = True
            place -= 1
    return found
