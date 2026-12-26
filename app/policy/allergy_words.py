"""Which of the seven allergens a person says they can't have: "a snack, no peanuts".

Our code reads this before any AI does, so the same message never gets a dish with peanuts. It
only finds allergies to add. When a sentence is not clear, it rather finds one too many: a wrong
one is removed with a tap on the cart page, but a missed one can hurt the person.

In Hinglish the word comes first: "peanut nahi khata". When we can't tell which allergen is meant,
unclear_allergy() says so, and then Genie asks before it shows any dish.
"""

import re
from functools import lru_cache

from app.policy.food_rules import MEANINGS, exact_meaning, is_typo, meaning_of
from app.policy.hinglish import read_language, same_spelling

NOT_EATEN = "nahi khata"  # "I don't eat it"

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
    # Hinglish: "peanut khane se khujli hoti hai", "doodh suit nahi karta", "nuts mana hai"
    (
        r"\b(?:khane |peene |lene )?se (?:(?:mujhe|bahut|thodi|koi|meri|mera|badi) )*"
        r"(?:khujli|ulti|problem|dikkat|pareshani|taklif|takleef|reaction|rash|dane|daane|sujan"
        r"|tabiyat|pet dard|saans)\b",
        "se allergy",
    ),
    (
        r"\b(?:suit|hazam|digest|bardasht|pachta|pachti) nahi(?: (?:karta|karti|hota|hoti))?\b",
        NOT_EATEN,
    ),
    (r"\b(?:nahi (?:pachta|pachti|hazam|suit))\b", NOT_EATEN),
    (r"\bmana (?:hai|kiya|h)\b|\bavoid kar\w*|\bparhez\b", NOT_EATEN),
    (r"\bke alawa (?=kuch|koi|sab)|\bchhod ?kar\b|\bchhod ke\b", "ke bina "),
    (r"\bdry ?fruits?\b", "badam"),
    (r"\bse ban[aie]\b", "wali"),
    (r"\bse (?:bacha\w*|door)\b", "se allergy"),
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
NA_VERBS = {"ho", "dal", "daal", "dalo", "dalna", "daalna", "dena", "khata", "khati", "khate"}

JOINERS = {",", "/", "&", "+", "and", "or", "nor", "aur", "ya"}
IN_A_LIST = {"any", "all", "to", "also", "other", "even"}
AFTER_FOOD = {"product", "products", "oil", "sauce", "powder", "flour", "items", "stuff"}
# "No onion or peanuts": food that we can't check may stand in the list too.
OTHER_FOOD = set("onion onions garlic mushroom mushrooms sesame mustard coconut corn sugar".split())
OTHER_FOOD |= set("tomato tomatoes potato potatoes fish chicken mutton meat rice".split())
# "No peanuts, paneer please": the second one is what they want.
IS_WANTED = {"please", "pls", "is", "are", "instead", "chahiye", "do", "de", "ok", "okay"}

