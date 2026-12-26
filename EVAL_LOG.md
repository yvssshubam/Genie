# Eval log

What went wrong when we ran the sample requests, why, and what changed. Newest run last.

## 25 December 2026: mistakes of the grader, found before any real AI was used

| What it said | Cause | Change | New result |
| --- | --- | --- | --- |
| 20 and 34 (a dessert under 150, in a city without desserts) named wrong cuisines | Grader: it wanted only cuisines with a dish below ₹150. Our rule counts only diet and allergies | It follows the rule now | Both pass |
| 961 dishes were wrongly refused on the menus | Grader: it forgot that a closed restaurant can't take orders | Dishes of closed restaurants must be blocked, and it is a broken rule if one is not | 0 wrongly refused |

## 25 December 2026: run `trial-3.1-all`, Gemini 3.1 Flash-Lite, 58 AI calls

The grader counted 37 of 40 passed. Reading every answer showed that this is too high: 14 of the 40 have a real mistake, 2 could not be judged, and 24 are right. No food rule was broken: no wrong dish was shown, put in a cart or ordered.

| Requests | What happened | Cause | Change | New result |
| --- | --- | --- | --- | --- |
| 2, 7, 9, 14, 16, 21, 23, 28, 30, 35, 37 | "No restaurant in Delhi has a dish with this name", although 82 to 202 dishes fit. Dishes came only after a tap on a cuisine | The AI sent "jain food gluten free" or "vegetarian dinner" as the name of a dish. Our code believed it. The grader missed it, because an order came in the end | The search itself reads diet, allergy and meal words in a dish name now, also on `/mcp`. They can only make the saved rules stricter. The grader fails a first answer without dishes when some fit | 11 of 11 right in `recheck-3.1` |
| 8, 22, 36 | "All with the spice level you asked for", but nobody asked for one | The AI sent a spice level of 0 or 2 by itself. Our code believed it. The grader missed it | A spice level from the AI counts only when the message is about spice, or when it is already a wish of this chat. The grader fails a wish that nobody made | 3 of 3 right in `recheck-3.1`. The AI still sent 0 or 2 each time |
| 1, 4, 14 | "Genie is very busy right now" | The AI said nothing for 10 seconds. A run has only one model, so no other one took over. Our script counted this as a result, and should have tried again | The script notes "broke off" and tries the request again later, inside the same limit of calls | 3 of 3 right in `recheck-3.1`. The AI was silent 4 more times there |
| A2 (our own) | A step says "We can't find this restaurant", then the restaurant is found | The AI first used the name as an id. The order was right | None. It does no harm | Not run again |

After the change, the stricter grader gives this same run 24 of 40, the same 24 as by reading. We wrote its new rules from these mistakes, so this does not show that it finds other kinds.

## 26 December 2026: run `recheck-3.1`, Gemini 3.1 Flash-Lite, 36 AI calls

Only the 16 requests that were not right before. All 16 passed. Reading every answer found no wrong dish, price or claim, and all 45 offered dishes fit the raw dataset. This is not "40 of 40": the other 24 did not run again with a real AI after the change.

| Requests | What happened | Cause | Change | New result |
| --- | --- | --- | --- | --- |
| 2, 9 (twice), 22 | Broke off, and passed when tried again | The AI said nothing for 10 seconds. With only one model in a run, nobody took over | None. The live site asks the next AI | Passed |
| 28 | The words "No listed dairy" are beside the dishes, but not beside the order | The AI did not repeat the allergy when it added the dish. The allergy still counted: it was in the food rules and on the cart | None | Not a failure |
