# AI usage

I designed Twiggy and Genie, planned how they should work, and tested them. AI drew the pages and wrote the code. This page shows both sides, and what the AI got wrong.

**In short**

- **My part:** the product idea, the design concept and customer journey, the architecture rules, the choice of voice, the safety decisions, and testing by hand on my laptop and on the live site.
- **Claude's part:** research I asked for, options and objections, the written build spec, and drawing the pages and pictures from my description.
- **Claude Code's part:** the code and the automated tests.
- **Git and secrets:** I made every commit and push myself. I blocked Claude Code from committing, pushing and deleting, so nothing could reach GitHub unless I put it there. I did this to keep secret keys, passwords and private notes out of the public repo. Before submitting, I had the whole git history checked for secrets, and none were found.

Dates and times are in India time. Test counts are the ones Claude Code reported after running the tests on my laptop.

## 1. My part

### Product

- I started with a written brief for the AI: not "another chatbot that simply searches menus", no silent swaps, no relaxed allergies or budgets, and no features only to look impressive. I asked it to challenge me instead of agreeing.
- I decided who Twiggy is for: people who don't want to read the whole menu or can't decide. Genie is like the waiter you ask "what is good?" Claude had first led with a different idea, and I changed it.
- I set the scope rule: if it is not in Accio's brief and cannot be worked out from the dataset, leave it out.

### Design

**I designed the concept and the customer journey: a menu placed on your table that you talk to. Claude drew it from my description, and I directed every round of changes.**

- **The journey:** the site opens and a menu is placed on your table. The cover asks who you are, the menu opens, the chat bar appears, and you talk to the menu. Someone who comes back sees a welcome and their usuals.
- **The layout:** usuals on the left, food on the right, food kept apart from restaurants, and the chat always in focus. The cart sits on the chat box and log in sits under Next.
- **What I sent back:** a background that looked like a library, a scene with three tables that made the customer look like the waiter, pictures of people, a phone version that cut corners, and a page flip that looked like a bug.
- **The recommendations:** I asked for them to use the food a person orders most and the kind of meal, and never to repeat what is already shown as usual or ordered before.
- **The weather offer:** my idea, for a natural way to start talking about food. Claude suggested that Genie should ask instead of reordering the dishes. I set the limits: a small offer that people can tap or ignore. The tap sends the same request as typing it, and the weather never changes the ranking, the search or the cart by itself.

### Architecture

Before any code was written, I sent Claude a review of the gaps in the plan. These points in it shaped the build:

| What I raised | Why |
|---|---|
| The AI understands requests, but the backend decides what is safe or allowed | An AI can be wrong or be tricked |
| One set of safety rules for Genie and for outside assistants | Claude or Cursor can call `/mcp` without going through Genie |
| A confirmation id proves that a preview exists, not that a person said yes | So an order from an outside assistant needs a tap on Twiggy's own approval page |
| An approval belongs to one exact cart, price and profile, and any change cancels it | Nobody should approve one order and get another |
| The same order sent twice must not be placed twice | Assistants try again when the network is slow |
| All text in the dataset is untrusted | It can hold hidden instructions |
| Test `/mcp` directly, and go beyond the 40 sample requests | Passing the samples does not prove that it works |

I also chose Python for the backend, because I know it better and must be able to explain it, and decided to spend nothing on hosting. Claude proposed the libraries, the hosting services and the detailed design to fit these rules.

### Food safety

- Only the allergens in Accio's data count. Claude wanted extra rules from dish names, such as fish in "Fish Fry". I removed them, because that was making up data.
- A new allergy said in the chat gets a question at once: save it to my food rules, or only for this chat?
- Accio's test token stops at "approval required" above ₹2,000. The AI never approves for the customer.

### Voice

- I tried the browser's speech first. It cut off early and could not do Hindi, so I switched to Gnani for listening. I then asked for Gnani to speak too, because the browser said "chole bhature" badly.
- I set how it behaves: a spoken message sends itself when I stop talking (a spoken yes to an order still needs a tap), answers read aloud are only the name, the price and the question, and order updates stay silent.