# Hinglish. The small words between the food and "nahi": "peanut wali koi cheez main nahi khata"
HINDI_SMALL = set("bilkul product products bhi ko ka ki ke k wala wali wale cheez cheezein".split())
HINDI_SMALL |= set(
    "kuch koi khana khane dish dishes item items main hum mein me mujhe hamein".split()
)
HINDI_SMALL |= set("kabhi to toh hua hui hue mummy papa log hi".split())
# Between "peanut se" and "allergy"
BEFORE_SE = {"se", "ki", "ka", "ke", "ko", "product", "products", "koi", "bahut", "severe", "mujhe"}
BEFORE_SE |= {
    "bhi",
    "thodi",
    "badi",
    "strong",
    "hai",
    "wali",
    "wale",
    "cheezon",
    "cheezein",
    "sakht",
}
IS = {"hai", "h", "he", "hain"}
EATS = {"khata", "khati", "khate", "kha", "khaunga", "khaungi", "peeta", "peeti", "leta", "leti"}
AFTER_MAT = {
    "dena",
    "dalna",
    "dalo",
    "do",
    "daalna",
    "daalo",
    "khilana",
    "bhejna",
    "rakhna",
}
WHO = {"main", "hum", "mujhe", "hamein", "koi", "bhi", "wo", "woh", "dost", "wife"}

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
    has_allergy = any(
        is_allergy(word) and not is_denied(words, place) for place, word in enumerate(words)
    )
    for place, word in enumerate(words):
        after = words[place + 1 : place + 2]
        if is_allergy(word):
            found |= around_allergy(words, place)
        elif has_allergy and word == "se" and after[0] in IS | {"bhi", END}:
            # "Peanut se allergy hai, aur doodh se bhi"
            found |= read_back(words, place - 1, HINDI_SMALL)
        elif word in NO:
            found |= read_list(words, place + 1, SMALL)
        elif word in WITHOUT:
            found |= read_list(words, place + 1, SMALL | {"the", "a", "eating"})
            if word == "bina":
                found |= read_back(words, place - 1, {"ke", "k", "wala", "wali"})
        elif word in NOT:
            found |= read_list(words, place + 1, SMALL | VERBS)
        elif word == "free":
            found |= read_back(words, place - 1, set())
            if after == ["from"] or after == ["of"]:
                found |= read_list(words, place + 2, SMALL)
        elif word in NAHI and after[0] in IS:
            # "Jisme peanut nahi hai" is a wish. "Isme peanut nahi hai?" is a question.
            if {"jisme", "jinme"} & set(clause_before(words, place)):
                found |= read_back(words, place - 1, HINDI_SMALL)
        elif word in NAHI or (word == "na" and NA_VERBS & set(after)):
            found |= read_back(words, place - 1, HINDI_SMALL)
            if after[0] in EATS | AFTER_MAT:
                found |= read_after_verb(words, place + 2)
        elif word == "na" and words.count("na") > 1:
            found |= read_list(words, place + 1, SMALL)  # "na doodh, na anda"
    return sorted(found)


def clause_before(words: list[str], place: int) -> list[str]:
    start = place
    while words[start - 1] not in (END, ","):
        start -= 1
    return words[start:place]


def read_after_verb(words: list[str], place: int) -> set[str]:
    """ "Nahi khata main peanut". Only when nothing follows: in "chicken nahi khata paneer khata
    hoon", the paneer is what they eat."""
    place += words[place] in {"hoon", "hu", "hun", "hain", "hai"}
    end = words.index(END, place)
    if any(word in EATS | IS_WANTED or word in WITH_WISH for word in words[place:end]):
        return set()
    return read_list(words, place, SMALL | WHO)


WITH_WISH = {"chalega", "chalegi", "kuch", "dikhao", "mangwa", "mangao", "bhej"}


# "Mujhe xyz se allergy hai": which of the seven is that?

# They name nothing: "kisi cheez se allergy hai"
NO_NAME = set(
    "kuch kisi koi cheez cheezein cheezon khane khana food bahut kai mujhe meri mera".split()
)
NO_NAME |= set(
    "mere hai h main hum ek is us in un iss uss yeh ye woh wo aur bhi inse isse usse".split()
)
NO_NAME |= {
    "severe",
    "strong",
    "badi",
    "thodi",
    "ko",
    "se",
    "ki",
    "ka",
    "ke",
    "wali",
    "hamein",
    "beti",
}
NO_NAME |= {"beta", "wife", "husband", "mummy", "papa", "bacche", "bachche", "dost", "unko", "usko"}
# Food outside the seven. That is clear, but the restaurants' lists don't cover it.
NOT_IN_THE_LISTS = OTHER_FOOD | set(
    "til pyaz pyaaz lehsun lahsun adrak aloo tamatar baingan machli machhli mashroom chawal"
    " mirch mirchi haldi jeera rai sarson nariyal chana dal rajma besan masala masale dhool dust"
    " pollen dhuan gobhi matar palak nimbu kela aam seb papita strawberry chocolate coffee chai"
    " color colour ajinomoto msg honey shahad gosht maans paan imli".split()
)
ABOUT_THE_SETTING = set(
    "baare hatao hata hatana remove delete save setting settings list badal badlo change".split()
)
# A word that is nearly one of ours: "mungfalee". Food words that only look like one are no typo.
KNOWN = [word for word in MEANINGS if len(word) >= 5]
NO_SUCH_TYPO = NO_TYPO | {
    "masala",
    "batter",
    "bitter",
    "better",
    "badal",
    "wheel",
    "crepe",
    "treat",
}
TWO_MEANINGS = {"cheez", "aata"}  # "thing" or "cheese", "comes" or "flour"
NO_FOOD_BEFORE = {"wali", "aisi", "koi", "kuch", "wo", "woh", "yeh", "ye", "har", "samajh"}


