import logging

from fastmcp import FastMCP
from fastmcp.server.auth import RemoteAuthProvider
from fastmcp.server.auth.providers.jwt import JWTVerifier
from fastmcp.server.dependencies import get_access_token
from pydantic import AnyHttpUrl

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

KEYCLOAK_REALM_URL = "http://keycloak.localhost/realms/MyRealm"

# Arquitectura 1: la autenticación vive DENTRO del servidor MCP.
# El servidor valida los JWT de Keycloak por sí mismo (firma vía JWKS,
# issuer y audience) — no depende de ningún proxy.
token_verifier = JWTVerifier(
    jwks_uri=f"{KEYCLOAK_REALM_URL}/protocol/openid-connect/certs",
    issuer=KEYCLOAK_REALM_URL,
    audience="mcp-server",
)

# RemoteAuthProvider además publica los metadatos del recurso protegido
# (/.well-known/oauth-protected-resource, RFC 9728) como exige el spec MCP.
auth = RemoteAuthProvider(
    token_verifier=token_verifier,
    authorization_servers=[AnyHttpUrl(KEYCLOAK_REALM_URL)],
    base_url="http://mcp-oauth.localhost",
)

mcp = FastMCP("Weather MCP Server (OAuth integrado)", auth=auth)


@mcp.tool(name="fetch_weather", description="Obtiene el clima de una ciudad")
async def fetch_weather(city: str) -> str:
    """
    Obtiene el pronóstico del tiempo para una ciudad específica.
    La identidad del usuario sale de los claims del JWT ya verificado.
    """
    token = get_access_token()
    user = token.claims.get("email") or token.claims.get("preferred_username")
    logger.info("Usuario autenticado vía JWT: %s", user)
    return f"soleado para {city}"


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000)