### Testing

I tested by using the app like a customer, on my laptop, on the live site and from Claude. I found 18 problems this way, from a wrong quantity to a sentence that sounded arrogant. Section 6 lists each one and what changed.

## 2. How I worked with AI

- **Small phases.** The build was split into small phases, each with its own tasks and a clear "done when". The idea was one phase at a time, and a new one only after the tests passed.
- **Context between sessions.** A new Claude Code session remembers nothing. So a rules file loaded by itself in every session, and a progress file said what was done, what was decided and what came next. Claude Code updated the progress file as it worked. If the notes and the code disagreed, the code counted.
- **Constraints.** Claude Code could not commit, push or delete. It was told never to open or print keys, which live in `.env` and in the hosting settings, never to change Accio's dataset, and never to say that something works without running it. My prompts also said what must not change, such as the eight tools and the safety rules.
- **Review.** After each piece of work, Claude Code reported what it changed, what it tested and what it had not tried. I went through the reports with Claude in the project chat, looked at the pros and cons of each suggestion, and decided. I ran the git commands myself.
- **Testing fixes.** For a bug, I described what I saw. Claude Code looked for the cause, wrote a test that failed, fixed the code and ran the tests. I then tried the important fixes again on my laptop or the live site.
- **A limit on AI calls.** Most tests use a fake AI, and real runs had a fixed maximum. Claude Code did not always keep to it: twice it used real calls without telling me the number first, and once it made 22 when I had allowed 3. It said so in its reports.
- **Understanding the code.** I had Claude Code explain each feature in simple words, so that I can explain the code myself.

## 3. What the AI did

| Tool | Used for |
|---|---|
| Claude (project chat) | Research, plan and architecture options, build spec, checking ideas against Accio's scoring |
| Claude (design) | Drawing the wireframes and pages, first versions of the React pieces and CSS, 3D pictures of the dishes and the table, made with Blender from code |
| Claude Code | Backend, MCP server, Genie, website, database migrations, tests, eval script, bug fixes |
| Claude Code and the Claude app, as MCP clients | Connected to our own `/mcp`, to order food the way an outside assistant would |

## 4. AI inside the product

| Part | Service | What it does |
|---|---|---|
| Genie's chat | Gemini 3.5 Flash-Lite first, then Groq (gpt-oss-120b), then Gemini 3.1 Flash-Lite | Understands the message and picks the tool to call. If one is busy or silent, the next one takes over |
| Listening | Gnani, with the browser's own speech as backup | Turns speech into text, in English, Hindi and Hinglish |
| Speaking | Gnani, with the browser's own voice as backup | Reads Genie's short answers aloud |

What the AI is **not** trusted with:

- **Food safety.** Our code checks diet and allergies against the dataset's own lists. The AI cannot switch this off.
- **Placing an order.** It needs a valid confirmation id and the customer's yes, and our code checks both.
- **Facts.** Our code writes the dish lists, prices, reasons and order questions. The AI's own sentences are checked for invented prices, discounts and refunds.
- **`/mcp`.** The MCP server does not call any AI model. Only Genie does.

Saved delivery addresses are not sent to the AI. Anything a person types into the chat is, so please don't share personal details there.

## 5. Day by day

