"""Each dish name of the dataset in Hindi letters, without its size. Only for the voice: Gnani says
"छोले भटूरे" right, and "Chole Bhature" like an English word. The screen, the database and the
tools never see these. A test compares the list with the dataset."""

import re

HINDI_NAMES = {
    "Aloo Paratha": "आलू पराठा",
    "Bhel Puri": "भेल पूरी",
    "Butter Chicken": "बटर चिकन",
    "Chettinad Chicken": "चेट्टिनाड चिकन",
    "Chicken Kathi Roll": "चिकन काठी रोल",
    "Chilli Paneer": "चिली पनीर",
    "Chocolate Brownie": "चॉकलेट ब्राउनी",
    "Chole Bhature": "छोले भटूरे",
    "Crab Masala": "क्रैब मसाला",
    "Dabeli": "दाबेली",
    "Dal Makhani": "दाल मखनी",
    "Egg Biryani": "एग बिरयानी",
    "Egg Fried Rice": "एग फ्राइड राइस",
    "Fish Fry": "फिश फ्राई",
    "Fruit Custard": "फ्रूट कस्टर्ड",
    "Grilled Chicken Bowl": "ग्रिल्ड चिकन बाउल",
    "Gulab Jamun": "गुलाब जामुन",
    "Hyderabadi Chicken Biryani": "हैदराबादी चिकन बिरयानी",
    "Idli Sambar": "इडली सांभर",
    "Jeera Rice": "जीरा राइस",
    "Kadai Paneer": "कढ़ाई पनीर",
    "Kung Pao Chicken": "कुंग पाओ चिकन",
    "Lemon Rice": "लेमन राइस",
    "Masala Dosa": "मसाला डोसा",
    "Medu Vada": "मेदू वड़ा",
    "Millet Khichdi": "मिलेट खिचड़ी",
    "Mutton Biryani": "मटन बिरयानी",
    "Mysore Masala Dosa": "मैसूर मसाला डोसा",
    "Paneer Biryani": "पनीर बिरयानी",
    "Paneer Butter Masala": "पनीर बटर मसाला",
    "Paneer Tikka Salad": "पनीर टिक्का सलाद",
    "Pani Puri": "पानी पूरी",
    "Pav Bhaji": "पाव भाजी",
    "Peanut Chikki": "पीनट चिक्की",
    "Prawn Curry": "प्रॉन करी",
    "Quinoa Salad": "किनोआ सलाद",
    "Rasmalai": "रसमलाई",
    "Rava Upma": "रवा उपमा",
    "Rogan Josh": "रोगन जोश",
    "Schezwan Fried Rice": "शेज़वान फ्राइड राइस",
    "Sprouts Chaat": "स्प्राउट्स चाट",
    "Vada Pav": "वड़ा पाव",
    "Veg Dum Biryani": "वेज दम बिरयानी",
    "Veg Hakka Noodles": "वेज हक्का नूडल्स",
    "Veg Manchurian": "वेज मंचूरियन",
    "Veg Thali": "वेज थाली",
}

BY_SMALL_LETTERS = {name.lower(): hindi for name, hindi in HINDI_NAMES.items()}
# The longest name first, so that "Mysore Masala Dosa" is not read as "Mysore" and "Masala Dosa".
ANY_NAME = re.compile(
    rf"\b(?:{'|'.join(sorted(map(re.escape, HINDI_NAMES), key=len, reverse=True))})\b",
    re.IGNORECASE,
)


def with_hindi_names(text: str) -> str:
    return ANY_NAME.sub(lambda found: BY_SMALL_LETTERS[found[0].lower()], text)
