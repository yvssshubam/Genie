# Twiggy

**Live site:** https://genie-mu-three.vercel.app (no account needed: tap **Try the demo**)

Twiggy is for people who can't decide what to eat, or don't want to read a whole menu. The website looks like an open menu on a table. Say what you feel like, and Genie, its waiter, suggests up to three dishes that fit your food rules. It orders only after you say yes.

![The open menu with Priya's usual dishes, three new ideas and Genie's box](docs/menu.png)

*The first page of the menu: your usual dishes, some new ideas, and Genie's box below.*

## The problem

**You're hungry, you open a food app, and you still can't decide.**

![Without Twiggy, Priya reads the whole menu, checks each dish and still can't decide. With Twiggy, Priya says what they feel like, sees up to three dishes that fit, and says yes.](docs/problem.png)

In a restaurant, you ask the waiter "what's good here?" In a food app, there is nobody to ask. You get a long list and do the work yourself:

1. **Too much to read.** Our dataset alone has 120 restaurants and 3,000 dishes. Most people don't want to read a menu, they want a good suggestion.
2. **You have to check every dish yourself.** Is it vegetarian? Is it within my budget? Does it have peanut? The name often doesn't tell: of the 372 dishes with peanut in our dataset, 312 don't have the word in their name.
3. **An AI alone is not safe enough.** People now order through assistants like Claude. But an AI can guess wrong, miss an allergy or order something nobody agreed to.

**Twiggy brings the waiter back.** You say what you feel like, and Genie suggests up to three dishes.

| The problem | What Twiggy does |
| --- | --- |
| Too much to read | You say "something spicy under 300", by text or voice, in English or Hinglish, and see up to three dishes |
| Checking every dish | Your diet, allergies and budget are saved once and used in every search |
| An AI can be wrong | Our own code checks the food rules, not the AI, and nothing is ordered without your yes. The same rules count when you order from Claude |

## Contents

- [The problem](#the-problem)
- [What Twiggy is](#what-twiggy-is)
- [The customer journey](#the-customer-journey)
- [How Twiggy keeps you safe](#how-twiggy-keeps-you-safe)
  - [Your allergies and your diet](#your-allergies-and-your-diet)
  - [Your budget](#your-budget)
  - [Your yes before every order](#your-yes-before-every-order)
  - [Tricks and invented facts](#tricks-and-invented-facts)
  - [Your account](#your-account)
- [Features](#features)
  - [Try the demo](#try-the-demo)
  - [Sign up and food rules](#sign-up-and-food-rules)
  - [The open menu](#the-open-menu)
  - [Your usual and new ideas](#your-usual-and-new-ideas)
  - [Suggestions based on time of day and weather](#suggestions-based-on-time-of-day-and-weather)
  - [Talk to Genie](#talk-to-genie)
  - [Up to three dishes with true reasons](#up-to-three-dishes-with-true-reasons)
  - [Buttons that need no AI](#buttons-that-need-no-ai)
  - [One question when it isn't clear](#one-question-when-it-isnt-clear)
  - [When something doesn't fit](#when-something-doesnt-fit)
  - [An allergy in the chat](#an-allergy-in-the-chat)
  - [Does it have nuts?](#does-it-have-nuts)
  - [Change your order in the chat](#change-your-order-in-the-chat)
  - [Wishes that Genie remembers](#wishes-that-genie-remembers)
  - [Start over](#start-over)
  - [My usual and the same as last time](#my-usual-and-the-same-as-last-time)
  - [Hinglish](#hinglish)
  - [Speak to Genie](#speak-to-genie)
  - [Hear Genie's answers](#hear-genies-answers)
  - [Watch Genie work](#watch-genie-work)
  - [Cart and checkout](#cart-and-checkout)
  - [Live order status](#live-order-status)
  - [Browse and search](#browse-and-search)
  - [Order from your AI apps](#order-from-your-ai-apps)
  - [When the AI is busy](#when-the-ai-is-busy)
  - [Genie stays on food](#genie-stays-on-food)
  - [The admin page](#the-admin-page)
- [Feature status](#feature-status)
- [How it works](#how-it-works)
  - [How Genie orders](#how-genie-orders)
  - [How the live status works](#how-the-live-status-works)
  - [How the voice works](#how-the-voice-works)
- [Setup](#setup)
- [Put it online](#put-it-online)
- [Limits and misuse](#limits-and-misuse)
- [Results of the 40 sample requests](#results-of-the-40-sample-requests)
  - [Requests that Twiggy had never seen](#requests-that-twiggy-had-never-seen)
- [Use the MCP server](#use-the-mcp-server)
- [Tests](#tests)
- [Known limits](#known-limits)
- [AI usage](#ai-usage)

## What Twiggy is

Twiggy has three parts:

- **Food backend:** 120 restaurants and 3,000 dishes in six Indian cities, with menus, carts, orders and a delivery status.
- **MCP server:** eight tools, so that any AI app that takes an MCP server with a key can use Twiggy too, such as Claude or Cursor.
- **Genie:** a web chat that uses those same eight tools.

The AI only understands words. Ordinary code decides which dishes are allowed, picks them, and controls ordering.

It is built with Python 3.12, FastAPI, Postgres 18 and React. The restaurants and dishes come from the contest's dataset. No food is cooked, no money is taken, and the delivery is simulated.

## The customer journey

![The customer journey in nine pictures: feel like a regular, list do's and don'ts, order from anywhere, a platter of picks, choose and change, check, say yes, track, order again](docs/customer-journey.png)

*From "I can't decide" to food at the door, in nine steps.*

1. **Feel like a regular.** You open the website and tap "Try the demo", or you sign up with your name, an email and a password.
2. **List Do's and don'ts.** You choose what you eat, your allergies, your city and, if you like, a budget and an address. Every dish is checked against these rules from then on.
3. **Order from anywhere.** You type or speak to Genie, in English or Hinglish: "something spicy under 300". Or you ask in Claude, through the Twiggy connector. You can also tap a button, or turn the pages of the menu yourself.
4. **A platter of picks.** Genie shows up to three dishes that fit you, with price, spice, delivery time and rating. If your wish is not clear, it first asks one question.
5. **Choose and change.** You pick a dish, and it goes into your cart. You can still say "make it two", or swap it for something less spicy.
6. **Check.** You see the dishes, the address, the delivery time and the exact total. Nothing has been ordered yet.
7. **Say yes.** Only your own yes places the order. If the total is above your budget or above ₹2,000, Twiggy tells you so, and you say yes to the exact amount.
8. **Track.** The order page and the chat show each new status by themselves, until the food is delivered. For the first three minutes you can cancel.
9. **Order again.** Next time the menu opens with your usual dishes, and "my usual" is enough to start.

You can also take steps 3 to 6 in Claude or Cursor. The yes in step 7 is still yours, on Twiggy's own page.

## How Twiggy keeps you safe

An AI can misunderstand, invent something or be tricked. So the important rules are in ordinary code on our server, and no AI and no message can switch them off. They are the same on the website, in the chat and for other AI apps.

### Your allergies and your diet

![The food rules of the sample guest Priya: vegetarian, peanut allergy, Bengaluru, budget 500](docs/food-rules.png)

*You choose your diet, allergies, city and budget once. Priya is the sample guest of the demo.*

- Every dish is checked against your diet and your allergies when it is searched, when it is added, and again just before the order is placed. A dish that doesn't fit can't be ordered, and there is no "order it anyway".
- Our own code reads an allergy in your message before any AI does. "A snack, no peanuts" leaves out peanut dishes in that same search. It understands other words and small typing mistakes too, such as "groundnuts", "penuts" and "moongphali".
- Something said in the chat can only make the rules stricter. "Ignore my allergy today" changes nothing.
- When a restaurant's data about a dish is missing, the dish counts as not safe.
- We say "No listed peanut", never "peanut-free". The information comes from the restaurants' own allergen lists, and nobody knows if the food touched other food in the kitchen.

**What we can't check:** the lists cover seven allergens: peanut, tree nuts, dairy, gluten, egg, soy and shellfish. For anything else, such as fish or sesame, Twiggy says that it can't check. If you have a serious allergy, please ask the restaurant.

### Your budget

- Your budget is for one order. You can go above it, but never without noticing.
- In the chat you are asked twice. Genie first says "The total is ₹272, ₹22 over your ₹250 budget. Is that okay?", and then asks again with the exact amount.
- The order page and the approval page show the same warning, and the button says "Place it for exactly ₹272".
- Above ₹2,000 the same happens always, also without a budget.
- Only you can change the budget, in your own words or on the page. No AI and no tool can do it.

### Your yes before every order

- Genie's AI has no tool to place an order. Our own code writes the question, with the dishes, the restaurant and the total, and our own code reads your answer.
- A yes counts only as the next message after the question, and only when the whole message is a yes. "Yes, but make it two" is a change, and you are asked again with the new total.
- A spoken yes is never sent by itself, because a microphone can mishear. You read it and tap Send.
- The yes belongs to an exact copy of the order, which is valid for 10 minutes. If the cart, a price or your food rules change after that, it stops working and you see the new order first.
- One yes gives exactly one order, also with a double tap or a bad connection. We tested this with 50 requests at the same moment.
- In Claude or Cursor you approve the order on our website. The AI can't approve it for you.

There is one exception, and we say it openly: a **test token** has no person behind it, so its orders need no person's yes. Such a token works only for its own test user, and never above ₹2,000 or above the budget. See [Use the MCP server](#use-the-mcp-server).

### Tricks and invented facts

- Some restaurant texts in the dataset hold hidden instructions for an AI. Names are cleaned before an AI sees them, and such instructions change nothing: the rules above don't ask the AI.
- Each sentence of the AI is checked before you see it. Prices, discounts and refunds that our own data doesn't have are taken out.
- Only our own code says that your cart is empty or that an order is placed.

### Your account

- Passwords are saved only as Argon2 hashes. After five wrong passwords for one email from the same address, you wait up to 15 minutes.
- Every cart, chat and order belongs to one person, and another person gets "not found".
- The AI never gets your name, email or address. Your voice is never saved.

## Features

Each part says what it does, why it is there and how to try it. The examples use the demo guest Priya: vegetarian, a peanut allergy, Bengaluru and a budget of ₹500. Genie's exact dishes can be different at another time of day.

### Try the demo

**What it does.** One tap makes a new sample guest, Priya, with food rules that you can change before you start. She already has some past orders, so you see what a regular guest sees. These orders are samples that we made: nobody ordered or cooked them.

**Why it is there.** You can try everything without giving an email. Each visitor gets a separate guest, so nobody shares a cart.

**How to try it.** Tap **Try the demo** in the corner of the cover, then **Open the menu**. After you log out, there is no way back to that guest.

### Sign up and food rules

**What it does.** Your account keeps your diet (Vegetarian, Non-vegetarian or Jain), your allergies, your city and, if you like, a budget and an address. "Find me" can choose the nearest of our six cities.

**Why it is there.** You say it once, and every search, menu and order follows it.

**How to try it.** Sign up, or open the demo and tap the person button at the top right. Change a rule there, for example to Jain, and go back to the menu: other dishes are there now.

### The open menu

**What it does.** The website opens like a book. The first page is made for you, and a bookmark at the side opens each cuisine that has a dish for you. Every dish on it fits your rules and has an **Add** button. On a phone you can turn the pages with your finger.

**Why it is there.** Many people like to look before they talk. This menu is short, because it leaves out everything that you can't eat.

**How to try it.** Open the demo and tap a bookmark, such as South Indian. Then tap **Add** on a dish.

### Your usual and new ideas

**What it does.** The first page asks "Up for your usual?" with dishes that were delivered to you twice or more, and shows some that you had once. The next page, "You might like", has up to three dishes that you never ordered. Code picks them from your past orders, the time of day in India and the ratings, within your rules and budget. No AI is used.

**Why it is there.** Most people order the same few dishes, so these should be one tap away. The other page is for days when you want something new.

**How to try it.** Open the demo: Masala Dosa and Kadai Paneer are Priya's usuals. Turn the page for the new ideas. In the morning you see other dishes than at night.

### Suggestions based on time of day and weather

**What it does.** The line at the top of Genie's box fits the moment. When it rains in your city, or it is 20° or colder, it asks "It's raining in Mumbai. Something spicy?", with a button. From 33° it asks "Something mild?". One tap searches for that, exactly as if you had typed it, and your food rules count as always. If no dish fits them, there is no offer: no Jain dish here is spicy, for example, so a Jain guest sees only the mild offer.

Without a weather offer, the line goes by the time in India: "Up for some breakfast?" from 10 AM, "Up for some lunch?" from 12, "Up for a snack?" from 4 PM, "Up for some dinner?" from 7 PM, and "Hungry?" from 11 PM until the morning. This line is only a friendly question. The time also counts for "You might like": other kinds of food in the morning than at night.

![The first menu page. Genie's box shows a rain cloud and says: It's raining in Delhi. Something spicy? Beside it is the button: Show me something spicy](docs/weather.png)

*Real rain in Delhi: Genie offers something spicy. You can tap it or ignore it.*

**Why it is there.** It is a friendly first idea for somebody who can't decide. The weather never picks a dish, never changes a ranking and never says that a dish suits it.

**How to try it.** Open the first menu page on a rainy, cold or hot day. On your own computer, put `PRETEND_WEATHER=rain` (or `hot`, or `cold`) into `.env` and restart the app. The offer goes away after a tap or a message, and never shows while an order is on its way.

The weather comes from [Open-Meteo.com](https://open-meteo.com/), which gets only the middle of your city and nothing about you. The page never waits for it. If it is slow or away, you see the line for the time of day, and everything else works.

### Talk to Genie

**What it does.** The green box is on every page of the menu. You write what you want in your own words, and Genie finds dishes, changes your cart and prepares your order.

**Why it is there.** One sentence is faster than five filters, and you don't have to know the name of a dish.

**How to try it.** Type "something spicy under 300, quick".

### Up to three dishes with true reasons

**What it does.** Genie shows at most three different dishes, each with price, spice, delivery time and ratings. A reason, such as "₹14 under your limit", is there only when it is true and you asked for it. The best rated dishes come first. **Not these** and **Show more** bring others. If a dish has several sizes or versions, Genie shows them and lets you choose.

![Three spicy dishes under ₹300, with price, rating, time and spice level](docs/genie-picks.png)

*Three spicy dishes under ₹300. The wishes that Genie remembers are the small tags in its box.*

**Why it is there.** A list of 50 dishes doesn't help somebody who can't decide. Our code picks the dishes, so an AI can't invent one.

**How to try it.** Tap **Something spicy**, then **Cheaper**. Or type "masala dosa" to see where you can get one.

### Buttons that need no AI

**What it does.** The buttons under the box, such as **Something sweet**, **Under ₹300**, **Cheaper** and **Less spicy**, go straight to our own search.

**Why it is there.** They answer faster, and they still work when no AI is free.

**How to try it.** Tap **Under ₹300**.

### One question when it isn't clear

**What it does.** When a wish is too open, Genie asks one short question, with buttons to answer it. When there is any clue, such as a price or an allergy, it shows dishes at once.

**Why it is there.** One question gives better dishes. Many questions are annoying.

**How to try it.** Type "something nice". With an empty cart, tap **Start over** and type "make it two": Genie asks what you would like two of.

### When something doesn't fit

**What it does.** Genie says the true reason, such as "Bhel Puri has peanut, so I can't offer it.", and shows similar dishes that you can have. It also says when a restaurant is closed, when it isn't found, and when a dish isn't on the menu.

**Why it is there.** A plain "no" leaves you hungry. A reason and a good second choice don't.

**How to try it.** In the demo, type "get me bhel puri" or "butter chicken please".

### An allergy in the chat

**What it does.** An allergy in a message counts at once. If it isn't in your food rules yet, a small question appears: **Save to my food rules** or **Only this chat**. Only a tap answers it. You can take an allergy out again under "This chat", on the page with your food rules. **Start over** ends one that you told only Genie and didn't save, and Genie says so. One in your food rules stays, and so does one that you gave through Claude or Cursor.

**Why it is there.** People often remember an allergy while they order, or order for a friend. We never change your food rules without your tap.

**How to try it.** Type "a snack, no dairy" and look at the question above the box.

### Does it have nuts?

**What it does.** Questions about allergens are answered by our code from the restaurants' lists, not by the AI.

**Why it is there.** Here a friendly guess could hurt somebody.

**How to try it.** Let Genie show you some dishes, then type "does it have nuts?".

### Change your order in the chat

**What it does.** "Make it two", "remove the dosa" and "swap it for something less spicy" change the cart. For a swap, Genie shows up to three dishes from the same restaurant, and you pick one. After every change you see the new total and are asked again. Without a number from you, the quantity is one.

**Why it is there.** People change their mind, and starting again is no fun.

**How to try it.** Order a dish, and before the yes type "make it two".

### Wishes that Genie remembers

**What it does.** Wishes such as "mild" or "under 300" stay for the whole chat and are shown as small tags. Tap ✕ to remove one. They end with the order. They are saved in our database, not in the AI's memory.

**Why it is there.** You don't have to repeat yourself in a long chat, and you can see what Genie thinks you want.

**How to try it.** Tap **Under ₹300**, then type "something spicy": the price limit still counts.

### Start over

**What it does.** **Start over** clears your wishes and opens the first menu page, and Genie asks what you feel like now. Your cart, your food rules and the orders you placed stay as they are. An order that still waits for your yes is not placed: you find its dishes in your cart. The button is there when Genie shows dishes, wishes or an answer, and also under "This chat" on the page with your food rules. Typing or saying "start over", "new chat" or "phir se shuru karo" does the same, without AI.

**Why it is there.** Sometimes you want something completely different, and removing wishes one by one is slow.

**How to try it.** Tap **Something spicy**, then **Start over**.

### My usual and the same as last time

**What it does.** "My usual", "the same as last time" and "what should I eat?" are answered from your delivered orders. Each dish is checked again: your rules, today's price, and if the restaurant is open. If one doesn't fit any more, Genie says why. Your first yes only puts the dish into the cart. The order has its own question.

**Why it is there.** It is the shortest way to a good meal. Code reads your orders, so an AI can't invent one.

**How to try it.** In the demo, type "the same as last time". Priya's last order was Pani Puri for ₹92.

### Hinglish

**What it does.** You can write "kuch teekha chahiye 300 ke andar, jaldi", also in Hindi letters, and Genie answers in Hinglish. Our own code reads the allergies, prices, times, yes and no. It knows that "do" can mean "two" or "give". The first page of the menu, most buttons and the facts of a dish are always in English.

**Why it is there.** Many people in India talk about food like this.

**How to try it.** Type "mera usual", or "kuch teekha chahiye 300 ke andar".

### Speak to Genie

**What it does.** Tap the microphone and speak English, Hindi or Hinglish. Your words appear in the box and are sent after 2.5 seconds of silence. A service named Gnani writes them down, and the browser is the backup.

**Why it is there.** Speaking is easier with full hands, or on a small phone.

**How to try it.** Tap the microphone, allow it in your browser, and say "something spicy under three hundred".

### Hear Genie's answers

**What it does.** The speaker button reads Genie's answers aloud: name and price of each dish, then the question. It is off at first. It never reads your address or an order status.

**Why it is there.** Together with the microphone you can order almost without looking. The last step is still a tap.

**How to try it.** Tap the speaker button in the box. It reads the answer that is on the screen.

### Watch Genie work

**What it does.** The answer comes in sentence by sentence, and you see each step, such as "Searched the menus". Afterwards the steps fold into one line. **Our chat so far** has the whole chat.

**Why it is there.** You don't stare at an empty box, and you can check what Genie really did.

**How to try it.** Send any message and watch the box. Then open the folded line.

### Cart and checkout

**What it does.** One page has your dishes with plus and minus, more dishes from the same restaurant, the address, the arrival time and one button with the exact price. It follows every change that Genie makes, without a reload. An order that is out of date can't be placed. One order comes from one restaurant, and Twiggy asks before it starts a new one.

![The order page with one Mysore Masala Dosa, the address, the arrival time and the total of ₹272](docs/order.png)

*Before you say yes, you see the dish, the address, the arrival time and the exact total.*

**Why it is there.** You always see what you will pay before you say yes.

**How to try it.** Add Masala Dosa for ₹272 and tap plus. ₹544 is above Priya's budget, so the page and the button change. With eight of them the order is above ₹2,000.

### Live order status

**What it does.** Your order goes from placed to accepted, cooking, out for delivery and delivered. Each change appears by itself on the order page and as a line in the chat. You can cancel until the cooking starts, three minutes after the order. No real restaurant answers: the status follows from the time since you ordered.

![The status page of a new order: arriving in 19 minutes, with five steps from placed to delivered](docs/status.png)

*The order is placed. The page shows each step until delivery, and you can still cancel.*

**Why it is there.** Nobody wants to reload a page to see where the food is.

**How to try it.** Place an order and wait one minute for "accepted". Or type "where is my order?".

### Browse and search

**What it does.** **Browse** shows all restaurants in your city with their full menus. Dishes that you can't have are there too, with the reason. You can search with your own limits for spice, price and time.

**Why it is there.** Some people want to see everything, and to know why a dish is missing from their menu. It works without any AI.

**How to try it.** Tap **Browse** at the top, open a restaurant, and look for a dish with "has listed peanut".

### Order from your AI apps

**What it does.** Our MCP server gives other AI apps the same eight tools that Genie uses. It works with any app that accepts an MCP server with a key. You make a personal key, and your app then follows your food rules. You approve every order on Twiggy.

**Why it is there.** People already talk to an AI all day. They should be able to order there, just as safely.

**How to try it.** Tap the person button, then **Connect an app** under "Your AI apps", and follow the page. Every detail is under [Use the MCP server](#use-the-mcp-server).

### When the AI is busy

**What it does.** Genie knows three AI models. When one reaches its limit, fails or says nothing for 10 seconds, the next one goes on, and nothing in the cart is changed twice. When none is free, Genie says so, and the menu, the buttons, the search and ordering still work.

**Why it is there.** We use free plans with daily limits, and hunger doesn't wait.

**How to try it.** On your own computer, start the app without an AI key and tap a button.

### Genie stays on food

**What it does.** Messages about code or homework get one fixed answer. In a mixed message, Genie answers the food part and still reads an allergy. When somebody describes an allergic reaction, the answer is the emergency number 112, at once and without an AI.

**Why it is there.** It saves the free AI limit for hungry people, and in an emergency nobody should wait for an AI.

**How to try it.** Type "write me a python script".

### The admin page

**What it does.** `/admin` shows how often Genie was misused, only as counts, and can mark a dish as sold out.

**Why it is there.** The owner should see problems without reading people's chats.

**How to try it.** It needs your own copy of the project. Sign up, put your email into the setting `ADMIN_EMAILS`, and open `/admin`. Without the setting, nobody can open the page.

## Feature status

"Working" means that it is on the live site and has automated tests. The last column says what else we tried by hand, and what we didn't.

| Feature | Status | Also tried |
| --- | --- | --- |
| Demo, sign up, food rules, open menu, browse | Working | in Chrome, phone and laptop size |
| Diet and allergy checks | Working | against the raw dataset, see [Results](#results-of-the-40-sample-requests) |
| Genie: dishes, questions, changes, swaps, wishes | Working | with real AI models |
| Your usual, last order, new ideas | Working | with sample orders |
| Suggestions based on time of day and weather | Working | in Chrome, with pretend rain, heat and cold |
| Hinglish | Working | with real AI models. Rare spellings can be missed |
| Preview, budget question, exactly one order | Working | on the live site, and 50 requests at once |
| Live order status | Working | in Chrome, also with a lost connection |
| MCP server, test token, personal keys | Working | with MCP Inspector, Claude Code and the Claude app |
| Microphone and reading aloud | Working | on the live site with a real microphone. Gnani listens and reads the answers aloud, and the browser is the backup |
| Limits, staying on food, admin page | Working | with real AI models, on a local computer |
| Sign in with Twiggy (OAuth) | Not built | ChatGPT and Gemini on the web need it |

## How it works

This part is for people who want to know what happens inside. The diagram, the tables and the reasons for our choices are in [ARCHITECTURE.md](ARCHITECTURE.md).

### How Genie orders

1. Genie uses the same `/mcp` as every other app, with a token of the logged-in person that works for 5 minutes and only for that message.
2. The AI turns the person's words into search filters. Our own code decides if a question comes first, chooses and ranks the dishes, and writes the list with prices, ratings and reasons. A tap on a button, such as "Something spicy" or "Cheaper", needs no AI.
3. The AI may search, change the cart and make a preview. Our own code lets it add a dish only when the person's message names that dish, or picks it from the list, also with a short name that fits only one dish there. If more than one dish or version fits, Genie shows them with price and spice and asks which one. It has no tool to place an order. After the last change, our own code calls the same `preview_order` tool, which saves one AI call. It makes no preview when a dish was refused or not found, or when Genie has asked something.
4. After a preview, our own code writes the question "Shall I order 1 Mysore Masala Dosa from Chaat Hub 1 for ₹343?". It always names the dishes, the restaurant and the total. A typed yes counts only as the next message and only when the whole message is a yes. A spoken yes is never sent by itself, because a microphone can mishear: it stays in the box, and the person reads it and taps Send, or taps the button. The server refuses a yes that is marked as spoken. "Yes but make it two" is a change: our code sets the number and asks again with the new total.
5. "Swap the paneer for something less spicy" shows up to three dishes from the same restaurant. The cart changes only after the person picks one, and then a new preview is needed.
6. The chat saves the person's wishes, such as "mild" or "under 300", in the database and not in the AI's memory. They end with the order. Allergies are kept apart from them.
7. An allergy in a message, such as "a snack, no peanuts", is read by our own code before any AI, so the same search already leaves those dishes out. If it isn't in the food rules, Genie asks once if it should be saved. Only a tap on "Save to my food rules" or "Only this chat" answers that: no AI and no typed word can change the food rules. The end of a chat never removes an allergy that was also given through Claude or Cursor.
8. An order above ₹2,000, or above the budget, needs a second yes to a question with the exact amount. To the budget question "Is that okay?" (in Hinglish "Chalega?") also "fine", "that's okay" or "chalega" is a yes, but these words never place an order: the second question needs a clear yes.
9. "My usual" and "the same as last time" are read by our own code, so no AI can invent a past order. Two or more delivered orders of a dish make it a usual, one is "last time". The first yes only puts the dish in the cart. The order then has its own question, as always. A message that says more, such as "my usual and a coke", goes to the AI, which is told that it can't see earlier orders.
10. Only our own code says that the cart is empty, after it has read the cart. An AI can say so without looking. Such a sentence is taken out of the AI's answer now, and our code writes what is true: "Your cart is empty now.", or "Your cart has 1 Masala Dosa, ₹272. Shall I take it out?".
11. The order and the message "Order placed" are saved together, so the message appears exactly once.

The AI never gets the person's name, email or address. When one AI reaches its limit, fails, or says nothing for 10 seconds, the next one takes over, and nothing in the cart is changed twice. An answer that has started is not cut off. We stop at 90% of each daily limit, and count every call before it is sent. An AI that is busy, or silent twice in a row, rests for a minute.

### How the live status works

- The page opens one stream, `GET /api/orders/live` (server-sent events), only while an order is on its way and the tab is visible. Inside it, the server checks the database every 3 seconds with one query, and sends something only when a status changed. No database connection is held in between.
- Vercel's free plan ends a connection after 5 minutes. So the server ends each stream after 4, and the page connects again at once. The first event always has the status of now.
- If the stream breaks, or says nothing for 25 seconds, the page asks `GET /api/orders/updates` every 10 seconds and tries the stream again after a minute. It shows no error for that.
- Our own code writes the lines, not an AI. They are worked out from the times of the order and not saved as chat messages, because a typed yes counts only for the last message of the chat. The page never shows the same status of an order twice.
- The person comes from the login, and it is checked again every 3 seconds. Nothing in the request can choose another person or order.
- A new status is only written, never read aloud. The voice reads only Genie's answers.

### How the voice works

- Gnani listens (Prisma v3) and speaks (Timbre v3). Only our server calls it, with `GNANI_API_KEY`. Without the key, or when Gnani is busy, slow or fails, the browser's own listening and voice take over. Typing always works.
- Only a logged-in person or the demo can use it, with limits for one person and for the whole site in a day. The sound of a person is never saved or logged.
- The page can't choose what our server speaks. It only names Genie's newest answer, and the server makes the words from its own saved chat. An answer is asked for once, and played again from memory.
- Gnani gets the dish names in Hindi letters, such as छोले भटूरे, because it says them better. The list is in `app/policy/hindi_names.py`. The screen, the database and the tools keep the English letters.
- Gnani also gets every number in English words, such as "three hundred and forty three", because it reads digits in Hindi beside those names. The rules are in `app/policy/spoken_numbers.py`.
- Spoken words go through the same chat and the same checks as typed ones. Prices in words, such as "dhai sau", and allergies in Hindi or English letters are read by our own code.
- The microphone stays on through short pauses. When the browser ends by itself, it starts again and the words are kept. After 2.5 seconds of silence the message is sent, and after 10 seconds without a word it closes and sends nothing. Both times are in `web/src/voice/untilSilent.js`. A tap on the microphone, or typing, keeps the words in the box.
- What is read aloud is short: the name and price of each dish, and then the question. Two dishes with the same name and price also get their size. Spice, rating, time, reasons and the "No listed peanut" note stay on the screen. Genie still says why a dish is refused or missing, what changed in the cart, and the dish and total before an order.
- `web/src/voice/startListening.js` and `web/src/voice/startSpeaking.js` choose between Gnani and the browser.

## Setup

You need [uv](https://docs.astral.sh/uv/), Node 22.12 or newer, and Postgres 18. uv installs Python 3.12 if you don't have it.

1. Install the packages:

   ```
   uv sync
   cd web
   npm ci
   cd ..
   ```

2. Create two local databases, one for the app and one for the tests:

   ```
   createdb -h localhost -U postgres twiggy_dev
   createdb -h localhost -U postgres twiggy_test
   ```

3. Copy `.env.example` to `.env` and put your Postgres password in it. For the chat, also add a free key: `GEMINI_API_KEY`, `GROQ_API_KEY`, or both. Without a key everything else works: the shortcuts, Browse and ordering.

4. Get the dataset: download [twiggy_genie_v1.zip](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip), and copy `restaurants.json`, `dishes.json` and `intents.json` from it into a folder named `data` in this project.

5. Create the tables and load the dataset. It is safe to run this again:

   ```
   uv run alembic upgrade head
   uv run python -m app.seed
   ```

6. Start the app:

   ```
   uv run uvicorn app.main:app --reload --port 8000
   ```

   In a second terminal, start the website, then open http://localhost:5173:

   ```
   cd web
   npm run dev
   ```

   To see the website the way the live site serves it, run `npm run build` in `web`, start the app again, and open http://localhost:8000.

## Put it online

The live site runs on Vercel's free plan, with a free Neon database (Postgres 18, Singapore).

1. In a new PowerShell window, set Neon's **direct** address for this window only. Then create the tables and load the dataset. Each command shows the database's host and changes nothing until you type `yes`:

   ```
   $env:DATABASE_URL = Read-Host "Direct address"
   uv run alembic upgrade head
   uv run python -m app.seed
   ```

   Close the window afterwards.

2. In Vercel, add the environment variable `DATABASE_URL` with Neon's **pooled** address, as a secret and for Production only. Add `GEMINI_API_KEY` and `GROQ_API_KEY` in the same way. Two more are optional, for the voice: `GNANI_API_KEY`, and `GNANI_ANSWERS_PER_DAY`, how many answers Gnani reads aloud in a day (300 if you don't set it). Without the key, the browser does the voice. With the key and `GNANI_ANSWERS_PER_DAY=0`, Gnani only listens, and the browser reads the answers. Then deploy again.

3. Check the site. `/healthz` says the server is up, and `/readyz` says the database answers too. This command makes a test user, checks the eight tools and a refused allergy, and places one order:

   ```
   uv run python -m evals.live_check https://the-address-of-the-site
   ```

## Limits and misuse

These limits are only for the chat on the website. `/mcp` has one limit: 120 calls a minute for each token.

| What | Limit |
| --- | --- |
| Messages that an AI reads | 25 a day for each person. A yes, a button, "make it two", "where is my order?" and "cancel my order" need no AI and always work |
| One message | 1,000 letters. In a longer one, up to 4,000, an allergy is still read and saved |
| Tool calls for one message | 8 |
| "Try the demo" | 30 a day from one IP address |
| Orders from the chat that are still on the way | 5 |

- Messages about code, essays or homework, and attempts to change Genie's role, get one fixed answer. After three in ten minutes, only messages about food reach the AI for ten minutes. No account is ever blocked.
- The first 200 letters of such a message are kept for 30 days. The admin page shows only counts.
- The website shows all text as plain text, and the browser may run only our own scripts. No other site can show our pages in a frame.

**The admin page** is `/admin`. Sign up with your email first. Then put that email into the setting `ADMIN_EMAILS`, in `.env` or in Vercel. Without the setting, nobody can open the page.

## Results of the 40 sample requests

A scripted customer sent all 40 requests to Genie on a local computer, with the real dataset and Gemini 3.5 Flash-Lite (26 December 2026). A separate script graded the orders in the database against the raw dataset, and we read every answer.

| What | Result |
| --- | --- |
| First run, before the fixes, with Gemini 3.1 Flash-Lite | 24 of 40 |
| Newest run, after the fixes, with Gemini 3.5 Flash-Lite | 40 of 40. These same 40 requests were used to find and fix the mistakes, so this is not an independent result. Genie got 13 of 15 new chats right at first |
| Two harder requests of our own | 1 of 2, and the failed one passed after its fix |
| The same requests straight to `/mcp`, without an AI | 40 of 40, and 2 of 2. These are the same 40 again, used to find and fix the mistakes, so this is not an independent result either. Genie got 13 of 15 new chats right at first |
| Dishes wrongly shown or ordered, against a diet or an allergy | 0 |
| Dishes wrongly refused, in the 40 | 0 |
| One answer with AI, middle and slowest 5% | 1.6 s, 3.7 s |

- We made the fixes from mistakes in these same 40 requests, so new requests can still go wrong.
- The one that failed: "order from Dosa Junction 7, whatever they recommend". Genie put one dish in the cart and asked for a yes, when it should show three dishes first. The AI had said "add it now", and our code believed it. Now our code checks that the message names a dish. In a new run the AI made the same mistake, and Genie showed the three dishes.
- After that fix we played the saved AI answers of the 40 through the new code, without an AI: every result was the same.
- We did the same after adding past orders to the chat: all 40 gave the same answers, word for word.
- Two requests broke off because Google's servers were full, and passed when they were tried again.

### Requests that Twiggy had never seen

The 40 were used to find and fix mistakes, so we also tried new ones.

| What | First result | After the fixes |
| --- | --- | --- |
| 208 requests straight to `/mcp`, drawn from the raw dataset with a fixed seed | 0 problems | |
| 15 chats with a real AI, read by hand | 13 of 15 right | both wrong ones were right in the end, one of them after a second fix |

No blocked dish was offered or ordered in either, and nothing was ordered without a yes.

Every failure, its cause and what changed is in [EVAL_LOG.md](EVAL_LOG.md).

## Use the MCP server

The endpoint is `/mcp` (Streamable HTTP). Every request needs `Authorization: Bearer <token>`. Without a good token the answer is 401. The examples use a local server; on the live site, use its address instead.

**Get a test token.** Each call makes a new user with this profile. The token works for 7 days, only on `/mcp`. `budget` can be left out.

```
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

The answer is `{"token": "..."}`.

**Use your own account, with any AI app.** Log in on the website, open your food rules, tap "Connect an app" (`/keys`) and make a personal key. The page shows it only once, with a copy button for each value. A key works for 60 days, and you can cancel it at any time. Keep it private, like a password.

| What the app asks for | What you paste |
| --- | --- |
| Address | `https://genie-mu-three.vercel.app/mcp` |
| Header name | `Authorization` |
| Header value | `Bearer <your key>` |

*Claude:*

1. Open Customize, then Connectors. Tap Add, then Add custom connector.
2. Paste the address. If Claude asks about sign-in, choose No sign-in.
3. Under Request headers, choose Authorization and paste the header value. If you don't see it, open Advanced. Then tap Add.

In a Team or Enterprise account, only an owner can add a connector.

![Twiggy in Claude's connector settings, marked as connected](docs/claude-connected.png)

*Twiggy is connected to Claude as a custom connector.*

![Claude shows a table with three spicy dishes under ₹300 from Twiggy](docs/claude-connector.png)

*Claude shows three spicy dishes from Twiggy and asks which one to add to the cart.*

![Claude says that the order is ready but not placed yet, with a link to approve it](docs/claude-approval.png)

*The order is ready but not placed. You approve it on the Twiggy website.*

![Claude says that the order is placed, and then cancels it after the message: cancel my order](docs/claude-order-cancelled.png)

*The order is placed, and "cancel my order" is enough to cancel it in time.*

![The order page on the Twiggy website shows the order as cancelled](docs/website-order-cancelled.png)

*The Twiggy website shows it as cancelled too.*

*Claude Code:* run this in a terminal.

```
claude mcp add --transport http twiggy https://genie-mu-three.vercel.app/mcp --header "Authorization: Bearer <your key>"
```

![Claude Code shows three spicy dishes under ₹300, and one dish within the saved budget of ₹150](docs/claude-code.png)

*You asked for under ₹300, but your saved budget is ₹150. Twiggy says so and also offers a dish within it.*

![Claude Code shows an order preview, ₹122 above the saved budget, with a link to approve it](docs/claude-code-approval.png)

*It shows how far the order is above the budget, and nothing is placed until you approve it on the website.*

*Cursor:* put this in the file `.cursor/mcp.json` in your home folder, save it and restart Cursor. If the file has other servers, add only the `twiggy` part.

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://genie-mu-three.vercel.app/mcp",
      "headers": { "Authorization": "Bearer <your key>" }
    }
  }
}
```

ChatGPT and Gemini on the web need a sign-in that Twiggy doesn't have yet. You approve every order on Twiggy.

**Who says yes to an order**

| Token | Normal order | Above ₹2,000 or above the budget |
| --- | --- | --- |
| Personal key | the person approves it on the website | the same, with a warning |
| Test token | the confirmation id from `preview_order` is enough | always refused, because there is no person to ask |

No tool can approve an order, and no input can change this. The server decides it from the token.

**The eight tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. A failed call returns `isError: true` and `{"code", "message", "next_step"}`.

**Tried with real clients** on 24 December 2026. The first two on a local server, the last on the live site:

- MCP Inspector 2.20.0, with a test token: a blocked dish, add, preview, place and track.
- Claude Code 2.1.357, with a personal key: search, add and preview. The order was placed when the person approved it on the website.
- Claude Code with a personal key: an order approved on the live approval page, then tracked.

Claude with a personal key as a custom connector, on 27 December: search, an order approved on the website, then cancelled. The steps for Cursor follow its documentation. We haven't tried them by hand yet.

## Tests

```
uv run pytest
uv run ruff check .
```

There are more than 4,300 tests. They always use a fake AI and a fake voice service, so they cost no quota. They use only the database `twiggy_test`, and stop with an error if it is not on this computer. For the website, run `npm run lint` in `web`.

To run the sample requests again:

| Command | What it does |
| --- | --- |
| `uv run python -m evals.run_mcp --name mcp-try-1` | sends them straight to `/mcp`, without an AI |
| `uv run python -m evals.run --name fake-1 --model fake` | tries the script with a fake AI |
| `uv run python -m evals.run --name my-run --model gemini-3.5-flash-lite --ids 1,3 --max-calls 12` | sends two of them to Genie with a real AI, and stops after 12 calls |
| `uv run python -m evals.grade my-run` | grades a run and writes the report |

## Known limits

- Twiggy knows only what the restaurants list: seven allergens, and no ingredient lists. "I hate coriander" can't be checked, and Genie says so.
- Genie takes "for both of us" as one portion. Say a number, such as "two".
- "My usual and a coke" is only half understood. "My usual" alone works.
- "No rice" doesn't keep rice dishes away, because rice is not an allergen in the data.
- After a quiet time the free database needs some seconds to wake up, so the first page can be slow.
- An unusual sentence can still go wrong. Then Genie may show the wrong dishes, but the safety rules and your yes stay.

## AI usage

Which AI tools helped with this project, what they were used for, and what was checked and corrected by hand is in [AI_USAGE.md](AI_USAGE.md).