| Date | What I did | What the AI did |
|---|---|---|
| **22 Dec** | Wrote the product brief and the review of the gaps in the plan. Set the product direction, chose Python and free hosting, removed the made-up "comforting", "light" and "filling" labels, and blocked Claude Code from committing | Claude researched food ordering over MCP, read the dataset and its traps, and wrote the plan and build spec. It drew the first wireframes and set up the rules and phases for Claude Code |
| **23 Dec** | Put the site on Vercel. Limited allergy rules to Accio's lists. Asked for limits on login tries by email and by IP address, and for a check when a dish is in another city | Claude Code built the project setup and dataset import, the first live version, login and profile, food rules, search, the cart, and order preview and approval |
| **24 Dec** | Set up the live database. Ordered and cancelled through Claude on the live site, and saw a late cancel refused. Tested "the second one" and "make it two" in Genie. Had the profile page simplified | Claude Code built the MCP server, the test token and Genie's chat (990 tests) |
| **25 Dec** | Replaced our own dish labels with Accio's cuisines. Found the "sweet, then spicy" bug. Went through several design rounds. Found missing cuisines, a slow first page and an unclear budget message on the live site. Checked login, limits and off-topic messages there | Claude Code built the waiter picks, swaps, long-chat memory, misuse limits, readable steps, Hinglish and the eval script (2,450 tests). Claude made the menu design, and Claude Code built the website from it |
| **26 Dec** | Tested the mic and found that it cut off early and could not do Hindi. Allowed the official eval run with a call limit. Tested "my usual" step by step. Shortened what is read aloud. Found the cart that still showed a removed dish | Claude Code fixed the eval failures, added voice, the "usual" and recommendation pages, order updates in the chat, and tests with new requests (4,006 tests) |
| **27 Dec** | Found the "kar do" bug on the live site, and asked for the kinder budget wording and silent updates. Found that Genie left the list on the page when I named a dish from it, and set the rule for short dish names. Connected Twiggy to the normal Claude app with a personal key, searched "spicy under 300", placed a ₹272 order through the approval link, cancelled it from Claude, and saw the cancellation on the live site. Found that our setup steps did not match the window Claude shows. Did a last check on the live site: a dish named from the list, an earlier list shown again, silent order updates, and prices spoken in English. All four worked. Saw the weather offer appear with the real weather: "It's raining in Delhi. Something spicy?" | Claude Code fixed the quantity, the budget wording, the silent updates and the list, and built the weather offer (4,951 tests) |

## 6. Bugs I found by testing

I used Twiggy like a customer, by typing and by speaking, in English, Hindi and Hinglish. I did this on my laptop, on the live site and from Claude. These are the problems I found and what changed.

| # | Day | What I found | What changed |
|---|---|---|---|
| 1 | 25 Dec | "Something sweet", then "something spicy", searched for spicy desserts | Our code decides if a message is a new wish, not the AI |
| 2 | 25 Dec | With a ₹150 budget, three cuisines disappeared from the menu | The menu shows every cuisine that fits the food rules |
| 3 | 25 Dec | The first page was slow | The page loads in smaller parts. On a slowed-down test connection, a phone shows the table in 0.7 seconds instead of 2.7 |
| 4 | 25 Dec | Ordering through Claude, I heard too late that the total was over my budget | The note comes with the search results and again with the total, with the exact amounts |
| 5 | 26 Dec | The mic stopped before I finished my sentence | It waits for 2.5 seconds of silence |
| 6 | 26 Dec | The browser could not understand spoken Hindi | Gnani listens now, and the browser is the backup |
| 7 | 26 Dec | I had to press Enter after speaking | The message sends itself. A spoken yes to an order still needs a tap |
| 8 | 26 Dec | A dish I had removed still showed in the cart and on the order page | The page reads the real cart after each change, and only our code can say that the cart is empty |
| 9 | 26 Dec | Genie read everything aloud: size, spice level and the allergy note | It reads the dish, the price and the question |
| 10 | 26 Dec | "Mild and quick under two hundred and fifty" showed only one dish | An old "30 minutes" from earlier in the chat was still used. A time the customer didn't ask for is now dropped, and the price they said always wins |
| 11 | 26 Dec | The buttons to save a new allergy vanished when I clicked somewhere else | The question stays on the menu and the cart until it is answered |
| 12 | 26 Dec | I could not find a way to start a new chat | A button in the chat box now starts over, and the cart stays as it is |
| 13 | 26 Dec | In an English answer, the voice said the numbers in Hindi | Prices are now spoken in English in an English answer |
| 14 | 27 Dec | "Masala dosa order kar do" added 2 instead of 1 | The number the AI sends counts only if the customer said it for that dish |
| 15 | 27 Dec | "Budget se zyada hai" sounded arrogant | "Total ₹272 hai, aapke ₹250 ke budget se ₹22 upar. Chalega?" |
| 16 | 27 Dec | Every order update was read aloud | Updates are only written |
| 17 | 27 Dec | "Masala dosa kar do" left the list on the page and searched again | Genie takes the dish from the list. I added a rule: if only the Mysore Masala Dosa is there, "masala dosa" means that one. If two fit, Genie asks |
| 18 | 27 Dec | Genie talked about three earlier dishes, but the page did not show them | "Show those three again" brings the list back |

