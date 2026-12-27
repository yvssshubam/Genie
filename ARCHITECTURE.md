# Architecture

This page explains how Twiggy is built and why. What it does for a customer, how to set it up and what was tested is in the [README](README.md).

One idea runs through everything: **the AI understands words, and ordinary code decides.** Code checks the diet and the allergies, writes the prices and the questions, and places the order. An AI can't switch any of this off.

- [The parts](#the-parts)
- [The data model](#the-data-model)
- [How an order works](#how-an-order-works)
- [Where the rules live](#where-the-rules-live)
- [Trade-offs](#trade-offs)
- [Known limits](#known-limits)
- [What comes next](#what-comes-next)

## The parts

Twiggy is one FastAPI app with one Postgres database. The same app serves the website, the website's API and the MCP server. The live site runs on Vercel, with a Neon database.

```mermaid
flowchart TB
    browser["<b>Browser</b><br/>the website (React)"]
    apps["<b>Outside AI apps</b><br/>Claude, Cursor"]
    tests["<b>Automated tests</b>"]

    subgraph app["One FastAPI app"]
        api["<b>Website API</b><br/>/api/..."]
        gcode["<b>Genie's own code (no AI)</b><br/>reads a yes or an allergy,<br/>checks the AI's tool calls,<br/>writes the questions"]
        gai["<b>Genie's AI layer</b><br/>turns words into tool calls"]
        tools["<b>MCP server (/mcp)</b><br/>token check, eight tools"]
        services["<b>Shared services</b><br/>search, cart, previews,<br/>orders, voice, weather"]
        rules["<b>Policy rules</b><br/>diet, allergies, budget"]
    end

    llm["<b>Gemini, Groq</b><br/>AI models"]
    db[("<b>Postgres</b>")]
    outside["<b>Gnani, Open-Meteo</b><br/>voice, weather"]

    browser -->|"login cookie"| api
    api -->|"chat message"| gcode
    api --> services
    gcode -->|"if it needs an AI"| gai
    gcode --> services
    gai -->|"genie token"| tools
    llm <--> gai
    apps -->|"personal token"| tools
    tests -->|"eval token"| tools
    tools --> services
    services --> rules
    services --> db
    outside <--> services

    classDef caller fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef ai fill:#fef3c7,stroke:#b45309,color:#111827
    classDef code fill:#dcfce7,stroke:#15803d,color:#111827
    classDef data fill:#ede9fe,stroke:#6d28d9,color:#111827
    classDef other fill:#e5e7eb,stroke:#4b5563,color:#111827
    class browser,apps,tests caller
    class gai,llm ai
    class api,gcode,tools,services,rules code
    class db data
    class outside other
```

Blue is who calls, yellow is AI, green is our own code, and grey is other outside services. The arrows show the main ways: Genie's own code also uses the policy rules directly.

| Part | Folder | What it does |
| --- | --- | --- |
| Website | `web/src` | React pages. They show what the server says and hold no safety rules |
| Website API | `app/api` | Routes for the pages. The person always comes from the login cookie |
| Genie | `app/genie` | The chat: what our code answers by itself, and what an AI reads |
| MCP server | `app/mcp` | The token check, the errors and the eight tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. The tools hold no rules |
| Services | `app/services` | Search, cart, previews, orders, profiles, tokens, voice and weather |
| Rules | `app/policy` | Plain functions without a database and without an AI |
| Tables | `app/db`, `migrations` | The database models and their changes |

**The outside services**

| Service | Used for | When it doesn't answer |
| --- | --- | --- |
| Gemini and Groq | Genie's AI: Gemini 3.5 Flash-Lite, then gpt-oss-120b on Groq, then Gemini 3.1 Flash-Lite | The next model takes over. Without any, the menu, the buttons, the search and ordering still work |
| Gnani | Writes down spoken messages and reads Genie's answers aloud | The browser's own listening and voice |
| Open-Meteo | The weather in the person's city | The first page shows a line for the time of day, such as "Up for some lunch?", instead of the weather offer |

Only our server calls these services. Open-Meteo gets the fixed middle of the city, never the person's own location. The page itself loads only its font from another server, Google Fonts.

## The data model

Postgres holds everything, also what Genie remembers. Two requests can reach two different copies of the app, so nothing important is kept in memory.

| Table | What it holds | Connected to |
| --- | --- | --- |
| `restaurants` | The dataset's restaurants. The description is saved, but never shown on a page and never given to a tool or an AI | |
| `dishes` | Price, veg type, Jain, spice, allergen list, cooking time, rating, and our own `available` switch | one restaurant |
| `users` | Email and password hash. A demo guest or a test user has neither | |
| `profiles` | Diet, allergens, budget, city, address, and a version number | one user, one profile |
| `carts` | The restaurant, the allergies said in a chat, and a version number | one user, one cart |
| `cart_items` | A dish and its quantity. No price: it always comes from the dish | a cart and a dish |
| `previews` | An exact copy of an order that was shown: dishes, prices, total, address, and the cart's and profile's version. Its id is the `confirmation_id` | a user and a cart |
| `approvals` | A person's yes: the amount, the warnings, and how it was given | one preview, at most one approval |
| `orders` | A placed order with its own copy of everything | a user, and exactly one preview |
| `order_items` | The dishes of the order, with the names and prices of that moment | an order |
| `conversations` | One chat, with what Genie remembers: the last dishes, wishes, the chat's budget, the language | a user |
| `messages` | The messages of a chat. One can show a preview or a placed order | a conversation |
| `sessions` | Website logins, for 7 days. Only a hash of the login token | a user |
| `api_tokens` | Tokens for `/mcp`, also only as a hash. The kind is `personal`, `eval` or `genie` | a user |
| `rate_limits` | Counters, for example for logins, AI calls and voice. The keys are hashes | |
| `scope_events` | Messages that were not about food, for the admin page | a user |

- **The version numbers** make an old yes useless. Any change to the cart, the food rules or the place raises one, and a preview with an old number is refused.
- **An order never points to the menu for its facts.** A later change of a price or a name can't change it.
- **The status of an order is not saved.** It is worked out from the time since the order was placed. Only a cancellation is written down.

## How an order works

Every order takes the same path, on the website, in the chat and from an AI app: **cart, preview, yes, order.**

1. **Cart.** Only a dish that fits the food rules, from an open restaurant and not sold out, gets in. A cart holds food from one restaurant.
2. **Preview.** The whole cart is checked again, and an exact copy is saved. It is valid for 10 minutes. Nothing is ordered yet.
3. **Yes.** Who has to say it depends on the login or the token. See below.
4. **Order.** Just before it is saved, everything is checked once more: the time limit, both version numbers, the food rules, open, not sold out, the same names and prices.

**One preview makes at most one order.** `place_order()` locks the cart first, and `orders.preview_id` is unique in the database. The same id sent again gives back the first order.

### From Genie

1. The page sends only the newest message. The server has the rest of the chat, so a browser can't invent a history.
2. Our own code reads the message first. A yes to an order, a button, "make it two" or "where is my order?" needs no AI. An allergy in the message is saved on the cart before any search.
3. The other messages go to an AI, with the last messages and a note of saved facts. We never add the person's name, email or address. The AI works with the tools of our own `/mcp`, with a token that is made for this message, lives 5 minutes at most, and is removed after the answer. `place_order` is not among its tools.
4. Our code lets the AI add a dish only when the person's message names it or picks it from the list. Otherwise Genie shows the dishes and asks.
5. After the last change, our code makes the preview and writes the question itself: "Shall I order 1 Masala Dosa from ... for ₹...?"
6. The person taps the button or types a yes. A typed yes counts only as the next message, and only when the whole message is a yes. A message marked as spoken never places an order.
7. Above ₹2,000, or above the budget, this first yes only leads to a second question with the exact amount.
8. The approval, the order, the empty cart and the message "Order placed" are saved in one transaction: all of them, or none. See [What is saved together](#what-is-saved-together).

A tap on a button in the chat, and the pages of the menu, don't go through `/mcp`. They call the same services directly.

**An example, from a message to a question**

1. The customer types "I want something spicy". Our code finds no yes, button or allergy in it, so the AI gets it.
2. The AI picks a tool and its inputs: `search_restaurants` with `spice_min: 4`.
3. Our code (`run_tool()`) checks the inputs, adds the budget if there is one, and calls `/mcp` with the genie token.
4. `/mcp` checks the token and calls the search service. That adds the saved diet, allergies and place, and gives back the best three dishes that can be ordered.
5. Our code writes the list from this answer, with "2. Kadai Paneer (Regular), ₹272. Spice 4, about 28 min.", and asks "Which one would you like?"
6. The customer types "the second one". The AI picks `add_to_cart` with that dish's id. Our code checks that the customer meant this dish, and the cart service checks the food rules again.
7. Our code, not the AI, calls `preview_order` and writes: "Here is your order. Shall I order 1 Kadai Paneer (Regular) from Tadka Cafe 73 for ₹272?"

Nothing is ordered yet. After a yes, our code calls the order service directly, without the AI.

### From an outside AI app

1. The person makes a personal key on the website (`/keys`) and puts it into the app. A key works for 60 days and can be cancelled at any time.
2. The app calls the tools, up to `preview_order`. The answer says that approval is required, and has a link to our approval page.
3. The person opens the link. It works only with the login of the same person, and opening it approves nothing. If the address is missing, the page asks for it and makes a new preview.
4. The person taps the button. This saves the approval and places the order in one step. Above ₹2,000 or above the saved budget, the page shows a warning, and the button names the exact amount.
5. The app calls `place_order` with its `confirmation_id` and gets the order that was just placed.

If the app calls `place_order` before the person's tap, it gets `APPROVAL_REQUIRED` and the link again. No tool writes an approval, and no tool has a field for one.

### With a test token

`POST /api/eval/token` makes a new test user with the profile that was sent, and a token for 7 days. There is no person behind it who could tap a button. So the rule is different, and we say it openly:

| Who orders | Normal order | Above ₹2,000 or above the budget |
| --- | --- | --- |
| A person on the website or in the chat | their yes | a warning with the exact amount. In the chat, a second yes |
| An app with a personal key | the person's tap on the approval page | the same page, with a warning |
| A test token | the `confirmation_id` is enough | always refused with `APPROVAL_REQUIRED` |

The server reads this from the kind of the token, which is fixed when the token is made. Nothing in a request can change it. All other checks are the same for a test token. Only an address is never asked for: the order gets a placeholder.

### The three kinds of token

| | `personal` | `genie` | `eval` |
| --- | --- | --- | --- |
| For | A person's own AI app | One chat message that needs an AI | Automated tests |
| Made by | The logged-in person, on `/keys`. At most 5 | Our server. The browser and the AI never see it | Anybody, without a login, with a new test user |
| Ends | After 60 days, or when cancelled | After the answer, or after 5 minutes | After 7 days |
| Tools | All eight | Seven: Genie's code leaves out `place_order` | All eight |
| `place_order` | Needs the person's approval on the website | `/mcp` would ask for the same approval | Normal orders only, without an approval |

All three work only on `/mcp` and only for their own user. None can approve an order or change the saved food rules. Each can cancel its user's orders without a tap on the website, until the cooking starts.

### What is saved together

`place_order()` runs in one database transaction: the database saves all of it at the end, or nothing. It locks the cart, checks the preview and the approval, saves the order, writes the chat message if there is one, and empties the cart. On the website, also in the chat, saving the approval is the first step of the same transaction. So if anything fails, there is no approval, no order and no message, and the cart is still full.

| Where the order comes from | Approval | "Order placed" in the chat |
| --- | --- | --- |
| The chat | saved with the order | yes |
| The menu's order page | saved with the order | only if the chat showed this preview |
| The approval page, for an AI app | saved with the order | no, the chat never showed this preview |
| A test token | none | no |

**The same `confirmation_id` twice at the same time:** the second request waits for the lock on the cart. Then it finds the first one's order and gives that back, with `already_placed: true`. If the first one failed, the second makes all the checks itself.

## Where the rules live

**Genie, the website and `/mcp` use the same rules.** There is one copy of each, and it sits below all three.

| Rule | Where | What it does |
| --- | --- | --- |
| Diet and allergies | `check_dish()` in `app/policy/safety.py` | Says SAFE, UNSAFE or UNKNOWN for a dish. Only SAFE can be ordered |
| Words for allergies | `app/policy/food_rules.py` | "Groundnut" or "moongphali" means peanut, "paneer" means dairy |
| When it is checked | `load_options()` in `app/services/search.py` | Every search, menu, cart, preview and order loads its dishes here, and each dish is checked on the way |
| Open and not sold out | `can_order()` in `app/services/no_match.py` | Together with SAFE, it decides if a dish may be offered or ordered |
| Budget and ₹2,000 | `approval_reasons()` in `app/policy/approval.py` | Says which orders need extra care |
| Who must say yes | `needs_a_person()` in `app/policy/approval.py` | The only place that treats a test token differently |

**Allergies**

- We use the restaurants' allergen lists exactly as they are, and never guess from a recipe. That is why we say "No listed peanut" and never "peanut-free".
- When the diet or allergen data that a check needs is missing, the dish is UNKNOWN and can't be ordered. The examples are below.
- An allergy said in a chat is added to the saved ones. It can only make the rules stricter. It is kept on the cart, so Genie, the website and every connected app respect it.
- No tool can remove an allergy or change the saved food rules. The person does that on the website.

For a vegetarian with a peanut allergy:

| Status | Example | What happens |
| --- | --- | --- |
| SAFE | Masala Dosa: vegetarian, and its allergen list is empty | It can be ordered, with the words "No listed peanut" |
| UNSAFE | Peanut Chikki: vegetarian, but peanut is on its list | Blocked: "Peanut is on this dish's allergen list." |
| UNKNOWN | An invented dish without any allergen list | Blocked: "This dish has no allergen list that we can read, so we can't check it." |

**Empty is not the same as missing.** An empty list is an answer: the restaurant lists none of the seven allergens. A missing list is no answer. Peanut could be in the dish, and a wrong guess could hurt somebody, so we block it.

The dataset has no UNKNOWN dish: all 3,000 have their diet and allergen data, and 875 have an empty list. Our table also refuses a dish without this data. So UNKNOWN is a second guard, for example for a new dataset with an allergen that we don't know.

**What is different between Genie and `/mcp`**

- **How an allergy arrives.** In the chat, our own code reads it from the message. An outside app must send it in `avoid_allergens`. The saved allergies count in both, whatever the app sends.
- **Which budget counts.** The chat can have its own budget, for this chat only. `/mcp` and the approval page use the saved one. The rule that compares it with the total is the same.
- **How the budget is shown in a search.** For a rough wish, such as "something spicy", Genie searches within the budget. An app with a personal key also gets dishes above it, with a note that it must pass on.

**Similar dishes.** When a dish can't be ordered, we offer others of the same type or cuisine. Our only types are five words in the dish names: biryani, dosa, puri, rice and salad. They have no part in the safety rules.

## Trade-offs

| Decision | Why | What it costs |
| --- | --- | --- |
| **One app instead of many services** | A cart, an approval, an order and its chat message must be saved together, and one database transaction does that. There is also only one copy of the safety rules, and one thing to deploy | All parts are deployed together and share the same limits. The AI libraries are slow to load, so only a chat message loads them |
| **Approval on the website** | A `confirmation_id` proves that a preview was shown, not that a person said yes. An outside AI could say "they agreed". A tap behind the person's own login can't be written by a tool | The person leaves the AI app for a moment, for every order |
| **A personal key instead of OAuth** | It is much less to build and to get wrong, and it works with every app that can send a header. We keep only its hash, and the person can cancel it | The person copies a key by hand. Apps that need a sign-in, such as ChatGPT and Gemini on the web, can't connect |
| **No "order anyway" for allergies** | One wrong yes can hurt somebody, and an AI could be talked into it. A blocked dish stays blocked, whatever is said in a chat | Somebody who knows better must change their food rules on the website first |
| **Several AI models as backup** | We use free plans with daily limits, and any AI can be busy. When one fails or says nothing for 10 seconds, the next one goes on, and finished tool calls are not repeated | The models don't write alike. So the questions, the dish lists and the checks are in our code, and not in the instructions for one model |
| **The weather only makes an offer** | Rain is a reason to ask "something spicy?", but it says nothing about what a person wants. A tap does the same as the button "Something spicy". The weather changes no search and no ranking | It is a small feature that many people will not see: only in rain, from 33° up or from 20° down, and only when a fitting dish exists |

## Known limits

- **The allergen lists can be incomplete.** They cover seven allergens and say nothing about the kitchen. We repeat them and can't check them.
- **We know the login, not the person.** Somebody at an unlocked computer, or an AI that controls the browser, could tap the button.
- **A test token proves no human yes.** For normal orders its `confirmation_id` is enough.
- **The delivery is simulated.** No restaurant answers and no money is taken. The delivery time is the cooking time plus 3 minutes for each kilometre in a straight line.
- **`/mcp` has one limit:** 120 calls a minute for each token. The daily limits are only for the chat, the voice and the demo.
- **Our code knows only some sentences.** An unusual one goes to the AI, which can misunderstand it and show the wrong dishes. The food rules and the yes still count.
- **Old rows stay.** Expired logins, tokens and previews stop working, but nothing removes them from the database yet.
- **The live status is a stream of 4 minutes.** Vercel's free plan ends longer ones, so the page connects again. If that fails, it asks every 10 seconds.

## What comes next

None of this is built yet.

1. **Sign in with Twiggy (OAuth),** so that apps without a field for a key can connect too. The approval page stays.
2. **A daily limit for `/mcp`,** beside the one for each minute.
3. **A regular clean-up** of expired logins, tokens and previews.
