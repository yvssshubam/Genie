"""Every number of a spoken answer in English words: "343" is "three hundred and forty three".

Only for Gnani. It reads digits in Hindi, because the dish names beside them are in Hindi letters.
The screen and the browser's own voice keep the digits.
"""

import re

from app.policy.numbers import ENGLISH, TENS

SMALL = ["zero", *ENGLISH.split()]  # up to nineteen
ORDINALS = {"1st": "first", "2nd": "second", "3rd": "third"}
LARGEST = 9_999_999  # a longer one is no price. It is read digit by digit

# "343", "1,250" and "4.5", also in "45min" and "5th"
NUMBER = re.compile(r"([0-9]+(?:,[0-9]{2,3})*)(?:\.([0-9]+))?(?:th\b)?")
EMERGENCY = re.compile(r"(?<=\bcall )112\b|\b112(?= par call)")


def with_number_words(text: str) -> str:
    text = EMERGENCY.sub(digit_by_digit("112"), text)
    for short, word in ORDINALS.items():
        text = re.sub(rf"\b{short}\b", word, text)
    text = re.sub(r"(?<=[0-9])-(?=[0-9])", " to ", text)  # "24-30 min"
    text = re.sub(r"(?<=[A-Za-z])(?=[0-9])", " ", text)
    text = re.sub(r"(?<=[0-9])(?!th\b)(?=[A-Za-z])", " ", text)
    return NUMBER.sub(say_number, text)


def say_number(found: re.Match) -> str:
    digits, after_the_point = found[1].replace(",", ""), found[2]
    is_code = len(digits) > 1 and digits[0] == "0"
    if is_code or int(digits) > LARGEST:
        words = digit_by_digit(digits)
    else:
        words = in_words(int(digits))
    return f"{words} point {digit_by_digit(after_the_point)}" if after_the_point else words


def digit_by_digit(digits: str) -> str:
    return " ".join(SMALL[int(digit)] for digit in digits)


def in_words(number: int) -> str:
    """From 0 to 99,99,999, with "lakh", as people in India say it."""
    if number < 20:
        return SMALL[number]
    if number < 100:
        tens, rest = divmod(number, 10)
        word = TENS.split()[tens - 2]
        return f"{word} {SMALL[rest]}" if rest else word
    sizes = ((100_000, "lakh"), (1_000, "thousand"), (100, "hundred"))
    size, name = next(one for one in sizes if number >= one[0])
    count, rest = divmod(number, size)
    words = f"{in_words(count)} {name}"
    if not rest:
        return words
    return f"{words} {'and ' if rest < 100 else ''}{in_words(rest)}"
