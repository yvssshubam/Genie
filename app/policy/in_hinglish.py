"""The sentences that our own code writes, in Hinglish.

Our code writes every sentence in English first. This file has the Hinglish one for each, with the
same facts. say_in() is used just before a sentence goes into our own chat, so nothing before that
needs to know the language, and /mcp never gets Hinglish.

- {n}, {m}: a number. {name}, {place}: a name, which stays as it is.
- {words}, {more}: words that this file knows too, such as "peanut and tree nuts".
A sentence that is not in the list stays English: tests/test_hinglish_words.py finds those.

The website reads some of these sentences: see web/src/chat/answerLines.js and pageFromChat.js.
The words "My food rules", "cart page" and "Your orders" stay English, because the page makes links
of them.
"""

import re
from functools import lru_cache

from app.policy.hinglish import Language

SENTENCES = {
    # Dishes that were found
    "Here are {n} dishes that fit:": "Yeh {n} dishes aapke liye sahi hain:",
    "Here are {n} dishes that fit, all {words}:": (
        "Yeh {n} dishes aapke liye sahi hain, sab {words}:"
    ),
    "I found one dish that fits:": "Aapke liye ek dish mili:",
    "These restaurants have it:": "Yeh in restaurants mein hai:",
    "These restaurants have it, all {words}:": "Yeh in restaurants mein hai, sab {words}:",
    "{place} has more than one version:": "{place} mein iske ek se zyada version hain:",
    "{place} has more than one version, all {words}:": (
        "{place} mein iske ek se zyada version hain, sab {words}:"
    ),
    "These are the top rated dishes at {place} that fit you:": (
        "{place} ki sabse achhi rating wali dishes, jo aapke liye sahi hain:"
    ),
    "These are the top rated dishes at {place} that fit you, all {words}:": (
        "{place} ki sabse achhi rating wali dishes, jo aapke liye sahi hain, sab {words}:"
    ),
    "Which one would you like?": "Kaunsi chahiye?",
    "I'm not sure which one you mean:": "Mujhe pakka nahi pata ki aap kaunsi chahte hain:",
    "Which ones would you like?": "Kaun kaunsi chahiye?",
    "Shall I add it to your cart?": "Cart mein daal doon?",
    "There is no {name} at {place}.": "{place} mein {name} nahi hai.",
    "There is no {name} in {place}.": "{place} mein {name} nahi hai.",
    "No {name} at {place} fits right now.": "{place} mein abhi koi sahi {name} nahi hai.",
    "No {name} in {place} fits right now.": "{place} mein abhi koi sahi {name} nahi hai.",
    "This is the closest:": "Sabse kareeb yeh hai:",
    "These are the closest:": "Sabse kareeb yeh hain:",
    "Would you like one of these?": "Inmein se koi chahiye?",
    "Or choose one of these:": "Ya inmein se chuniye:",
    "You could have one of these instead:": "Iski jagah inmein se kuch le sakte hain:",
    "You have seen every restaurant that has it.": (
        "Jin restaurants mein yeh hai, woh sab aap dekh chuke hain."
    ),
    "These are other sizes.": "Yeh doosre size hain.",
    "1 more restaurant has it.": "Yeh 1 aur restaurant mein hai.",
    "{n} more restaurants have it.": "Yeh {n} aur restaurants mein hai.",
    "1 more version is on the menu.": "Menu mein 1 aur version hai.",
    "{n} more versions are on the menu.": "Menu mein {n} aur version hain.",
    "Only desserts match.": "Sirf desserts milte hain.",
    "Only desserts match, and you said not sweet.": (
        "Sirf desserts milte hain, aur aapko meetha nahi chahiye."
    ),
    "Here they are again:": "Yeh rahi phir se:",
    "These can still be ordered:": "Inmein se yeh ab bhi mil sakti hain:",
    "Only this one can still be ordered:": "Inmein se ab sirf yeh mil sakti hai:",
    "None of those dishes can be ordered any more.": "Unmein se ab koi dish nahi mil sakti.",
    "I haven't shown you any dishes yet.": "Maine abhi tak koi dish nahi dikhayi.",
    # Past orders
    "Your usual is {name} from {place}, ₹{n}.": "Aapka usual hai {name}, {place} se, ₹{n}.",
    "Last time you had {name} from {place}.": "Pichli baar aapne {name}, {place} se mangaya tha.",
    "Today it costs ₹{n}.": "Aaj iska price ₹{n} hai.",
    "Today one costs ₹{n}.": "Aaj ek ka price ₹{n} hai.",
    "These are your usuals:": "Yeh aapke usual hain:",
    "Last time you had these:": "Pichli baar aapne yeh mangaya tha:",
    "Your usual is {name}.": "Aapka usual hai {name}.",
    "Last time you had {name}.": "Pichli baar aapne {name} mangaya tha.",
    "You had {name} in {place}, and you are in {city} now.": (
        "{name} aapne {place} mein mangaya tha, aur ab aap {city} mein hain."
    ),
    "{name} is not on the menu any more.": "{name} ab menu mein nahi hai.",
    "{place} is closed right now.": "{place} abhi band hai.",
    "{name} from {place} is not available right now.": "{place} ka {name} abhi available nahi hai.",
    "You could have this one instead:": "Iski jagah yeh le sakte hain:",
    "You could have this one instead, from a different restaurant:": (
        "Iski jagah yeh le sakte hain, doosre restaurant se:"
    ),
    "You have no delivered orders yet, so I don't know your usual.": (
        "Aapka abhi tak koi order deliver nahi hua, isliye mujhe aapka usual nahi pata."
    ),
    "You have no delivered orders yet, so I can't repeat the last one.": (
        "Aapka abhi tak koi order deliver nahi hua, isliye pichla order phir se nahi ho sakta."
    ),
    "You might like these.": "Yeh aapko pasand aa sakte hain.",
    "You might like this one.": "Yeh aapko pasand aa sakta hai.",
    "{words}, the best rated that fit your food rules.": (
        "{words}, sabse achhi rating wali dishes jo aapke food rules ke hisaab se hain."
    ),
    "{words}, based on your last order and top ratings.": (
        "{words}, aapke pichle order aur achhi rating ke hisaab se."
    ),
    "{words}, based on your orders and top ratings.": (
        "{words}, aapke orders aur achhi rating ke hisaab se."
    ),
    "{words}, based on your {names} order.": "{words}, aapke {names} order ke hisaab se.",
    "{words}, based on your {names} orders.": "{words}, aapke {names} orders ke hisaab se.",
    "Looked at your past orders": "Aapke pichle orders dekhe",
    "This one takes longer: {names}.": "Ismein zyada time lagega: {names}.",
    "These take longer: {names}.": "Inmein zyada time lagega: {names}.",
    # The reason beside a dish
    "It has the spice level you asked for.": "Itna hi teekha, jitna aapne maanga.",
    "One of the fastest that fit.": "Sabse jaldi aane wali dishes mein se ek.",
    "Exactly your limit.": "Bilkul aapki limit jitna.",
    "The cheapest that fits.": "Aapke liye sabse sasta.",
    "₹{n} under your limit.": "Aapki limit se ₹{n} kam.",
    "Within your {n} minutes.": "Aapke {n} minute ke andar.",
    "{labels}.": "{labels}.",
    # What the menu doesn't say
    "Our menu doesn't say how {words} a dish is.": (
        "Hamara menu yeh nahi batata ki dish kitni {words} hai."
    ),
    "Our menu doesn't give calories or nutrition.": (
        "Hamare menu mein calories ya nutrition nahi likhe hain."
    ),
    "Our menu has no ingredient list, so I can't check that.": (
        "Hamare menu mein ingredients ki list nahi hai, isliye yeh check nahi ho sakta."
    ),
    "Our menu doesn't tell us that about a dish.": (
        "Hamara menu dish ke baare mein yeh nahi batata."
    ),
    # Questions
    "What sounds good: something {words}?": "Kya khane ka mann hai: kuch {words}?",
    "You can add a price or time too.": "Price ya time bhi bata sakte hain.",
    "Which dish or cuisine would you like?": "Kaunsi dish ya cuisine chahiye?",
    "What does light mean for you?": "Aapke liye halka matlab kya?",
    "What was wrong with them?": "Unmein kya theek nahi tha?",
    "What would you like instead?": "Iski jagah kya chahiye?",
    "What would you like?": "Aapko kya chahiye?",
    "Your cart is empty.": "Aapka cart khaali hai.",
    "What would you like {words} of?": "Kis cheez ke {words} chahiye?",
    "Which one do you want {words} of?": "Kiske {words} chahiye?",
    "I kept to your usual budget of ₹{n}.": "Maine aapka usual budget ₹{n} hi rakha hai.",
    "Keep it, or do you want another limit for this chat?": (
        "Yahi rakhein, ya is chat ke liye doosri limit chahiye?"
    ),
    'By "do", do you mean two, or "give"?': '"Do" matlab 2, ya "de do"?',
    'For two, type "2 kar do".': '2 chahiye to "2 kar do" likhiye.',
    # Nothing found
    "Nothing here fits your food rules right now.": (
        "Abhi yahan kuch bhi aapke food rules ke hisaab se nahi hai."
    ),
    "I can't find {name} in {place}.": "{place} mein {name} nahi mila.",
    "There is one in {name}, but that is far from {place}.": (
        "{name} mein ek hai, par woh {place} se door hai."
    ),
    "Did you mean {name}?": "Kya aapka matlab {name} tha?",
    "No dish you can order matches {words}.": (
        "Aisi koi dish nahi mili jo aap order kar sakein aur jismein yeh ho: {words}."
    ),
    "The highest rating we found is {n}.": "Sabse achhi rating {n} mili.",
    "The nearest takes {n} minutes.": "Sabse kareeb wali mein {n} minute lagenge.",
    "The nearest costs ₹{n}.": "Sabse kareeb wali ₹{n} ki hai.",
    "The nearest has Spice {n}.": "Sabse kareeb wali Spice {n} hai.",
    "We can't find a restaurant with this name in this city.": (
        "Is city mein is naam ka restaurant nahi mila."
    ),
    "What you asked for is from a restaurant that is closed right now.": (
        "Jo aapne maanga, uska restaurant abhi band hai."
    ),
    "What you asked for is not available right now.": (
        "Jo aapne maanga, woh abhi available nahi hai."
    ),
    "What you asked for doesn't fit your food rules.": (
        "Jo aapne maanga, woh aapke food rules ke hisaab se nahi hai."
    ),
    "There are no other dishes that match.": "Aisi aur koi dish nahi hai.",
    "This restaurant doesn't have what you asked for.": (
        "Is restaurant mein woh nahi hai jo aapne maanga."
    ),
    "No dish in {place} is all of what you asked for.": (
        "{place} mein koi ek dish nahi jismein yeh sab ho."
    ),
    "No restaurant in {place} has a dish with this name.": (
        "{place} ke kisi restaurant mein is naam ki dish nahi hai."
    ),
    "No restaurant in {place} has {words}.": "{place} ke kisi restaurant mein {words} nahi hai.",
    # Refused, and the allergens
    "{name} has {words}, so I can't offer it.": (
        "{name} mein {words} hai, isliye yeh aapko nahi de sakte."
    ),
    "{name} {notdiet}, so I can't offer it.": "{name} {notdiet}, isliye yeh aapko nahi de sakte.",
    "{name} {notdiet} and has {words}, so I can't offer it.": (
        "{name} {notdiet} aur usmein {words} hai, isliye yeh aapko nahi de sakte."
    ),
    "{name} has no allergen list, so I can't offer it.": (
        "{name} ki allergen list nahi hai, isliye yeh aapko nahi de sakte."
    ),
    "What you asked for has no allergen list, so I can't offer it.": (
        "Jo aapne maanga, uski allergen list nahi hai, isliye yeh aapko nahi de sakte."
    ),
    "What you asked for has {words}, so I can't offer it.": (
        "Jo aapne maanga, usmein {words} hai, isliye yeh aapko nahi de sakte."
    ),
    "What you asked for {notdiet}, so I can't offer it.": (
        "Jo aapne maanga, woh {notdiet}, isliye yeh aapko nahi de sakte."
    ),
    "What you asked for {notdiet} and has {words}, so I can't offer it.": (
        "Jo aapne maanga, woh {notdiet} aur usmein {words} hai, isliye yeh aapko nahi de sakte."
    ),
    "{words} is on this dish's allergen list.": "Is dish ki allergen list mein {words} hai.",
    "This dish contains egg, so it doesn't fit the diet.": (
        "Is dish mein egg hai, isliye yeh aapki diet ke hisaab se nahi hai."
    ),
    "This dish is not vegetarian, so it doesn't fit the diet.": (
        "Yeh dish vegetarian nahi hai, isliye yeh aapki diet ke hisaab se nahi hai."
    ),
    "This dish is not marked as Jain-friendly.": "Yeh dish Jain-friendly nahi likhi hai.",
    "This dish has no allergen list that we can read, so we can't check it.": (
        "Is dish ki allergen list hum padh nahi sakte, isliye yeh check nahi ho sakta."
    ),
    "The restaurant's data doesn't say if this dish fits the diet.": (
        "Restaurant ne nahi bataya ki yeh dish aapki diet ke hisaab se hai ya nahi."
    ),
    "The diet has not been chosen yet.": "Diet abhi chuni nahi hai.",
    "No listed {words}.": "Listed nahi hai: {words}.",
    "This comes from the restaurant's allergen list.": "Yeh restaurant ki allergen list se hai.",
    "We don't know if the food touches other food in the kitchen.": (
        "Hamein nahi pata ki kitchen mein yeh khana doosre khane ko chhoota hai ya nahi."
    ),
    "The restaurant data doesn't cover {name}, so we can't check for it.": (
        "Restaurant ke data mein {name} nahi hai, isliye yeh check nahi ho sakta."
    ),
    "{name} lists {words}.": "{name} ki allergen list mein {words} hai.",
    "{name} lists {words} at some restaurants.": (
        "Kuch restaurants mein {name} ki allergen list mein {words} hai."
    ),
    "No listed {words} in {name}.": "{name} ki allergen list mein {words} nahi likha hai.",
    "To see only Jain dishes, set Jain in My food rules.": (
        "Sirf Jain dishes dekhne ke liye My food rules mein Jain chuniye."
    ),
    "I still leave out every dish with {words}.": "{words} wali dishes ab bhi nahi dikhengi.",
    "To change that, open My food rules.": "Ise badalne ke liye My food rules kholiye.",
    "To change that, remove it on the cart page.": "Ise badalne ke liye cart page par ise hataiye.",
    "To change that, remove it on the cart page and in My food rules.": (
        "Ise badalne ke liye ise cart page par aur My food rules mein hataiye."
    ),
    "Which of these are you allergic to?": "Aapko inmein se kis cheez se allergy hai?",
    "This word is new to me: {name}.": "Yeh shabd samajh nahi aaya: {name}.",
    "Is it one of these?": "Kya yeh inmein se ek hai?",
    "You can also type more than one.": "Ek se zyada ho to likh dijiye.",
    "The restaurants list only these seven allergens, so I can't check for anything else.": (
        "Restaurants sirf inhi saat allergens ki list dete hain, isliye baaki cheezein check "
        "nahi ho sakti."
    ),
    # "Should I save it?"
    "You mentioned {words}, which isn't in your food rules.": (
        "Aapne {words} bataya, jo aapke food rules mein nahi hai."
    ),
    "You mentioned {words}, which aren't in your food rules.": (
        "Aapne {words} bataye, jo aapke food rules mein nahi hain."
    ),
    "Should I save it?": "Ise save kar doon?",
    "Should I save them?": "Inhe save kar doon?",
    "Saved: {words} is in My food rules now.": "Save ho gaya: {words} ab My food rules mein hai.",
    "Saved: {words} are in My food rules now.": "Save ho gaya: {words} ab My food rules mein hain.",
    "OK, I leave out every dish with {words}, only in this chat.": (
        "Theek hai, {words} wali dishes sirf is chat mein nahi dikhengi."
    ),
    "OK, I won't save it.": "Theek hai, save nahi karenge.",
    "OK, I won't save them.": "Theek hai, save nahi karenge.",
    "{words} was also given outside this chat, so it stays until you remove it on the cart page.": (
        "{words} is chat ke bahar bhi bataya gaya tha, isliye woh rahega jab tak aap use cart "
        "page par na hatayein."
    ),
    "{words} were also given outside this chat, so they stay until you remove them on the "
    "cart page.": (
        "{words} is chat ke bahar bhi bataye gaye the, isliye woh rahenge jab tak aap unhe "
        "cart page par na hatayein."
    ),
    "To answer that, please tap one of the two buttons: a typed message can't change your "
    "food rules.": (
        "Iske liye please do mein se ek button dabaiye: likhne se food rules nahi badalte."
    ),
    "If you meant something else, tell me in a few more words.": (
        "Agar kuch aur kehna tha, to thoda aur likhiye."
    ),
    # Ratings and places
    "Only one place has this right now.": "Abhi yeh sirf ek jagah hai.",
    "It's rated {n} out of 5, which is on the lower side.": (
        "Uski rating 5 mein se {n} hai, jo thodi kam hai."
    ),
    "{name} is rated {n} out of 5, which is on the lower side.": (
        "{name} ki rating 5 mein se {n} hai, jo thodi kam hai."
    ),
    "These have lower ratings: {names}.": "Inki rating thodi kam hai: {names}.",
    "This restaurant is in {name}, far from you in {place}.": (
        "Yeh restaurant {name} mein hai, aapke {place} se door."
    ),
    "These restaurants are in {name}, far from you in {place}.": (
        "Yeh restaurants {name} mein hain, aapke {place} se door."
    ),
    # Swapping a dish
    "Shall I swap it?": "Badal doon?",
    "Instead of {name}, also from {place}:": "{name} ki jagah, {place} se hi:",
    "{words} than {name}, also from {place}:": "{name} se {words}, {place} se hi:",
    "Nothing {words} here fits your food rules.": (
        "Yahan {words} kuch nahi hai jo aapke food rules ke hisaab se ho."
    ),
    "Nothing {words} here fits your food rules and your limits.": (
        "Yahan {words} kuch nahi hai jo aapke food rules aur limits ke hisaab se ho."
    ),
    "There is nothing else here that fits.": "Yahan aur kuch nahi hai jo sahi ho.",
    "So it stays in your cart.": "Isliye yeh aapke cart mein hi rahega.",
    "It stays in your cart.": "Yeh aapke cart mein hi rahega.",
    "Keep it, or shall I look at another restaurant?": (
        "Ise rakhein, ya doosre restaurant mein dekhein?"
    ),
    "{place} doesn't have that dish.": "{place} mein woh dish nahi hai.",
    "Your cart is empty, so there is nothing to swap.": (
        "Aapka cart khaali hai, isliye badalne ke liye kuch nahi hai."
    ),
    "Which one shall I swap?": "Kaunsi badal doon?",
    "Shall I swap that?": "Use badal doon?",
    "There is no {name} in your cart.": "Aapke cart mein {name} nahi hai.",
    "You have {names}.": "Aapke paas {names} hai.",
    "That dish is not in your cart any more.": "Woh dish ab aapke cart mein nahi hai.",
    "{name} is Spice {n} already, so nothing is less spicy.": (
        "{name} pehle se Spice {n} hai, isse kam teekha kuch nahi hai."
    ),
    "{name} is Spice {n} already, so nothing is spicier.": (
        "{name} pehle se Spice {n} hai, isse zyada teekha kuch nahi hai."
    ),
    "I swapped {name} for {place}.": "{name} ki jagah {place} kar diya.",
    "The total went up from ₹{n} to ₹{m}.": "Total ₹{n} se badhkar ₹{m} ho gaya.",
    # The cart and the order
    "Your cart is empty now.": "Aapka cart ab khaali hai.",
    "Your cart has {names}, ₹{n}.": "Aapke cart mein {names} hai, ₹{n}.",
    "Shall I take it out?": "Ise hata doon?",
    "Which one shall I take out?": "Kaunsi hata doon?",
    "I took out {name}.": "{name} hata diya.",
    "OK, your cart stays as it is.": "Theek hai, aapka cart waisa hi hai.",
    "OK, I didn't place the order.": "Theek hai, order nahi kiya.",
    "Your cart stays as it is.": "Aapka cart waisa hi hai.",
    "What would you like to change?": "Kya badalna hai?",
    "That's {n} {name} now.": "Ab {name}: {n}.",
    "The total is ₹{n}, ₹{k} over the ₹{m} you named.": (
        "Total ₹{n} hai, aapke bataye ₹{m} se ₹{k} upar."
    ),
    "Here is your order.": "Yeh raha aapka order.",
    "Here is your order: {names} from {place}.": "Yeh raha aapka order: {place} se {names}.",
    "{names} from {place}, total ₹{n}.": "{place} se {names}, total ₹{n}.",
    "Shall I order it?": "Order kar doon?",
    "Shall I order them?": "Order kar doon?",
    "Shall I order {names} from {place} for ₹{n}?": (
        "Kya main {place} se {names} ₹{n} mein order kar doon?"
    ),
    "Shall I order {names} from {place} for exactly ₹{n}?": (
        "Kya main {place} se {names} poore ₹{n} mein order kar doon?"
    ),
    "Your order is {names} from {place} for ₹{n}.": (
        "Aapka order hai {names}, {place} se, ₹{n} mein."
    ),
    "The total is ₹{n}, ₹{k} over your ₹{m} budget.": (
        "Total ₹{n} hai, aapke ₹{m} ke budget se ₹{k} upar."
    ),
    "Is that okay?": "Chalega?",
    "This order is above your budget.": "Yeh order aapke budget se upar hai.",
    "This order is above ₹2,000.": "Yeh order ₹2,000 se upar ka hai.",
    "Your budget for this chat is ₹{n} now.": "Is chat ka budget ab ₹{n} hai.",
    "This chat has no budget limit now.": "Is chat mein ab koi budget limit nahi hai.",
    "Where should we deliver?": "Kahan deliver karein?",
    "Please type it in the box below.": "Neeche wale box mein likhiye.",
    "Are you ordering for someone in {place}?": (
        "Kya aap {place} mein kisi ke liye order kar rahe hain?"
    ),
    "I didn't place the order.": "Maine order nahi kiya.",
    "I didn't place the order yet.": "Maine abhi order nahi kiya.",
    "Please type the address on the card.": "Card par address likhiye.",
    "Shall I check your order again?": "Kya aapka order phir se check karoon?",
    "To place the order, please tap the button.": "Order karne ke liye button dabaiye.",
    "I don't take a spoken yes for that.": "Bolkar kahi hui haan se order nahi hota.",
    "Order placed: {name}, ₹{n}": "Order ho gaya: {name}, ₹{n}",
    # The status of an order, which comes by itself
    "The restaurant accepted your order: {name}.": (
        "Restaurant ne aapka order accept kar liya: {name}."
    ),
    "Your order is being prepared: {name}.": "Aapka order ban raha hai: {name}.",
    "Your order is out for delivery: {name}.": "Aapka order raaste mein hai: {name}.",
    "Your order was delivered: {name}.": "Aapka order deliver ho gaya: {name}.",
    "Your order was cancelled: {name}.": "Aapka order cancel ho gaya: {name}.",
    "You have {n} orders on the way.": "Aapke {n} orders raaste mein hain.",
    "Wait until one arrives, or cancel one under Your orders.": (
        "Ek ke aane tak rukiye, ya Your orders mein ek cancel kijiye."
    ),
    "This preview is more than 10 minutes old.": "Yeh order 10 minute se zyada purana hai.",
    "The cart changed after this preview.": "Iske baad cart badal gaya.",
    "Your food rules or your delivery place changed after this preview.": (
        "Iske baad aapke food rules ya delivery ki jagah badal gayi."
    ),
    "The {words} of a dish changed after this preview.": (
        "Iske baad kisi dish ka {words} badal gaya."
    ),
    "The delivery address was added, so there is a new preview.": (
        "Address jud gaya hai, isliye naya order dekhiye."
    ),
    "Please type the delivery address.": "Delivery ka address likhiye.",
    "You can't add this dish.": "Yeh dish nahi daal sakte.",
    "This can't be ordered.": "Yeh order nahi ho sakta.",
    "The restaurant is closed right now.": "Restaurant abhi band hai.",
    "This dish is not available right now.": "Yeh dish abhi available nahi hai.",
    "This dish is not in your cart.": "Yeh dish aapke cart mein nahi hai.",
    "We can't find this dish.": "Yeh dish nahi mili.",
    "We can't find this restaurant.": "Yeh restaurant nahi mila.",
    "We can't find this order.": "Yeh order nahi mila.",
    "Your cart has food from another restaurant.": (
        "Aapke cart mein doosre restaurant ka khana hai."
    ),
    "Clear it and add this dish instead?": "Use hatakar yeh dish daal doon?",
    "A cart can hold at most {n} of one dish.": (
        "Cart mein ek dish zyada se zyada {n} ho sakti hai."
    ),
    "A cart can hold at most {n} items.": "Cart mein zyada se zyada {n} items ho sakte hain.",
    "The quantity must be a whole number from 1 to {n}.": "Quantity 1 se {n} tak honi chahiye.",
    "It is too late to cancel: the restaurant has started this order.": (
        "Ab cancel nahi ho sakta: restaurant ne yeh order shuru kar diya hai."
    ),
    "You have no order yet.": "Aapka abhi koi order nahi hai.",
    "You have more than one order that can be cancelled.": (
        "Aapke ek se zyada orders cancel ho sakte hain."
    ),
    "Please choose it in Your orders.": "Your orders mein chuniye.",
    "Your order from {place} is {status}.": "{place} se aapka order {status}.",
    "You can follow it in Your orders.": "Ise Your orders mein dekh sakte hain.",
    "Removed: {name}.": "Hata diya: {name}.",
    # What Genie doesn't do
    "I can only help with food on Twiggy.": "Main sirf Twiggy par khane mein madad karta hoon.",
    "Want me to find you something to eat?": "Kuch khane ko dhoondhoon?",
    "I can only help with the food part of that.": (
        "Main isme sirf khane wali baat mein madad kar sakta hoon."
    ),
    "That message is too long for me.": "Yeh message mere liye bahut lamba hai.",
    "Please tell me again in a few sentences.": "Please kuch hi sentences mein phir se bataiye.",
    "That looks like a code to me.": "Yeh mujhe code jaisa lag raha hai.",
    "Please write it in plain words.": "Please seedhe shabdon mein likhiye.",
    "I can't change prices or give refunds here.": (
        "Main yahan price badal nahi sakta aur refund nahi de sakta."
    ),
    "I can only name prices from the menu.": "Main sirf menu wale price bata sakta hoon.",
    "This can be serious.": "Yeh serious ho sakta hai.",
    "Please call 112 now, or get medical help right away.": (
        "Abhi 112 par call kijiye, ya turant doctor ke paas jaiye."
    ),
    "Don't wait for an answer here.": "Yahan jawab ka intezaar mat kijiye.",
    # No AI, or no answer
    "Genie has used up today's free AI quota and is back at 1:30 PM IST.": (
        "Genie ka aaj ka free AI quota khatam ho gaya hai. Woh 1:30 PM IST par wapas aayega."
    ),
    "You can still search, build your cart and order below.": (
        "Neeche aap ab bhi search, cart aur order kar sakte hain."
    ),
    "Genie is very busy right now.": "Genie abhi bahut busy hai.",
    "Please try again in a minute.": "Ek minute baad phir se try kijiye.",
    "Genie is not available right now.": "Genie abhi available nahi hai.",
    "Sorry, I couldn't finish that.": "Sorry, yeh poora nahi ho paya.",
    "Please try to say it in another way.": "Please doosre tareeke se kahiye.",
    "Sorry, I still can't do that.": "Sorry, yeh ab bhi nahi ho pa raha.",
    "You can change your cart on the cart page, and track or cancel an order in Your orders.": (
        "Cart aap cart page par badal sakte hain, aur order Your orders mein dekh ya cancel "
        "kar sakte hain."
    ),
    "You have used today's {n} messages.": "Aapke aaj ke {n} messages ho gaye.",
    "I'm back in {time}.": "Main {time} mein wapas aaunga.",
    "You can still tap dishes, order and track.": (
        "Aap ab bhi dishes tap, order aur track kar sakte hain."
    ),
    # The steps of an answer
    "Searching the menus...": "Menu dekh rahe hain...",
    "Reading the menu...": "Menu padh rahe hain...",
    "Changing your cart...": "Cart badal rahe hain...",
    "Looking at your cart...": "Cart dekh rahe hain...",
    "Checking your order...": "Order check kar rahe hain...",
    "Looking for your order...": "Order dhoondh rahe hain...",
    "Cancelling your order...": "Order cancel kar rahe hain...",
    "Working...": "Kaam chal raha hai...",
    "Searched the menus: found 1 dish for you": "Menu dekhe: aapke liye 1 dish mili",
    "Searched the menus: found {n} dishes for you": "Menu dekhe: aapke liye {n} dishes mili",
    "Searched the menus: nothing fits": "Menu dekhe: kuch sahi nahi mila",
    "Checked the menu: 1 safe dish": "Menu dekha: 1 safe dish",
    "Checked the menu: {n} safe dishes": "Menu dekha: {n} safe dishes",
    "Changed your cart: 1 item, ₹{n}": "Cart badla: 1 item, ₹{n}",
    "Changed your cart: {n} items, ₹{m}": "Cart badla: {n} items, ₹{m}",
    "Looked at your cart: 1 item, ₹{n}": "Cart dekha: 1 item, ₹{n}",
    "Looked at your cart: {n} items, ₹{m}": "Cart dekha: {n} items, ₹{m}",
    "Checked your order: ₹{n}": "Order check kiya: ₹{n}",
    "Your order is {status}": "Aapka order {status}",
    "Cancelled your order": "Order cancel kar diya",
    "Looked at the dishes on your list": "Aapki list ki dishes dekhi",
    "Looked at what I can offer you": "Dekha ki aapko kya de sakte hain",
    "Not ready to order yet": "Abhi order ke liye ready nahi",
    "Not added yet: you choose the dish": "Abhi nahi daala: dish aap chuniye",
    "Not changed: you choose the new dish": "Nahi badla: nayi dish aap chuniye",
    "That didn't work": "Yeh nahi ho paya",
    "Done": "Ho gaya",
}

