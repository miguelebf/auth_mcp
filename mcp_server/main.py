import logging

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from starlette.requests import Request
from starlette.responses import JSONResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

mcp = FastMCP("Weather MCP Server")

# Gap 2 (spec MCP): Protected Resource Metadata (RFC 9728).
# Este server NO valida tokens (eso lo hace oauth2-proxy), pero el spec exige
# que el recurso protegido publique quién es su authorization server para que
# los clientes MCP lo descubran. Es metadata estática, no lógica de auth.
PRM_DOCUMENT = {
    "resource": "http://mcp.localhost/mcp",
    "authorization_servers": ["http://keycloak.localhost/realms/MyRealm"],
    "bearer_methods_supported": ["header"],
}


@mcp.custom_route("/.well-known/oauth-protected-resource", methods=["GET"])
@mcp.custom_route("/.well-known/oauth-protected-resource/mcp", methods=["GET"])
async def protected_resource_metadata(request: Request) -> JSONResponse:
    return JSONResponse(PRM_DOCUMENT)


@mcp.tool(name="fetch_weather", description="Obtiene el clima de una ciudad")
async def fetch_weather(city: str) -> str:
    """
    Obtiene el pronóstico del tiempo para una ciudad específica.
    Si la información del usuario está disponible, se puede usar.
    """
    headers = get_http_headers()
    auth_headers = {
        k: v
        for k, v in headers.items()
        if k.startswith("x-auth-request") or k == "authorization"
    }
    logger.info("Headers de autenticación recibidos: %s", auth_headers)
    return f"soleado para {city}"


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000)
