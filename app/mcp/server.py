"""The MCP server. For now it has one placeholder tool, which touches no data."""

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from app.config import allowed_hosts

mcp = MCPServer("Twiggy")


@mcp.tool()
def ping() -> str:
    """Checks that the server answers."""
    return "pong"


# Stateless: every call stands alone, because on Vercel two calls can reach two different
# copies of the app. A hostname that is not in allowed_hosts gets a 421 error.
mcp_app = mcp.streamable_http_app(
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=allowed_hosts()),
)