LABELS = {
    "best rated": "sabse achhi rating",
    "cheapest": "sabse sasta",
    "fastest": "sabse jaldi",
}
NOT_FOR_THE_DIET = {
    "isn't vegetarian": "vegetarian nahi hai",
    "isn't Jain-friendly": "Jain-friendly nahi hai",
}
STATUS = {
    "placed": "place ho gaya hai",
    "accepted by the restaurant": "restaurant ne accept kar liya hai",
    "being cooked": "ban raha hai",
    "on its way": "raaste mein hai",
    "delivered": "deliver ho gaya hai",
    "cancelled": "cancel ho gaya hai",
}
# What may stand in the place of {words}. Anything else in it stays as it is.
PHRASES = {
    **LABELS,
    "with the spice level you asked for": "utni hi teekhi, jitni aapne maangi",
    "among the fastest that fit": "sabse jaldi aane wali",
    "at exactly your limit": "bilkul aapki limit jitni",
    "₹{n} under your limit": "aapki limit se ₹{n} kam",
    "within your {n} minutes": "aapke {n} minute ke andar",
    "for breakfast": "nashte ke liye",
    "for lunch": "lunch ke liye",
    "for this evening": "aaj shaam ke liye",
    "for dinner": "dinner ke liye",
    "for tonight": "aaj raat ke liye",
    "a restaurant rating of {n} or above": "restaurant ki rating {n} ya zyada",
    "delivery within {n} minutes": "{n} minute mein delivery",
    "a price of ₹{n} or less": "₹{n} ya kam price",
    "the spice level": "itna teekha",
    "less spicy": "kam teekha",
    "spicier": "zyada teekha",
    "cheaper": "sasta",
    "else": "aur",
    "light": "halki",
    "filling": "pet bharne wali",
    "heavy": "bhaari",
    "mild": "kam teekha",
    "spicy": "teekha",
    "sweet": "meetha",
    **{"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"},
    **{"six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"},
}
JOINERS = ((" and ", " aur "), (" or ", " ya "), (", ", ", "))

