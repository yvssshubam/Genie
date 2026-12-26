"""Hinglish: Hindi in English letters, often mixed with English. Pure rules: no database and no AI.

People spell the same Hindi word in many ways, and some write it in Hindi letters. Here all of them
become one spelling, so the other rules need to know only that one. English words are not touched.
This is only for our own chat: /mcp never comes here.
"""

import re
import unicodedata
from typing import Literal

Language = Literal["english", "hinglish"]

# One spelling, and the others that mean the same. The words for the seven allergens are those that
# app/policy/food_rules.py knows.
SPELLINGS = {
    # Allergens
    "peanut": "पीनट पीनट्स",
    "moongphali": "मूंगफली मुंगफली मूगफली मुगफली मूंगफलियां mumfali moomfali moomphali mumphali मूंगफलि",
    "singdana": "सिंगदाना शेंगदाना shengdana sengdana",
    "nut": "नट",
    "nuts": "नट्स",
    "kaju": "काजू काजु kaaju kajoo kaajoo",
    # "Mewa" are nuts and dried fruit. Only the nuts are an allergen, so it counts as one of them.
    "badam": (
        "बादाम बदाम badaam baadam baadaam मेवा मेवे mewa mewe meva meve"
        " चिरौंजी chironji charoli चिलगोजा chilgoza"
    ),
    "pista": "पिस्ता पिस्ते pistaa piste",
    "akhrot": "अखरोट akhroot akhrod",
    "dairy": "डेयरी डेरी",
    "lactose": "लैक्टोज लेक्टोज",
    "doodh": "दूध दुध dhoodh doodhh dhudh dhoodhh मिल्क",
    "paneer": "पनीर पनिर panir panneer",
    "dahi": "दही दहि dahee",
    "ghee": "घी ghi",
    "butter": "मक्खन मख्खन बटर makhan makkhan makhhan",
    "malai": "मलाई malaai क्रीम रबड़ी rabri rabdi",
    "buttermilk": "छाछ मट्ठा chaas chhaas chhachh chaach chhaachh mattha",
    "lassi": "लस्सी",
    "khoya": "खोया khoa khova",
    "mawa": "मावा",
    "cheese": "छेना chhena chenna",
    "gluten": "ग्लूटेन ग्लूटन",
    "wheat": "गेहूं गेहू गेंहू गेंहूं gehu gehun gehoon gehoo गेहुं गेहु genhu genhun genhoo दलिया daliya dalia",
    "barley": "जौ jau",
    "maida": "मैदा मैदे maidaa maide",
    "atta": "आटा आटे",
    "suji": "सूजी सुजी सेवई सेवइयां seviyan sevai sewai semiya",
    "rava": "रवा",
    "egg": "एग",
    "anda": "अंडा अण्डा अन्डा andaa unda baida बैदा",
    "ande": "अंडे अंडों अण्डे अण्डों अन्डे anday andey andon unde",
    "soy": "सोय",
    "soya": "सोया soyaa",
    "soyabean": "सोयाबीन सोयाबिन soyabeen soyabin soybeen",
    "tofu": "टोफू",
    "shellfish": "शेलफिश",
    "prawn": "प्रॉन प्रॉन्स प्रॉन्ज kolambi chingri chingdi चिंगड़ी",
    "jhinga": "झींगा झिंगा झींगे झिंगे झींगों jhingha jhinge jheenge jhingaa jinga zinga jhingi",
    "crab": "केकड़ा केकड़े kekda kekra kekde kekada kekdaa",
    "lobster": "लॉब्स्टर लोबस्टर",
    "shrimp": "श्रिम्प",
    "seafood": "सीफूड",
    "allergy": "एलर्जी अलर्जी ऐलर्जी एलर्जि एलेर्जी",
    "allergic": "एलर्जिक",
    # Two meanings: "thing" and "cheese". allergy_words.py asks when it matters.
    "cheez": "चीज chiz chij cheej",
    "cheezein": "चीजें चीजे चीजों cheezen cheeze cheezon cheejein",
    # Small words
    "nahi": "नहीं नही नहि nahin nhi nahii nhin nhii naahi nahee",
    "mat": "मत",
    "na": "ना न",
    "bina": "बिना बगैर bagair baghair bager binaa",
    "ke": "के",
    "ka": "का",
    "ki": "की",
    "ko": "को",
    "se": "से",
    "bhi": "भी",
    "hai": "है",
    "hain": "हैं",
    "ho": "हो",
    "hoti": "होती",
    "jati": "जाती jaati",
    "jata": "जाता jaata",
    "hota": "होता",
    "hoon": "हूं हू",
    "main": "मैं",
    "mein": "में",
    "mujhe": "मुझे मुझको mujhko mjhe muje mujhey",
    "aur": "और",
    "ya": "या",
    "par": "पर",
    "lekin": "लेकिन",
    "kuch": "कुछ kuchh kuchch",
    "koi": "कोई",
    "jisme": "जिसमें जिसमे jismein jismen",
    "isme": "इसमें इसमे ismein ismen",
    "kya": "क्या kyaa",
    "wala": "वाला waala vala",
    "wali": "वाली waali vali",
    "wale": "वाले waale vale",
    "aaj": "आज",
    # Verbs
    "khata": "खाता khaata",
    "khati": "खाती khaati",
    "khate": "खाते khaate",
    "kha": "खा khaa",
    "khana": "खाना khaana",
    "khane": "खाने khaane",
    "sakta": "सकता",
    "sakti": "सकती",
    "sakte": "सकते",
    "chahiye": "चाहिए चाहिये चाहिएं chahie chaiye chahye chaheye chahiyen chahiey",
    "dalna": "डालना",
    "dalo": "डालो",
    "dena": "देना",
    "de": "दे",
    "do": "दो",
    "kar": "कर kr",
    "karo": "करो kro",
    "kar do": "करदो kardo krdo kardoo",
    "de do": "देदो dedo dedoo",
    # Yes and no
    "haan": "हां हा haann",
    "haan ji": "haanji hanji हांजी",
    "ji": "जी",
    "theek": "ठीक theekh",
    "ruko": "रुको रुकिए रुकिये rukho rukiye rukie",
    # Wishes
    "veg": "वेज",
    "nonveg": "नॉनवेज",
    "non": "नॉन",
    "shakahari": "शाकाहारी shaakahari shakahaari shaakaahaari",
    "jain": "जैन",
    "chatpata": "चटपटा chatpataa",
    "chatpati": "चटपटी",
    "teekha": "तीखा teekhaa theekha",
    "teekhi": "तीखी",
    "teekhe": "तीखे",
    "thoda": "थोड़ा",
    "thodi": "थोड़ी",
    "halka": "हल्का हलका",
    "meetha": "मीठा",
    "sasta": "सस्ता",
    "saste": "सस्ते",
    "jaldi": "जल्दी",
    "tak": "तक",
    "andar": "अंदर अन्दर andr",
    "kam": "कम",
    "minute": "मिनट",
    "rupaye": "रुपये रुपए रुपया rupay rupaya rupaiye",
    # A microphone that listens for Hindi writes everything in Hindi letters, also the English words
    # and the numbers: "नो पीनट्स", "मेक इट थ्री", "तीन सौ के अंदर".
    "no": "नो",
    "not": "नॉट",
    "without": "विदाउट विथाउट",
    "free": "फ्री",
    "avoid": "अवॉइड अवॉयड",
    "eggless": "एगलेस",
    "less": "लेस",
    "tree": "ट्री",
    "sauce": "सॉस",
    "product": "प्रोडक्ट",
    "products": "प्रोडक्ट्स",
    "i": "आई",
    "am": "एम",
    "i am": "आईएम आइएम",
    "can't": "कांट कान्ट",
    "don't": "डोंट डोन्ट",
    "eat": "ईट",
    "to": "टू तो",
    "yes": "यस येस",
    "ok": "ओके",
    "sure": "श्योर",
    "confirm": "कन्फर्म कंफर्म",
    "please": "प्लीज",
    "cancel": "कैंसिल कैंसल",
    "order": "ऑर्डर आर्डर",
    "bilkul": "बिल्कुल बिलकुल",
    "chalega": "चलेगा",
    "accha": "अच्छा",
    "abhi": "अभी",
    "rehne": "रहने",
    "mangwa": "मंगवा",
    "manga": "मंगा",
    "mangwao": "मंगवाओ",
    "mangao": "मंगाओ",
    "bhej": "भेज",
    "dijiye": "दीजिए दीजिये",
    "kijiye": "कीजिए कीजिये",
    "isko": "इसको",
    "ise": "इसे",
    "yeh": "यह ये",
    "sirf": "सिर्फ",
    "bas": "बस",
    "make": "मेक",
    "it": "इट",
    "ek": "एक",
    "teen": "तीन",
    "chaar": "चार",
    "paanch": "पांच पाच",
    "chhe": "छह छः छ छे",
    "saat": "सात",
    "aath": "आठ",
    "nau": "नौ",
    "das": "दस",
    "bees": "बीस",
    "tees": "तीस",
    "chalis": "चालीस",
    "pachas": "पचास",
    "sau": "सौ",
    "hazar": "हजार",
    "dedh": "डेढ",
    "dhai": "ढाई अढाई",
    "one": "वन",
    "three": "थ्री",
    "four": "फोर",
    "five": "फाइव",
    "plate": "प्लेट",
    "plates": "प्लेट्स",
    "number": "नंबर नम्बर",
    "pehla": "पहला",
    "pehli": "पहली",
    "doosra": "दूसरा दुसरा",
    "doosri": "दूसरी दुसरी",
    "teesra": "तीसरा",
    "teesri": "तीसरी",
    "first": "फर्स्ट",
    "second": "सेकंड सेकेंड",
    "third": "थर्ड",
    "under": "अंडर",
    "budget": "बजट",
    "zyada": "ज्यादा",
    "ghante": "घंटे घण्टे",
    "ghanta": "घंटा घण्टा",
    "aadhe": "आधे",
    "spicy": "स्पाइसी",
    "mild": "माइल्ड",
    "mirch": "मिर्च मिर्ची",
    "masaledar": "मसालेदार",
    # After these, "butter" is a part of a dish: "नो बटर चिकन"
    "chicken": "चिकन",
    "masala": "मसाला",
    "tikka": "टिक्का",
    "biryani": "बिरयानी",
    "dosa": "डोसा",
    "naan": "नान",
    "paratha": "पराठा",
}