def unclear_allergy(text: str, is_spoken: bool = False) -> str | None:
    """The word that we can't read as one of the seven, or "" when they named none at all.
    None: nothing is unclear. A typed message only in Hinglish, a spoken one in English too: a
    microphone can write another word than the person said."""
    unclear = unclear_in_hinglish(text)
    return misheard_allergy(text) if unclear is None and is_spoken else unclear


def unclear_in_hinglish(text: str) -> str | None:
    if read_language(text) != "hinglish":
        return None
    words = split(text)
    if ABOUT_THE_SETTING & set(words):
        return None
    for place, word in enumerate(words[:-1]):
        before, after = words[place - 1], words[place + 1]
        if is_allergy(word) and not is_denied(words, place):
            named = named_before(words, place) if before in ("se", "ki") or after in IS else []
            unknown = [
                one for one in named if not allergens_of(one) and one not in NOT_IN_THE_LISTS
            ]
            if unknown:
                return unknown[0]
            if not named and not allergies_said(text):
                return ""
        elif word in NAHI and after in EATS | AFTER_MAT | {"chahiye", END}:
            place -= 1
            while words[place] in HINDI_SMALL - TWO_MEANINGS:
                place -= 1
            has_two = words[place] in TWO_MEANINGS and after in EATS
            if (has_two and words[place - 1] not in NO_FOOD_BEFORE) or is_nearly(words[place]):
                return words[place]
        elif word in {"bina", "without"}:
            near = words[place - 2] if before in {"ke", "k"} else after
            if is_nearly(near):
                return near
    return None


# "I'm allergic to some things" names nothing.
VAGUE = set("some many certain few lot lots something things stuff it that this them those".split())
VAGUE |= {"these", "various", "different", "couple", "of"}
HAS_ONE = re.compile(r"\b(?:i am|i'm|we are|we're) allergic\b|\b(?:i|we) (?:have|got|'ve)\b")


def misheard_allergy(text: str) -> str | None:
    """ "No glooten" and "I'm allergic to zorbans", from a microphone."""
    words = split(text)
    if ABOUT_THE_SETTING & set(words):
        return None
    said = allergies_said(text)
    for place, word in enumerate(words[:-1]):
        after = words[place + 1]
        if is_allergy(word) and not is_denied(words, place):
            if after == "to" and (unknown := unknown_after(words, place + 2, bool(said))):
                return unknown if unknown not in VAGUE else ""
            if sounds_like_one(words[place - 1]):
                return words[place - 1]
            if not said and after != "to" and HAS_ONE.search(text.casefold().replace("’", "'")):
                return ""
        elif word in NO | WITHOUT | NOT:
            place += 1
            while words[place] in SMALL | VERBS | {"the"}:
                place += 1
            if sounds_like_one(words[place]):
                return words[place]
        elif word in NAHI and sounds_like_one(words[place - 1]):
            return words[place - 1]
        elif word == "know" and words[place - 1] in (END, ","):  # it sounds as "no" does
            if allergens_of(after) and not is_dish_name(words, place + 1):
                return ""
    return None


