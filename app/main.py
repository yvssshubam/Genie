"""Starts the app and joins the routes together."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.routing import Route

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.chat import router as chat_router
from app.api.errors import add_error_handlers
from app.api.eval import router as eval_router
from app.api.keys import router as keys_router
from app.api.menus import router as menus_router
from app.api.orders import router as orders_router
from app.api.profile import router as profile_router
from app.api.voice import router as voice_router
from app.db.models import Dish
from app.db.session import transaction
from app.mcp.server import mcp, mcp_app

logger = logging.getLogger("twiggy")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """FastAPI does not start the MCP server by itself, so it is started and stopped here."""
    async with mcp.session_manager.run():
        yield


def add_website(app: FastAPI, directory: str | Path) -> None:
    """Serves the built website. All other routes are checked first.

    check_dir=False lets the app start when the website has not been built, as in tests.
    """
    app.frontend("/", directory=directory, check_dir=False)


app = FastAPI(title="Twiggy", lifespan=lifespan)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Says the server is up. It must not touch the database."""
    return {"status": "ok"}


@app.get("/readyz")
def readyz(response: Response) -> dict[str, str]:
    """Says whether the database answers and holds the dishes. Never says what went wrong."""
    try:
        with transaction() as db:
            if db.scalar(select(Dish.id).limit(1)):
                return {"status": "ok"}
        problem = "no dishes"
    except (SQLAlchemyError, RuntimeError) as error:  # RuntimeError: no DATABASE_URL
        problem = type(error).__name__
    logger.error("readyz: %s", problem)
    response.status_code = 503
    return {"status": "database not ready"}


add_error_handlers(app)
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(eval_router)
app.include_router(keys_router)
app.include_router(menus_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(chat_router)
app.include_router(admin_router)
app.include_router(voice_router)
# One exact path. Mounting the MCP app at "/" would hide the website.
app.router.routes.append(Route("/mcp", endpoint=mcp_app))
add_website(app, "web/dist")
