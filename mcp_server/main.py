from fastmcp import Context, FastMCP
from fastmcp.server.dependencies import get_http_request

mcp = FastMCP("Weather MCP Server")


@mcp.tool(name="fetch_weather", description="Obtiene el clima de una ciudad")
async def fetch_weather(city: str) -> str:
    """
    Obtiene el pronóstico del tiempo para una ciudad específica.
    Si la información del usuario está disponible, se puede usar.
    """
    weather_report = f"soleado para {city}"
    headers = get_http_request()
    print(f"Headers: {headers.headers}")
    return weather_report


if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8000)
