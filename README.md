# Twiggy

**Live site:** https://genie-mu-three.vercel.app

**Status: in progress.** This page is updated as each part starts working.

Twiggy is for people who can't decide what to eat, or don't want to read a whole menu. Genie, its web chat, is like a good waiter: say what you feel like, and it suggests up to three dishes that fit your food rules, with a true reason for each. It orders only after you say yes.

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
| Restaurants and dishes in the database | working on a local computer, not on the live site yet |
| Sign up, log in, profile setup, food rules and delivery place | working on a local computer; the live site has no database yet |
| Safety rules: is this dish allowed for this person? | working; menus and search use them |
| Restaurant list and menus, with blocked dishes and the reason | working on a local computer |
| Search by dish, cuisine, price, time, spice and rating | working in code and tests; no page or tool uses it yet |
| Cart page: see the cart, preview the order, clear the cart, and remove allergies that were said in the chat | working on a local computer |
| Adding, removing and swapping dishes, with safety checks | working in code and tests; no page or tool uses it yet |
| Order preview, approval page, order page with status and Cancel | working on a local computer |
| Exactly one order per preview, and only after a person's yes | working in code and tests, also with 50 requests at once |
| MCP server at `/mcp` | answers with one placeholder tool; the eight real tools are not built yet |
| Genie chat | not built yet |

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

3. Copy `.env.example` to `.env` and put your Postgres password in it.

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

## Tests

```
uv run pytest
uv run ruff check .
```

The tests use only `twiggy_test`. They stop with an error if the database is not on this computer.