HINDI_LETTERS = re.compile(r"[\u0900-\u097f]")
DRY_FRUIT = re.compile(r"\bdry ?fruits?\b|ड्राई ?फ्रूट्?स?", re.I)  # mostly nuts, as "mewa"
WORD = re.compile(r"[a-zA-Z]+|[\u0900-\u0963\u0970-\u097f]+")
# Two ways to write one sound, and signs that nobody sees. "।" is the Hindi full stop.
HINDI_SIGNS = str.maketrans("ँ।", "ं.", "\u093c\u200c\u200d")
HINDI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def clean_hindi(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    return text.translate(HINDI_SIGNS).translate(HINDI_DIGITS)


# "Chinia badam" are peanuts too, and no almonds. "Moong phali", "mungfalli" and
# "moongfalee" are one word. "Moong dal" is another.
PEANUT = re.compile(
    r"\bm(?:oo|u|o)n?g[ -]?(?:ph|f)h?all?(?:i|ee|y)(?:yan|yon|yaan)?\b|मूंग फली"
    r"|\bch(?:i|ee)n[iy]+a badaa?m\b|चिनिया बादाम",
    re.I,
)

MAKE_IT_TWO = re.compile(r"(मेक इट) टू")  # "to" and "two" sound the same


SPELLING = {
    clean_hindi(other): one for one, others in SPELLINGS.items() for other in others.split()
}


def same_spelling(text: str) -> str:
    """ "मूंगफली नहीं" and "mungfalli nhi" both become "moongphali nahi"."""
    if HINDI_LETTERS.search(text):
        text = MAKE_IT_TWO.sub(r"\1 two", clean_hindi(text))
    text = DRY_FRUIT.sub("mewa", PEANUT.sub("moongphali", text))
    return WORD.sub(lambda found: SPELLING.get(found[0].casefold(), found[0]), text)


# Which language does the person write?

# Words that are only Hindi. Not here: "do", "main", "par", "the", "to" and "me" are English words
# too, and "paneer" or "anda" are food in both languages.
HINDI = set(
    "hai hain hoon nahi mat mujhe mera meri mere aap aapka tum kya kaun kaunsa kaunsi kahan kab"
    " kaise kyun kitna kitne kitni kar karo karna karu karun karke kiya kijiye raha rahi rahe gaya"
    " gayi gaye liye saath bina andar tak kam zyada jyada thoda thodi bahut bohot sabse sasta saste"
    " sasti jaldi bhook bhookh khata khati khate khana khane peena piyo dikhao dikha batao bata"
    " mangao mangwa mangwao mangwana manga bhej bhejo hatao hata hatana badal badlo badalna ruko"
    " ruk rehne aur lekin magar phir abhi aaj kal yaar bhai acha accha achha theek thik bilkul"
    " sirf bas koi kuch yeh woh isko ise usko isme jisme wala wali wale doosra dusra doosri dusri"
    " pehla pehli teesra teesri ek teen chaar paanch chhe saat aath nau haan haa ji chahiye chalega"
    " chalegi milega milegi sakta sakti sakte hota hoti hona jati jata lagi lagta hame hamein hume"
    " humein nashta dono lao khila khilao ke ka ki ko se mein bhi teekha teekhi teekhe tikha tikhi"
    " meetha meethi mithai cheez cheezein dijiye dena dalna dalo jagah badle sooj sujan gala saans"
    " jeebh honth ulti dard tabiyat ghante rupaye alawa kha bolo suno shakahari".split()
)
ENGLISH = set(
    "i i'm i'd i'll want something anything the a an is are am was my for with without and or not"
    " what what's where which how can could you your give show get have has it it's its this that"
    " these those of in less more than make any would like need find does did they we us there from"
    " but don't can't won't isn't should shall will be been just only another other".split()
)


def read_language(text: str) -> Language | None:
    """The language of this message. None: the words don't tell, such as "2" or "paneer tikka"."""
    if HINDI_LETTERS.search(text):
        return "hinglish"
    words = re.findall(r"[a-z']+", same_spelling(text.replace("’", "'")).casefold())
    hindi = sum(word in HINDI for word in words)
    english = sum(word in ENGLISH for word in words)
    if hindi and hindi >= english:
        return "hinglish"
    return "english" if english else None


# Numbers

NUMBERS = {
    **{"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6},
    **{"chhah": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10},
}
TENS = {"das": 10, "bees": 20, "tees": 30, "chalis": 40, "chaalis": 40, "pachas": 50, "pachaas": 50}
PARTS = {"dedh": 1.5, "dhai": 2.5, "adhai": 2.5}
BIG = {"sau": 100, "hazar": 1000, "hazaar": 1000, "hajar": 1000, "hajaar": 1000}

BIG_NUMBER = re.compile(
    rf"\b(?:(?P<times>{'|'.join([*NUMBERS, *PARTS])}|\d) )?(?P<big>{'|'.join(BIG)})\b"
)
SMALL_NUMBER = re.compile(rf"\b({'|'.join(TENS)})(?= (?:min|rupaye|rupees|rs|ke|se|tak|mein)\b)")


def with_digits(text: str) -> str:
    """ "Do sau ke andar" is "200 ke andar", and "bees min" is "20 min"."""

    def read(found: re.Match) -> str:
        times = found["times"] or "ek"
        number = int(times) if times.isdigit() else NUMBERS.get(times) or PARTS[times]
        return str(int(number * BIG[found["big"]]))

    text = text.replace("minute", "min")
    return SMALL_NUMBER.sub(lambda found: str(TENS[found[1]]), BIG_NUMBER.sub(read, text))
