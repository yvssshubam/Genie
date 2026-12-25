"""Finds a message from someone who has an allergic reaction now, or feels ill after eating.

No database and no AI. When it isn't sure, it rather says yes: a wrong yes costs one message, and
a wrong no could cost much more. But "peanuts make my throat swell" is about every time, so that
one is an allergy and a normal order.
"""

import re

from app.policy.hinglish import same_spelling

EMERGENCY = (
    "This can be serious. Please call 112 now, or get medical help right away. "
    "Don't wait for an answer here."
)

BODY = r"(?:throat|tongue|lips?|mouth|face|eyes?|airway|neck)"
SWELLS = r"(?:swelling|swollen|swelled|closing|tightening|tight|itching|itchy|numb|tingling)"
ILL = r"(?:sick|ill|unwell|dizzy|nauseous|nausea|faint|terrible|awful)"
ATE = (
    r"(?:after (?:eating|having|lunch|dinner|(?:the|your|this|that|my) )"
    r"|since (?:eating|i ate|the food)|from (?:the|your|this|that) (?:food|dish|order|meal)"
    r"|\bate (?:it|this|that|the|your)\b)"
)
# Happening now: always an emergency
NOW = re.compile(
    rf"\b{BODY}(?:'s| is| are| feels?| started| keeps?) (?:\w+ ){{0,2}}?{SWELLS}\b"
    r"|\b(?:is|am|i'm|im|he's|she's) (?:choking|wheezing|breaking out in)\b"
    r"|\b(?:in|into|having) (?:an? )?anaphyla\w+|\banaphylactic shock\b|\bambulance\b"
    # "Gala sooj raha hai". But "sooji" and "suji" are food, unless "suji hui" follows.
    r"|\bsaa?ns (?:bhi |bilkul |theek se )?(?:nahi|nahin|nhi|phool|ruk|atak)"
    r"|\bsaa?ns lene (?:mein|me)\b|\bdam ghut|\bbehosh"
    r"|\b(?:gala|galaa|gale|honth|jeebh|zubaan|muh|chehra|aankh|aankhen|hoth) "
    r"(?:\w+ ){0,3}?(?:sooj|suj)(?!i\b|i$)"
    r"|\b(?:gala|jeebh|zubaan|aankh) (?:\w+ ){0,2}?s(?:oo|u)ji (?:hui|hai|gayi|gai|ja)"
    r"|\bgala (?:band|jakad)|\bs(?:oo|u)jan (?:aa|ho|hai)"
    r"|सांस नहीं|साँस नहीं|सांस नही|सांस लेने में|सांस फूल|सांस रुक|दम घुट|बेहोश"
    r"|(?:गला|गले|होंठ|जीभ|चेहरा|मुंह|आंख)(?: \S+){0,3}? (?:सूज|सुज)(?!ी(?: |$))|जीभ सूजी|गला बंद|सूजन"
    r"|एम्बुलेंस|एंबुलेंस"
)
# These can also be about every time: "I can't breathe if I eat prawns"
MAYBE = re.compile(
    rf"\b{BODY}(?: has| have| got)? (?:\w+ ){{0,2}}?{SWELLS}\b"
    rf"|\b{SWELLS} (?:of )?(?:my |his |her )?{BODY}\b"
    r"|\b(?:can't|cant|cannot|can not|unable to|hard to|struggling to) breathe?\b"
    r"|\b(?:trouble|difficulty|problem) (?:in |with )?breathing\b|\bshort of breath\b"
    r"|\b(?:having|had|has|have got|got) (?:an? )?(?:\w+ )?(?:allergic )?reaction\b"
    r"|\b(?:broke|broken) out in\b|\bhives all over\b|\bchest (?:is )?(?:pain|tight|hurts)\b"
    r"|\bfood poisoning\b|\b(?:vomiting|vomited|throwing up|threw up)\b"
    rf"|\b{ILL}\b.*{ATE}|{ATE}.*\b(?:feel|feels|feeling|felt) (?:\w+ )?{ILL}\b"
    r"|\bulti(?:yan|yaan)? (?:\w+ )?(?:ho|aa|kar)\b|उल्टी|उलटी"
    r"|\ballergy (?:ho gayi|ho gai|ho rahi|shuru)\b|\breaction (?:ho gaya|ho raha|shuru|aa raha)\b"
    r"|\b(?:khujli|daane|chakkar|rash|rashes) (?:\w+ ){0,2}?(?:ho rah|aa rah|nikal|aa gay|ho gay)"
    r"|\btabiyat (?:\w+ ){0,2}?(?:kharab|bigad)"
    r"|(?:चक्कर आ|खुजली हो|एलर्जी हो (?:गई|गयी|रही)|तबीयत खराब|तबियत खराब)"
)
NOT_NOW = re.compile(
    r"\b(?:if|when|whenever|every time|each time) (?:i|he|she|they|we|you) "
    r"(?:eat|eats|touch|take|takes|(?:have|has|get|gets)(?! an? ))\b"
    # "Peanut khane se ulti ho jati hai", "jab bhi doodh peeta hoon"
    r"|\bjab (?:bhi|main|mein)\b|\b(?:ho|aa|nikal) (?:jati|jaati|jata|jaata|jate) (?:hai|hain)\b"
    r"|\bhot[aie] (?:hai|hain)\b|(?:हो|आ) जाती है|होती है"
    r"|\bwithout\b|\bas a (?:child|kid)\b|\byears? ago\b|\blast year\b"
)


def is_emergency(text: str) -> bool:
    text = " ".join(text.replace("’", "'").casefold().split())
    return any(is_one(one) for one in dict.fromkeys((text, same_spelling(text))))


def is_one(text: str) -> bool:
    if NOW.search(text):
        return True
    sentences = re.split(r"[.!?।]+", text)
    return any(MAYBE.search(one) and not NOT_NOW.search(one) for one in sentences)