# One blank for each kind of value. A value never goes over the end of a sentence.
IN_ONE_SENTENCE = r"(?:(?![.?!:]\s)[^\n])+?"
BLANKS = {
    "n": r"\d[\d,]*(?:\.\d+)?",
    "m": r"\d[\d,]*(?:\.\d+)?",
    "k": r"\d[\d,]*(?:\.\d+)?",
    "time": r"\d+ (?:minute|hour)s?",
    "labels": rf"(?i:{'|'.join(LABELS)})(?:(?:, | and )(?:{'|'.join(LABELS)}))*",
    "notdiet": "|".join(NOT_FOR_THE_DIET),
    "status": "|".join(STATUS),
}
BLANK = re.compile(r"\{(\w+)\}")
# "1. Masala Dosa, ₹120. Spice 2, ..." has only facts, and the page reads them. The reason follows.
DISH_LINE = re.compile(r"\d+\. .+ Dish rated [\d.]+\.(?: |$)")
SENTENCE_END = re.compile(r"[.?!:]\s+")


def make_pattern(sentence: str) -> re.Pattern:
    parts = BLANK.split(sentence)  # text and names of blanks, in turns
    for place in range(0, len(parts), 2):
        parts[place] = re.escape(parts[place])
    for place in range(1, len(parts), 2):
        parts[place] = f"(?P<{parts[place]}>{BLANKS.get(parts[place], IN_ONE_SENTENCE)})"
    return re.compile("".join(parts))


