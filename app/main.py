"""Starts the app and joins the routes together."""

from fastapi import FastAPI

app = FastAPI(title="Twiggy")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Says the server is up. It must not touch the database."""
    return {"status": "ok"}
