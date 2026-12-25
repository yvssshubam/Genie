"""Who is calling /mcp. The person always comes from the token, never from a tool's input."""

from typing import NamedTuple
from uuid import UUID

from anyio import to_thread
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings

from app.config import site_url
from app.db.session import transaction
from app.policy.approval import ApprovalMode
from app.services.tokens import KINDS, find_token

SCOPE = "twiggy:order"

# The SDK answers 401 when the token is missing or wrong. resource_server_url would tell apps
# where to log in with OAuth. We have no OAuth, so it stays empty.
AUTH_SETTINGS = AuthSettings(
    issuer_url=site_url(), resource_server_url=None, required_scopes=[SCOPE]
)


class Caller(NamedTuple):
    user_id: UUID
    mode: ApprovalMode
    token_id: str
    is_genie: bool  # our own chat, and not Claude, Cursor or a test

    @property
    def is_assistant(self) -> bool:
        """Claude, Cursor or another app with a person's own key."""
        return self.mode == "human" and not self.is_genie


class TwiggyTokens(TokenVerifier):
    """The SDK asks this about every request, with the text after "Authorization: Bearer"."""

    async def verify_token(self, token: str) -> AccessToken | None:
        # The database call waits in a thread, so other requests go on.
        return await to_thread.run_sync(check_token, token)


def check_token(token: str) -> AccessToken | None:
    with transaction() as db:
        row = find_token(db, token)
    if row is None:
        return None
    return AccessToken(
        token=token,
        client_id=str(row.id),
        subject=str(row.user_id),
        scopes=[SCOPE],
        expires_at=int(row.expires_at.timestamp()),
        claims={"kind": row.kind},
    )


def current_caller() -> Caller:
    """The person behind the current request, for the tools."""
    token = get_access_token()
    if token is None:
        raise RuntimeError("a tool was called without a checked token")
    kind = token.claims["kind"]
    return Caller(
        UUID(token.subject), KINDS[kind].approval_mode, token.client_id, is_genie=kind == "genie"
    )