@lru_cache(1)  # only a chat in Hinglish needs them
def patterns() -> list[tuple[re.Pattern, str]]:
    """The sentences with the most fixed words come first, so the best one wins."""
    in_order = sorted(SENTENCES, key=lambda one: -len(BLANK.sub("", one)))
    ends = r"(?=\s|$)"
    return [(re.compile(make_pattern(one).pattern + ends), SENTENCES[one]) for one in in_order]


@lru_cache(1)
def phrase_patterns() -> list[tuple[re.Pattern, str]]:
    return [(make_pattern(one), other) for one, other in PHRASES.items()]


def say_in(language: Language, text: str) -> str:
    """The same words in the person's language."""
    if language == "english":
        return text
    return "\n".join(in_hinglish(line)[0] for line in text.split("\n"))


def still_english(text: str) -> list[str]:
    """The sentences that have no Hinglish yet. For the tests."""
    return [one for line in text.split("\n") for one in in_hinglish(line)[1]]


def in_hinglish(line: str) -> tuple[str, list[str]]:
    done, missing, place = "", [], 0
    if facts := DISH_LINE.match(line):
        done, place = facts[0], facts.end()
    while place < len(line):
        for pattern, hinglish in patterns():
            if found := pattern.match(line, place):
                done += fill(hinglish, found)
                place = found.end()
                break
        else:
            end = SENTENCE_END.search(line, place)
            stop = end.end() if end else len(line)
            missing.append(line[place:stop].strip())
            done += line[place:stop]
            place = stop
        while place < len(line) and line[place].isspace():
            done += line[place] if not done.endswith(" ") else ""
            place += 1
    return done, [one for one in missing if one]


def fill(hinglish: str, found: re.Match) -> str:
    def value(blank: re.Match) -> str:
        name, words = blank[1], found[blank[1]]
        match name:
            case "words" | "names" | "labels":
                return in_words(words)
            case "notdiet":
                return NOT_FOR_THE_DIET[words]
            case "status":
                return STATUS[words]
            case "time":
                return words.replace("hours", "ghante").replace("hour", "ghante")
        return words

    text = BLANK.sub(value, hinglish)
    return text[:1].upper() + text[1:]


def in_words(words: str) -> str:
    """ "Peanut and tree nuts" is "peanut aur tree nuts"."""
    for pattern, hinglish in phrase_patterns():
        if found := pattern.fullmatch(words[:1].lower() + words[1:]):
            return BLANK.sub(lambda blank: found[blank[1]], hinglish)
    for joiner, hinglish in JOINERS:
        if joiner in words:
            left, right = words.rsplit(joiner, 1)
            return in_words(left) + hinglish + in_words(right)
    return words
