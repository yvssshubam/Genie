"""Number words in English and Hinglish: "teen sau", "dhai sau" and "two hundred fifty".

A microphone writes every number as words, and so do some people. The rules for prices, minutes and
quantities read digits, so they ask with_digits() first. Pure rules: no database and no AI.
A single small number ("two", "teen") stays a word: it mostly counts dishes, and "do" can also mean
"give".
"""

import re

# 1 to 10, as people write them. chat_words.py uses them for "teen kar do".
NUMBERS = {
    **{"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6},
    **{"chhah": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10},
}


def by_sound(word: str) -> str:
    """People and microphones spell the same sound in many ways: "pachaas" and "pachas". All words
    in the tables below are written in this way, also the English ones."""
    word = word.replace("aa", "a").replace("ee", "i").replace("oo", "u").replace("w", "v")
    return re.sub(r"(.)\1", r"\1", word.replace("chh", "ch"))


def by_sounds(numbers: dict) -> dict:
    return {by_sound(word): number for word, number in numbers.items()}


ENGLISH = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen"
ENGLISH += " fifteen sixteen seventeen eighteen nineteen"
ENGLISH_SMALL = by_sounds({word: number for number, word in enumerate(ENGLISH.split(), 1)})
TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
ENGLISH_TENS = by_sounds({word: 10 * number for number, word in enumerate(TENS.split(), 2)})

# Hindi has its own word for each number up to 100. Here from 11, one number after the other.
FROM_ELEVEN = """
gyarah gyara|barah baarah|terah|chaudah|pandrah pandra
solah|satrah|atharah atthara|unnis|bees
ikkis|bais|teis tevis|chaubis|pachis
chhabbis|sattais|atthais|untis unattis|tees
ikattis iktis|battis|taintis tentis|chauntis|paintis pentis
chhattis|saintis|adtis artis|untalis|chalis
iktalis|bayalis|taintalis tetalis|chauvalis chavalis|paintalis pentalis
chhiyalis|saintalis|adtalis artalis|unchas unanchas|pachas
ikyavan|bavan|tirpan trepan|chauvan|pachpan
chhappan|sattavan|atthavan|unsath|saath
iksath|basath|tirsath tresath|chaunsath|painsath pensath
chhiyasath|sadsath sarsath|adsath arsath|unhattar|sattar
ikhattar|bahattar|tihattar|chauhattar|pachhattar pichattar
chhihattar|satattar|athhattar|unasi unnasi|assi
ikyasi|bayasi|tirasi|chaurasi|pachasi
chhiyasi|satasi|athasi|navasi|nabbe
ikyanve|banve|tiranve|chauranve|pachanve
chhiyanve|sattanve|atthanve|ninyanve ninanve
"""


HINDI_TENS = by_sounds(
    {
        word: number
        for number, words in enumerate(FROM_ELEVEN.replace("\n", "|").strip("|").split("|"), 11)
        for word in words.split()
    }
    | {"das": 10}
)
HINDI_SMALL = by_sounds({word: number for word, number in NUMBERS.items() if number < 10})
SIXTY = by_sound("saath")  # it also means "with"

SIZES = {"sau": 100, "sou": 100, "hundred": 100, "hazar": 1000, "hajar": 1000, "thousand": 1000}
DEDH = dict.fromkeys("dedh derh ded".split(), 1.5)
DHAI = dict.fromkeys("dhai dhayi adhai adhayi".split(), 2.5)
# "Sadhe teen sau" is three and a half hundred.
QUARTERS = {"sava": 0.25, "sadhe": 0.5, "sarhe": 0.5, "sade": 0.5, "paune": -0.25, "pone": -0.25}

TIME = set("min mins hour hours ghanta ghante km".split())
MONEY = {by_sound(word) for word in ("rupees", "rupee", "rupaye", "rupay", "rs")}
LIMIT = {"ke", "se", "tak", "mein"}
# Behind one of these, a Hindi word such as "das" is a number, and not a name.
AFTER_HINDI = TIME | MONEY | LIMIT | {"kar", "plate", "plates"}

# Words with only a space or a hyphen between them. "300. Do dosa" is not one number.
WORDS = re.compile(r"[a-z]+|(?<![\d.,])\d+(?:\.\d+)?(?![\d,])", re.I)
CLOSE = re.compile(r"[ -]+")


def with_digits(text: str) -> str:
    """ "Dedh sau ke andar" is "150 ke andar", and "bees minute" is "20 min"."""
    text = text.replace("minute", "min")
    found = list(WORDS.finditer(text))
    words = [by_sound(one[0].casefold()) for one in found]
    parts, copied, place = [], 0, 0
    while place < len(found):
        end = place + 1
        while end < len(found) and CLOSE.fullmatch(text, found[end - 1].end(), found[end].start()):
            end += 1
        # These words stand together. A number is somewhere in them, or none.
        while place < end:
            number, after = read_number(words[:end], place)
            if number is None:
                place += 1
                continue
            parts += [text[copied : found[place].start()], str(number)]
            copied, place = found[after - 1].end(), after
    return "".join(parts) + text[copied:]


def read_number(words: list[str], start: int) -> tuple[int | None, int]:
    """The number that starts at this word, and the place behind it. None: there is none."""
    total, place = 0, start
    for size in (1000, 100):
        times, after = read_times(words, place)
        if after < len(words) and SIZES.get(words[after]) == size:
            total += round(times * size)
            place = after + 1
    if total:
        rest, after = read_rest(words, place)
        return total + rest, after
    return read_without_size(words, start)


def read_times(words: list[str], place: int) -> tuple[float, int]:
    """What stands before "sau" or "hundred". Nothing there means one."""
    word = words[place] if place < len(words) else ""
    if word in DEDH | DHAI:
        return (DEDH | DHAI)[word], place + 1
    if word in QUARTERS:
        number, after = read_small(words, place + 1)
        return (number or 1) + QUARTERS[word], after
    if word == "a":
        return 1, place + 1
    if word[:1].isdigit() and float(word) < 100:
        return float(word), place + 1
    number, after = read_small(words, place)
    return number or 1, after


def read_small(words: list[str], place: int) -> tuple[int, int]:
    """1 to 99, or 0 when this word is no number."""
    word, after = (words[place] if place < len(words) else ""), place + 1
    if word in ENGLISH_TENS:
        ones = ENGLISH_SMALL.get(words[after], 10) if after < len(words) else 10
        return (ENGLISH_TENS[word] + ones, after + 1) if ones < 10 else (ENGLISH_TENS[word], after)
    number = ENGLISH_SMALL.get(word) or HINDI_SMALL.get(word) or HINDI_TENS.get(word) or 0
    return number, after if number else place


def read_rest(words: list[str], place: int) -> tuple[int, int]:
    """The "pachas" of "do sau pachas". Not the dishes in "three hundred two dosas", and not the
    minutes in "two hundred twenty minutes"."""
    start = place + 1 if words[place : place + 1] == ["and"] else place
    number, after = read_small(words, start)
    behind = words[after] if after < len(words) else None
    is_clear = behind is None or behind in MONEY | LIMIT
    if not number or behind in TIME or words[start] == "do":
        return 0, place
    if (number < 10 or words[start] == SIXTY) and not is_clear:
        return 0, place
    return number, after


def read_without_size(words: list[str], place: int) -> tuple[int | None, int]:
    """ "Fifty", "pachas rupaye", and "two fifty" for 250."""
    word = words[place]
    number, after = read_small(words, place)
    behind = words[after] if after < len(words) else None
    if word in ENGLISH_SMALL and number < 10 and behind in ENGLISH_SMALL | ENGLISH_TENS:
        tens, end = read_small(words, after)
        is_time = end < len(words) and words[end] in TIME
        if tens >= 10 and not is_time:
            return 100 * number + tens, end
    if number < 10:
        return None, place
    if word in HINDI_TENS:
        allowed = TIME | MONEY | {"tak", "ke"} if word == SIXTY else AFTER_HINDI
        if behind not in allowed and not (behind is None and place == 0):
            return None, place
    return number, after
