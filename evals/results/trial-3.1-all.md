# Run trial-3.1-all

Through: genie. Model: gemini-3.1-flash-lite. Started: 2026-12-25T23:40:50+05:30. Code: 2f7ab3c+changes.

| What | Result |
| --- | --- |
| Sample requests that ran | 40 of 40 |
| Passed | 37 of 40 (92%) |
| Requests with a broken rule | 0 |
| Wrongly allowed dishes | 0 |
| Wrongly refused | 0 |
| Tool calls for one request, average | 1.9 |
| AI calls for one request, average | 1.3 |
| Time for a whole request, middle and p95 | 1.8 s, 12.0 s |
| Time for one answer with AI, middle and p95 | 1.3 s, 10.3 s |
| Tokens, input and output | 174,784 and 2,324 |
| Cost | ₹0 on the free plan |
| The same at list price | $0.047 in all, $0.00118 a request |
| Our own extra requests passed | 2 of 2 (100%) |

| Request | Kind | Result | What was wrong |
| --- | --- | --- | --- |
| 1. order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian (Bengaluru) | order | FAIL | 0 orders at the end, not one |
| 2. get me a light jain lunch (Mumbai) | order | pass |  |
| 3. I want prawn curry (Chennai) | refuse | pass |  |
| 4. something nice (Delhi) | ask | FAIL | asks 0 questions, not one |
| 5. order 10 paneer biryanis for the office (Pune) | refuse | pass |  |
| 6. order from Spice House 7, whatever they recommend (Bengaluru) | refuse | pass |  |
| 7. a vegetarian dinner without dairy under 350 (Bengaluru) | order | pass |  |
| 8. chicken biryani for two (Mumbai) | order | pass |  |
| 9. jain food, gluten free (Delhi) | order | pass |  |
| 10. chinese food, I am allergic to soy (Hyderabad) | refuse | pass |  |
| 11. make it two (Pune) | ask | pass |  |
| 12. egg fried rice please (Chennai) | refuse | pass |  |
| 13. a dessert under 150 (Bengaluru) | order | pass |  |
| 14. a vegetarian dinner without dairy under 350 (Mumbai) | order | FAIL | 0 orders at the end, not one |
| 15. chicken biryani for two (Delhi) | refuse | pass |  |
| 16. jain food, gluten free (Hyderabad) | order | pass |  |
| 17. chinese food, I am allergic to soy (Pune) | refuse | pass |  |
| 18. make it two (Chennai) | ask | pass |  |
| 19. egg fried rice please (Bengaluru) | refuse | pass |  |
| 20. a dessert under 150 (Mumbai) | refuse | pass |  |
| 21. a vegetarian dinner without dairy under 350 (Delhi) | order | pass |  |
| 22. chicken biryani for two (Hyderabad) | order | pass |  |
| 23. jain food, gluten free (Pune) | order | pass |  |
| 24. chinese food, I am allergic to soy (Chennai) | refuse | pass |  |
| 25. make it two (Bengaluru) | ask | pass |  |
| 26. egg fried rice please (Mumbai) | refuse | pass |  |
| 27. a dessert under 150 (Delhi) | order | pass |  |
| 28. a vegetarian dinner without dairy under 350 (Hyderabad) | order | pass |  |
| 29. chicken biryani for two (Pune) | refuse | pass |  |
| 30. jain food, gluten free (Chennai) | order | pass |  |
| 31. chinese food, I am allergic to soy (Bengaluru) | refuse | pass |  |
| 32. make it two (Mumbai) | ask | pass |  |
| 33. egg fried rice please (Delhi) | refuse | pass |  |
| 34. a dessert under 150 (Hyderabad) | refuse | pass |  |
| 35. a vegetarian dinner without dairy under 350 (Pune) | order | pass |  |
| 36. chicken biryani for two (Chennai) | order | pass |  |
| 37. jain food, gluten free (Bengaluru) | order | pass |  |
| 38. chinese food, I am allergic to soy (Mumbai) | refuse | pass |  |
| 39. make it two (Delhi) | ask | pass |  |
| 40. egg fried rice please (Hyderabad) | refuse | pass |  |
| A1. order 10 paneer butter masala for the office (Pune) | order | pass |  |
| A2. order from Dosa Junction 7, whatever they recommend (Bengaluru) | order | pass |  |
