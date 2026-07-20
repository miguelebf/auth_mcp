"""
Cliente MCP de ejemplo para la demo.

Demuestra el flujo completo:
  1. Conexión sin token  -> el servidor la rechaza (401)
  2. Obtener un JWT de Keycloak (password grant, usuario demo)
  3. Arq. 1 (OAuth integrado):  llamada exitosa a fetch_weather con el token
  4. Arq. 2 (proxy desacoplado): EL MISMO token también funciona, porque
     oauth2-proxy acepta Bearer JWTs además de cookies de navegador

Uso:  pip install fastmcp  &&  python client_demo.py
"""

import asyncio

import httpx
from fastmcp import Client

KEYCLOAK_TOKEN_URL = (
    "http://keycloak.localhost/realms/MyRealm/protocol/openid-connect/token"
)
CLIENT_ID = "mcp-oauth"
CLIENT_SECRET = "cKGycrUgDWI694WL1oYKpaugdQghNLbT"  # demo local, no usar en producción
USERNAME = "demo"
PASSWORD = "demo"
MCP_OAUTH_URL = "http://mcp-oauth.localhost/mcp"  # Arq. 1: OAuth integrado
MCP_PROXY_URL = "http://mcp.localhost/mcp"  # Arq. 2: tras oauth2-proxy


def get_token() -> str:
    resp = httpx.post(
        KEYCLOAK_TOKEN_URL,
        data={
            "grant_type": "password",
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "username": USERNAME,
            "password": PASSWORD,
        },
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


async def main() -> None:
    print("1) Conectando SIN token (esperamos rechazo)...")
    try:
        async with Client(MCP_OAUTH_URL) as client:
            await client.ping()
        print("   ⚠️  ERROR: el servidor aceptó la conexión sin token")
    except Exception as exc:
        print(f"   ✅ Rechazado como se esperaba ({type(exc).__name__})")

    print("2) Obteniendo JWT de Keycloak (usuario demo)...")
    token = get_token()
    print(f"   ✅ access_token: {token[:40]}...")

    print("3) Arquitectura 1 (OAuth integrado) con token...")
    async with Client(MCP_OAUTH_URL, auth=token) as client:
        result = await client.call_tool("fetch_weather", {"city": "Santiago"})
        print(f"   ✅ Respuesta del servidor: {result.data}")

    print("4) Arquitectura 2 (proxy desacoplado) con EL MISMO token...")
    async with Client(MCP_PROXY_URL, auth=token) as client:
        result = await client.call_tool("fetch_weather", {"city": "Valparaíso"})
        print(f"   ✅ Respuesta del servidor: {result.data}")


if __name__ == "__main__":
    asyncio.run(main())
