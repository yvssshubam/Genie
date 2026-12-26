# Twiggy

**Live site:** https://genie-mu-three.vercel.app

**Status: in progress.** This page is updated as each part starts working.

Twiggy is for people who can't decide what to eat, or don't want to read a whole menu. The website looks like an open menu on a table. Say what you feel like, and Genie, its waiter, suggests up to three dishes that fit your food rules. It orders only after you say yes.

## The three parts

- **Food backend:** restaurants, menus, carts and orders for six Indian cities.
- **MCP server:** eight tools, so that assistants such as Claude or Cursor can use Twiggy too.
- **Genie:** a web chat that uses those same eight tools.

The AI only understands words. Ordinary code decides which dishes are allowed, picks them, and controls ordering.

## Built with

Python 3.12, FastAPI, Postgres 18 and React.

## What works today

| Part | Status |
| --- | --- |
| App, health check and first page | working, also on the live site |
| Restaurants and dishes in the database | working, also on the live site |
| Sign up, log in, profile setup, food rules and delivery place | working, also on the live site |
| Safety rules: is this dish allowed for this person? | working; menus and search use them |
| The open menu: it opens like a book, with a first page made for you, a bookmark for every cuisine that has a dish for you, and an Add button on every dish that fits | working on a local computer |
| "Try the demo": a new sample guest for each visitor, with food rules you can change | working on a local computer |
| After log in, page 1: "Up for your usual?" (delivered twice or more) and dishes you had once, only when you can order them now | working on a local computer |
| After log in, page 2: "You might like", up to three dishes you never ordered. Code picks them from your past orders, the time of the day in India and the ratings, within your food rules and budget. No AI is used | working on a local computer |
| "My usual", "the same as last time" and "what should I eat?" in the chat, also in Hinglish. Our own code finds the dishes in your delivered orders, checks each one again (food rules, allergies said in the chat, open, city, today's price), and says why when one no longer fits. No AI is used, and nothing is added without your yes | working on a local computer, also with a real AI for the messages after it |
| The demo's past orders are samples that we made. Nobody ordered or cooked them | working on a local computer |
| Voice in: tap the microphone and speak English, Hindi or Hinglish. Gnani writes it down in English letters, and the message is sent after 2.5 seconds of silence. When Gnani doesn't answer, the browser listens. A spoken yes to an order is never sent by itself: it waits for a tap on Send | working on a local computer, tested in Chrome with a pretend microphone and a pretend Gnani |
| Voice out: the speaker button reads Genie's answer, the dishes with price and spice, the allergy notes and the order total. Gnani speaks, and the browser's own voice is the backup. It is off at first, and never reads an address | working on a local computer, tested in Chrome with a pretend Gnani |
| The cart page, the cart button and the total follow every change that Genie makes, without a refresh, also after an error. When the last dish goes, the menu opens and says so. An order that is out of date can't be placed | working on a local computer |
| Browse: restaurant list and menus, with blocked dishes and the reason | working on a local computer |
| Search by dish, cuisine, price, time, spice and rating | working through the MCP tools, also on the live site |
| Genie as the waiter: up to three dishes with a true reason, at most one question first, "not these", "show more", several versions of a dish, a restaurant that is not found | working on a local computer, also with a real AI |
| Changes in the chat: "make it two", swapping a dish for something less spicy, cheaper or spicier, wishes that stay in a long chat, shown as tags with ✕, and an allergy that counts for the same message | working on a local computer, also with a real AI |
| Your order on one page: plus and minus, more from the same restaurant, delivery time, and one button with the exact price | working on a local computer |
| Adding, removing and swapping dishes, with safety checks | working through the MCP tools, also on the live site |
| Order preview, approval page with "Order placed", order page with status and Cancel | working, also on the live site |
| Live order updates: when an order is accepted, being prepared, out for delivery, delivered or cancelled, a line with the dish appears in the chat by itself, also in Hinglish. The order page follows the same stream | working on a local computer, tested in Chrome at phone and laptop size with a hidden tab, a reload and a lost connection |
| Exactly one order per preview, and only after a person's yes | working in code and tests, also with 50 requests at once |
| MCP server at `/mcp`: eight tools, and a token for each person | working, also on the live site |
| Personal key page, for Claude, Cursor and other AI apps | working, also on the live site |
| Genie's answer comes in sentence by sentence, with every step it takes. Afterwards the steps fold into one line, also in "Our chat so far" | working on a local computer |
| Genie chat: three dishes, a check of the order, and an order after a clear yes | working on a local computer, also with real AIs |
| Hinglish: "kuch teekha chahiye 300 ke andar, jaldi" gets its answer in Hinglish. Our own code reads the allergies (also in Hindi letters), veg, Jain, price, time, yes and no. When an allergy word or "do" (two, or give) isn't clear, Genie asks | working on a local computer, tested with a scripted AI and a real one |
| Genie stays on food: other wishes get one fixed answer without an AI, a mixed message keeps its food part and its allergy, and an allergic reaction gets the emergency number | working on a local computer, also with a real AI |
| No invented prices, discounts or refunds: each sentence of the AI is checked before it is shown | working on a local computer, also with a real AI |
| "Does it have nuts?" answered from the restaurants' allergen lists, not by the AI | working on a local computer |
| Hidden admin page: counts of misuse, and marking a dish as sold out | working on a local computer |
| Daily stop for AI calls, a switch to the next AI, and search, shortcuts and ordering without any AI | working on a local computer |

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

2. In Vercel, add the environment variable `DATABASE_URL` with Neon's **pooled** address, as a secret and for Production only. Add `GEMINI_API_KEY` and `GROQ_API_KEY` in the same way. Then deploy again.

3. Check the site. `/healthz` says the server is up, and `/readyz` says the database answers too. This command makes a test user, checks the eight tools and a refused allergy, and places one order:

   ```
   uv run python -m evals.live_check https://the-address-of-the-site
   ```

## How Genie orders

1. Genie uses the same `/mcp` as every other app, with a token of the logged-in person that works for 5 minutes and only for that message.
2. The AI turns the person's words into search filters. Our own code decides if a question comes first, chooses and ranks the dishes, and writes the list with prices, ratings and reasons. A tap on a button, such as "Something spicy" or "Cheaper", needs no AI.
3. The AI may search, change the cart and make a preview. Our own code lets it add a dish only when the person's message names that dish, or picks it from the list. If more than one dish or version fits, Genie shows them with price and spice and asks which one. It has no tool to place an order. After the last change, our own code calls the same `preview_order` tool, which saves one AI call. It makes no preview when a dish was refused or not found, or when Genie has asked something.
4. After a preview, our own code writes the question "Shall I order 1 Mysore Masala Dosa from Chaat Hub 1 for ₹343?". It always names the dishes, the restaurant and the total. A typed yes counts only as the next message and only when the whole message is a yes. A spoken yes is never sent by itself, because a microphone can mishear: it stays in the box, and the person reads it and taps Send, or taps the button. The server refuses a yes that is marked as spoken. "Yes but make it two" is a change: our code sets the number and asks again with the new total.
5. "Swap the paneer for something less spicy" shows up to three dishes from the same restaurant. The cart changes only after the person picks one, and then a new preview is needed.
6. The chat saves the person's wishes, such as "mild" or "under 300", in the database and not in the AI's memory. They end with the order. Allergies are kept apart from them.
7. An allergy in a message, such as "a snack, no peanuts", is read by our own code before any AI, so the same search already leaves those dishes out. If it isn't in the food rules, Genie asks once if it should be saved. Only a tap on "Save to my food rules" or "Only this chat" answers that: no AI and no typed word can change the food rules. The end of a chat never removes an allergy that was also given through Claude or Cursor.
8. An order above ₹2,000, or above the budget, needs a second yes to a question with the exact amount. To the budget question "Is that okay?" (in Hinglish "Chalega?") also "fine", "that's okay" or "chalega" is a yes, but these words never place an order: the second question needs a clear yes.
9. "My usual" and "the same as last time" are read by our own code, so no AI can invent a past order. Two or more delivered orders of a dish make it a usual, one is "last time". The first yes only puts the dish in the cart. The order then has its own question, as always. A message that says more, such as "my usual and a coke", goes to the AI, which is told that it can't see earlier orders.
10. Only our own code says that the cart is empty, after it has read the cart. An AI can say so without looking. Such a sentence is taken out of the AI's answer now, and our code writes what is true: "Your cart is empty now.", or "Your cart has 1 Masala Dosa, ₹272. Shall I take it out?".
11. The order and the message "Order placed" are saved together, so the message appears exactly once.

The AI never gets the person's name, email or address. When one AI reaches its limit, fails, or says nothing for 10 seconds, the next one takes over, and nothing in the cart is changed twice. An answer that has started is not cut off. We stop at 90% of each daily limit, and count every call before it is sent. An AI that is busy, or silent twice in a row, rests for a minute.

## Live order updates

- The page opens one stream, `GET /api/orders/live` (server-sent events), only while an order is on its way and the tab is visible. Inside it, the server checks the database every 3 seconds with one query, and sends something only when a status changed. No database connection is held in between.
- Vercel's free plan ends a connection after 5 minutes. So the server ends each stream after 4, and the page connects again at once. The first event always has the status of now.
- If the stream breaks, or says nothing for 25 seconds, the page asks `GET /api/orders/updates` every 10 seconds and tries the stream again after a minute. It shows no error for that.
- Our own code writes the lines, not an AI. They are worked out from the times of the order and not saved as chat messages, because a typed yes counts only for the last message of the chat. The page never shows the same status of an order twice.
- The person comes from the login, and it is checked again every 3 seconds. Nothing in the request can choose another person or order.
- A new status is only written, never read aloud. The voice reads only Genie's answers.

## Voice

- Gnani listens (Prisma v3) and speaks (Timbre v3). Only our server calls it, with `GNANI_API_KEY`. Without the key, or when Gnani is busy, slow or fails, the browser's own listening and voice take over. Typing always works.
- Only a logged-in person or the demo can use it, with limits for one person and for the whole site in a day. The sound of a person is never saved or logged.
- The page can't choose what our server speaks. It only names Genie's newest answer, and the server makes the words from its own saved chat. An answer is asked for once, and played again from memory.
- Gnani gets the dish names in Hindi letters, such as छोले भटूरे, because it says them better. The list is in `app/policy/hindi_names.py`. The screen, the database and the tools keep the English letters.
- Gnani also gets every number in English words, such as "three hundred and forty three", because it reads digits in Hindi beside those names. The rules are in `app/policy/spoken_numbers.py`.
- Spoken words go through the same chat and the same checks as typed ones. Prices in words, such as "dhai sau", and allergies in Hindi or English letters are read by our own code.
- The microphone stays on through short pauses. When the browser ends by itself, it starts again and the words are kept. After 2.5 seconds of silence the message is sent, and after 10 seconds without a word it closes and sends nothing. Both times are in `web/src/voice/untilSilent.js`. A tap on the microphone, or typing, keeps the words in the box.
- What is read aloud is short: the name and price of each dish, and then the question. Two dishes with the same name and price also get their size. Spice, rating, time, reasons and the "No listed peanut" note stay on the screen. Genie still says why a dish is refused or missing, what changed in the cart, and the dish and total before an order.
- `web/src/voice/startListening.js` and `web/src/voice/startSpeaking.js` choose between Gnani and the browser.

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
| Newest run, after the fixes, with Gemini 3.5 Flash-Lite | 40 of 40 |
| Two harder requests of our own | 1 of 2, and the failed one passed after its fix |
| The same requests straight to `/mcp`, without an AI | 40 of 40, and 2 of 2 |
| Dishes wrongly shown or ordered, against a diet or an allergy | 0 |
| Dishes wrongly refused, in the 40 | 0 |
| One answer with AI, middle and slowest 5% | 1.6 s, 3.7 s |

- We made the fixes from mistakes in these same 40 requests, so new requests can still go wrong.
- The one that failed: "order from Dosa Junction 7, whatever they recommend". Genie put one dish in the cart and asked for a yes, when it should show three dishes first. The AI had said "add it now", and our code believed it. Now our code checks that the message names a dish. In a new run the AI made the same mistake, and Genie showed the three dishes.
- After that fix we played the saved AI answers of the 40 through the new code, without an AI: every result was the same.
- We did the same after adding past orders to the chat: all 40 gave the same answers, word for word.
- Two requests broke off because Google's servers were full, and passed when they were tried again.

Every failure, its cause and what changed is in [EVAL_LOG.md](EVAL_LOG.md).

## Use the MCP server

The endpoint is `/mcp` (Streamable HTTP). Every request needs `Authorization: Bearer <token>`. Without a good token the answer is 401. The examples use a local server; on the live site, use its address instead.

**Get a test token.** Each call makes a new user with this profile. The token works for 7 days, only on `/mcp`. `budget` can be left out.

```
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

The answer is `{"token": "..."}`.

**Use your own account.** Log in on the website, open your food rules, tap "Connect an app" (`/keys`) and make a personal key. The page shows what to paste into Claude Code or Cursor. A key works for 60 days, and you can cancel it at any time.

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

## Tests

```
uv run pytest
uv run ruff check .
```

The tests use only `twiggy_test`. They stop with an error if the database is not on this computer.