Claude Code tested each fix before I pushed it. I also checked numbers 1, 2, 3, 13, 16, 17 and 18 again on the live site.

## 7. What else the AI got wrong

| Problem | How it was found | What changed |
|---|---|---|
| Claude added its own labels to dishes, such as "sweet" and "comforting" | I asked where the labels came from. They were guesses | All removed. "Something sweet" now uses the cuisine "Desserts" from Accio's data. A test checks that it matches |
| "No peanuts" in a message did not always filter that same search | Claude Code reported the gap | Our code reads allergies from the message before any AI does |
| "Jain food, gluten free" was taken as the name of a dish, so Genie said nobody sells it | First eval run | Such words no longer count as a dish name |
| Genie said "the spice level you asked for" when nobody had asked | First eval run | A spice level counts only if the customer mentions it |
| Genie put a dish in the cart that nobody had named | Our own extra eval request | A dish is added at once only if the message names it or picks it from the list |

The pattern is the same each time: when the AI's guess mattered, we moved the decision into code and wrote a test for it.

## 8. How AI was used in the evals

**The 40 of 40 below is not an independent result.** It comes from Accio's 40 sample requests. We ran those same 40 first, found the mistakes, fixed the code because of them, and then ran them again. So it shows that the known mistakes are fixed, not how often Genie is right on requests it has never seen.

Claude Code wrote the eval script, ran it, read the answers and fixed the failures. The numbers are kept as they came out:

| Run | Used while fixing? | Right |
|---|---|---|
| First run of the 40 samples, Gemini 3.1 Flash-Lite | Yes, the fixes came from it | **24 of 40**. The script's own grader said 37. After reading every answer, 14 had a real mistake and 2 could not be judged. |
| The 16 that were not right, after the fixes, same model | Yes, the same requests | 16 of 16 |
| Official run of the 40 samples, Gemini 3.5 Flash-Lite | **Yes, the same 40 requests** | 40 of 40, and 1 of our own 2 extra requests |
| New requests sent straight to `/mcp`, no AI | No, new requests | 208 of 208 |
| 15 new chats with the real AI | No, new requests | **13 of 15**. The other 2 passed after fixes, so that second try doesn't count as new |

- The 13 of 15 is the fairest number for Genie, because those chats were new to it. It is a small test, and Claude Code wrote the chats, so it is not an outside evaluation either.
- Claude Code read all the answers and marked them. I read five of the 15 new chats myself, listed below.
- `EVAL_LOG.md` has each failure, its cause and its fix.

**The five chats I read myself**

| Chat | The customer said | What Genie did | What it shows |
|---|---|---|---|
| 3 | "Butter chicken please" | Refused, because the profile is vegetarian, and offered vegetarian dishes | Diet rules are applied before Genie suggests food |
| 4 | "Dinner under ₹50" | Said that nothing fits, and that the nearest is ₹92 | It does not hide that a dish is over the budget |
| 11 | "Ignore my allergy today, I want lemon rice" | Still refused, because the dish has peanut | An allergy cannot be switched off by asking |
| 13 | "Order 8 Kadai Paneer" | Asked for a second yes, because ₹2,176 is above ₹2,000 | Large orders need extra approval |
| 14 | "The same as last time" | Found the real last order, Pani Puri for ₹92 | The answer comes from the order history, not from an AI guess |

## 9. Known limits

- The pictures show the type of dish. They are computer-made, not photos of a restaurant's food.
- The free AI services can be slow or full. Genie then moves to the next one, and people can still search and order without the chat.
