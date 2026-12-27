"""Do they ask for the list that Genie showed before? Pure rules: no database and no AI.

"Show those three again" and "wo teen kahan gaye?". Every word has to be known here, so "show me
three dosas" and "where is my order?" are never read as this.
"""

import re

from app.policy.chat_words import plain_words

NUMBERS = {
    **{"two": 2, "2": 2, "both": 2, "dono": 2, "donon": 2, "दो": 2, "दोनों": 2, "दोनो": 2},
    **{"three": 3, "3": 3, "teen": 3, "teeno": 3, "teenon": 3, "तीनों": 3, "तीनो": 3},
    **{"four": 4, "4": 4, "char": 4, "chaar": 4, "charo": 4, "charon": 4, "चारों": 4},
}
NOUNS = set("dish dishes list options ones suggestions picks डिश डिशेज लिस्ट ऑप्शन".split())
THOSE = set("those these them un unko unhe wo woh vo wahi wohi in inko inhe वो वह वे उन वही".split())
EARLIER = set(
    "earlier previous old last first before original same pehle pehli pichli pichle purani purane"
    " पहले पहली पिछली पिछले पुरानी पुराने".split()
)
AGAIN = set(
    "again back wapas wapis vapas vaapas phir fir firse phirse dobara dubara"
    " वापस फिर दोबारा दुबारा फिरसे".split()
)
WHERE = set("where kahan kaha kidhar kahaan कहां कहाँ किधर".split())
SHOW = set(
    "show see view display dikhao dikha dikhaiye dikhaye dikhana dikhado dekhna"
    " दिखाओ दिखा दिखाइए दिखाइये दिखाना देखना".split()
)
# Only with "again" or "back": "give me those three" is an order.
BRING = set("bring give go take lao le लाओ".split())
OTHERS = set(
    "the that my your all of me us i can could you please pls want to let lets let's need did have"
    " are is were went gone go come disappear disappeared showed shown saw had just now once"
    " more time ok okay hey hi genie wait hmm and but so no oh sorry yaar bhai ji na zara mujhe"
    " hume humein hamein se ko ki ke ka ek baar bar gaye gayi gaya gae gye chale chali chala hai"
    " hain do dijiye dena wali wale wala jo toh to aap aapne tumne abhi sab kar chahiye chahta"
    " chahti hoon par pe jao jaao jaiye"
    " मुझे ज़रा जरा प्लीज एक बार गए गये गई चले हैं है जो आपने आप थे थी भाई यार अभी सब".split()
)
KNOWN = {*NUMBERS, *NOUNS, *THOSE, *EARLIER, *AGAIN, *WHERE, *SHOW, *BRING, *OTHERS}


def asks_for_the_list(text: str) -> int | None:
    """How many dishes that list has. 0: they didn't say. None: they ask for something else."""
    words = re.sub(r"[?;:]", " ", plain_words(text)).split()
    said = set(words)
    if not said or said - KNOWN:
        return None
    if "more" in said and "once" not in said:
        return None
    numbers = [NUMBERS[word] for word in words if word in NUMBERS]
    if not numbers and re.search(r"\b(?:wo|woh|un|in) do\b(?! (?:kar|do)\b)", " ".join(words)):
        numbers = [2]  # "wo do kahan gaye". Alone, "do" is also "give"
    names_it = bool(numbers or said & (NOUNS | {"those", "these", "them"}))
    asks = bool(said & (SHOW | WHERE)) or "back" in said or bool(said & BRING and said & AGAIN)
    is_earlier = bool(said & (THOSE | EARLIER | AGAIN)) or bool(said & {"list", "लिस्ट"})
    if said & WHERE and "my" not in said:  # "where are my dishes?" is about an order
        is_earlier = True
    return (numbers or [0])[0] if names_it and asks and is_earlier else None