def unknown_after(words: list[str], place: int, has_known: bool) -> str | None:
    """The first word after "allergic to" that is no food we know. When an allergen is named too,
    only a word that sounds like another one."""
    while words[place] != END:
        word = words[place]
        if sounds_like_one(word):
            return word
        if allergens_of(word) or word in NOT_IN_THE_LISTS | AFTER_FOOD | JOINERS | AFTER_ALLERGY:
            place += 1
            continue
        return None if has_known or words[place - 1] == "," else word
    return None


# Everyday words that sound nearly like an allergen.
CLEAR_WORDS = set("pasta white creamy choose chose chooses whats cheat cases pairs waits".split())
CLEAR_WORDS |= set("buffer outer utter basis panic".split())


def sounds_like_one(word: str) -> bool:
    """Wider than is_nearly(): "glooten" and "pinnot". It only decides that we ask."""
    if len(word) < 5 or word in CLEAR_WORDS | NO_SUCH_TYPO | DISH_WORDS | NOT_IN_THE_LISTS:
        return False
    if allergens_of(word):
        return False
    heard = heard_as(word.removesuffix("s"))
    return any(is_typo(heard, one) or heard == one for one in HEARD_AS)


def heard_as(word: str) -> str:
    return by_sound(word.replace("ea", "i")).replace("w", "v")


def is_nearly(word: str) -> bool:
    """Nearly the name of an allergen: "mungfalee"."""
    if len(word) < 5 or word in NO_SUCH_TYPO | DISH_WORDS | OTHER_FOOD or allergens_of(word):
        return False
    word = word.removesuffix("s")
    return any(is_typo(word, known) or by_sound(word) == by_sound(known) for known in KNOWN)


def by_sound(word: str) -> str:
    """ "Mungfalee" and "mungphali" sound the same."""
    for letters, same in (("ee", "i"), ("oo", "u"), ("aa", "a"), ("ph", "f"), ("sh", "s")):
        word = word.replace(letters, same)
    return re.sub(r"(.)\1", r"\1", word)


HEARD_AS = sorted({heard_as(word) for word in KNOWN})


def named_before(words: list[str], place: int) -> list[str]:
    """What stands in front of "se allergy": ["peanut", "xyz"] in "mujhe peanut aur xyz se"."""
    place -= 1
    while words[place] in BEFORE_SE:
        place -= 1
    named: list[str] = []
    while words[place] not in (END, *NO_NAME) and words[place] not in JOINERS:
        named.append(words[place])
        place -= 1
        if words[place] not in JOINERS:
            break
        while words[place] in JOINERS:
            place -= 1
    return named[::-1]


def split(text: str) -> list[str]:
    """The words and commas in their order, with an END at both sides."""
    text = same_spelling(text.replace("’", "'")).casefold()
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
        if "but" not in rest or is_denied_after(words, place):
            return set()
        return read_list(words, place + rest.index("but") + 1, {"to", "only", "just"})
    before = read_back(words, place - 1, BEFORE_SE, True)
    if words[place - 1] in ("se", "ki"):  # "peanut aur xyz se": we ask about the xyz
        before |= {name for one in named_before(words, place) for name in allergens_of(one)}
    is_linked = words[place + 1] in AFTER_ALLERGY
    if before and (not is_linked or words[place - 1] in BEFORE_SE):
        return before  # "peanut se allergy hai": what comes after it may be what they want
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
    if is_denied_after(words, place):
        return True
    place -= 1
    while words[place] in BEFORE_ALLERGY | {"and", "or"} or allergens_of(words[place]):
        place -= 1
    return words[place] in NO_ALLERGY


def is_denied_after(words: list[str], place: int) -> bool:
    """ "Peanut se allergy nahi hai". Not "allergy hai, nahi khata"."""
    place += 1
    while words[place] in {"ab", "bhi", "bilkul", "wagera", "to", "toh", "thi", "hoti"}:
        place += 1
    return words[place] in NAHI and words[place + 1] not in EATS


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
