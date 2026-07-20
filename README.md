# MCP OAuth Authentication Patterns

Este repositorio demuestra dos patrones diferentes para implementar autenticación OAuth2/OIDC en servidores Model Context Protocol (MCP), comparando la integración directa versus el uso de un proxy de autenticación desacoplado.

## 🎯 Objetivo

Explorar y comparar dos enfoques arquitectónicos para la autenticación en servidores MCP:

1. **Integración Directa**: OAuth implementado dentro del servidor MCP
2. **Proxy Desacoplado**: Autenticación manejada por OAuth2-Proxy como middleware

## 🏗️ Arquitecturas

### Arquitectura 1: OAuth integrado en el MCP Server

El servidor MCP valida los JWT de Keycloak por sí mismo, usando el soporte de auth nativo de FastMCP 3 (`JWTVerifier` + `RemoteAuthProvider`). Además publica los metadatos del recurso protegido (RFC 9728), como exige el spec de autorización de MCP.

- Servidor: `mcp_server_oauth/` → http://mcp-oauth.localhost/mcp

```mermaid
sequenceDiagram
    participant C as Cliente MCP
    participant T as Traefik
    participant M as MCP Server<br/>(FastMCP + JWTVerifier)
    participant K as Keycloak

    C->>K: 1. Solicita token (OAuth2)
    K-->>C: access_token (JWT, aud=mcp-server)
    C->>T: 2. POST /mcp<br/>Authorization: Bearer <jwt>
    T->>M: reenvía tal cual (sin middleware)
    M->>K: 3. Descarga JWKS (primera vez, luego cache)
    M->>M: 4. Valida firma, issuer y audience
    M-->>C: 5. Respuesta MCP
```

**Características:**
- El servidor conoce y aplica su propia política de autenticación
- Funciona con clientes MCP no-navegador (Bearer tokens)
- Control granular: los claims del JWT están disponibles en cada tool (`get_access_token()`)
- Alineado con el flujo de autorización del spec MCP (OAuth 2.1 + RFC 9728)

### Arquitectura 2: Proxy OAuth desacoplado

OAuth2-Proxy actúa como middleware de autenticación (patrón `forwardAuth` de Traefik). El servidor MCP no tiene ni una línea de código de auth: recibe la identidad en headers inyectados.

- Servidor: `mcp_server/` → http://mcp.localhost/mcp

```mermaid
sequenceDiagram
    participant B as Navegador
    participant T as Traefik
    participant O as OAuth2-Proxy
    participant K as Keycloak
    participant M as MCP Server<br/>(sin código de auth)

    B->>T: 1. GET mcp.localhost/mcp
    T->>O: 2. forwardAuth /oauth2/auth
    O-->>T: 401 (sin sesión)
    T-->>B: página de login
    B->>K: 3. Login (demo/demo)
    K-->>B: redirect con code
    B->>O: 4. /oauth2/callback (mismo host)<br/>canjea code, setea cookie de sesión
    B->>T: 5. GET /mcp (con cookie)
    T->>O: forwardAuth → OK + headers
    T->>M: 6. request + X-Auth-Request-Email,<br/>X-Auth-Request-Access-Token, Authorization
    M-->>B: Respuesta MCP
```

**Características:**
- Separación total de responsabilidades: el server solo hace lógica de negocio
- Reutilizable: el mismo middleware protege cualquier servicio (descomentar la label en `whoami` para probarlo)
- El callback OAuth ocurre en el mismo host protegido (`mcp.localhost/oauth2/callback`), así la cookie de sesión no necesita compartirse entre dominios
- **Bimodal**: cookies para navegadores + `Authorization: Bearer <jwt>` para clientes MCP (oauth2-proxy valida el JWT contra Keycloak), y publica su Protected Resource Metadata — ver [docs/AUTENTICACION.md](docs/AUTENTICACION.md) para el detalle y lo que aún falta del spec
- ⚠️ Solo es seguro si el servicio es **inalcanzable excepto a través del proxy** (ver Pitfall más abajo)

## 📂 Estructura del Proyecto

```
├── docker-compose.yml       # Orquestación completa (include de todos los stacks)
├── docs/
│   └── AUTENTICACION.md    # Guía completa: audience, scopes, spec MCP y el 90%/10%
├── client_demo.py           # Cliente MCP de ejemplo (mismo token en ambas arquitecturas)
├── smoke_test.sh            # Validación pre-demo de ambas arquitecturas
├── mcp_server/              # Arq. 2: servidor MCP SIN auth (protegido por el proxy)
│   ├── main.py             # FastMCP 3, Streamable HTTP, loguea headers inyectados
│   ├── requirements.txt
│   ├── Dockerfile
│   └── docker-compose.yml
├── mcp_server_oauth/        # Arq. 1: servidor MCP CON OAuth integrado
│   ├── main.py             # JWTVerifier + RemoteAuthProvider (RFC 9728)
│   ├── requirements.txt
│   ├── Dockerfile
│   └── docker-compose.yml
├── oauth2-proxy/            # Proxy de autenticación
│   ├── docker-compose.yml
│   └── .env.example        # Plantilla de secretos (copiar a .env)
├── keycloak/                # Proveedor de identidad
│   ├── docker-compose.yml
│   └── realm-export/       # Realm MyRealm declarativo (se importa solo)
├── traefik/                 # Reverse proxy
│   ├── docker-compose.yml  # Traefik + whoami
│   ├── traefik.yml         # Config estática (entrypoints, providers)
│   └── dynamic.yml         # Config dinámica (middlewares forwardAuth)
└── n8n/                     # [Opcional] Automatización (profile "n8n")
    └── docker-compose.yml
```

## 🚀 Configuración y Uso

### Prerrequisitos

- Docker y Docker Compose (v2.20+, por el `include`)
- Puertos disponibles: 80, 8080, 8081, 4180 (y 5678 si se usa n8n)

### Inicio Rápido

```bash
git clone <repository-url>
cd auth_mcp

# Una sola vez:
docker network create web
cp oauth2-proxy/.env.example oauth2-proxy/.env

# Levantar todo (Keycloak importa el realm MyRealm automáticamente):
docker compose up -d --build

# Opcional, con n8n:
docker compose --profile n8n up -d
```

El orden de arranque es automático: oauth2-proxy y los MCP servers esperan a que Keycloak pase su healthcheck.

### Probar la demo

```bash
# Smoke test (correr siempre antes de presentar):
./smoke_test.sh

# Cliente MCP contra la Arquitectura 1 (rechazo sin token → token → tool call):
pip install fastmcp
python client_demo.py
```

Flujo navegador (Arquitectura 2): abrir http://mcp.localhost/mcp → login con `demo` / `demo` → el request llega al MCP server con los headers de identidad (visible en `docker compose logs mcp_app`).

### Acceso a los Servicios

| Servicio | URL | Credenciales |
|----------|-----|--------------|
| MCP Server (Arq. 2, tras proxy) | http://mcp.localhost/mcp | vía login navegador |
| MCP Server (Arq. 1, OAuth integrado) | http://mcp-oauth.localhost/mcp | Bearer token |
| Keycloak Admin | http://keycloak.localhost (o http://localhost:8081) | admin / admin |
| Traefik Dashboard | http://localhost:8080 | — |
| whoami (sin auth, para comparar) | http://whoami.localhost | — |

Usuario de prueba del realm: **demo / demo** (demo@example.com)

## 🔧 Configuración OAuth

El realm `MyRealm` se define declarativamente en `keycloak/realm-export/MyRealm-realm.json` y se importa solo al primer arranque (`--import-realm`). Incluye:

- Cliente confidencial `mcp-oauth` con los redirect URIs `http://{oauth,mcp,whoami}.localhost/oauth2/callback`
- Un **audience mapper** que agrega `aud: mcp-server` al access token — la Arquitectura 1 lo exige (`JWTVerifier(audience="mcp-server")`), buena práctica para que un token robado de otro servicio no sirva aquí
- Usuario `demo` con password grant habilitado (para `client_demo.py`)

Para cambiar la configuración del realm: editar el JSON, borrar `keycloak/keycloak_data/` y reiniciar (los datos son 100% regenerables).

> Los secretos en `.env.example` y el realm JSON son de demo local. En un entorno real: secretos generados, `OAUTH2_PROXY_COOKIE_SECURE=true`, TLS en todos los servicios y `sslRequired` en Keycloak.

## ⚠️ Pitfall: el bypass del patrón desacoplado

El patrón proxy solo es seguro si el servicio protegido **no es alcanzable por otra vía**. Si `mcp_server/docker-compose.yml` publicara `ports: 8082:8000`, cualquiera podría ir directo a `http://localhost:8082/mcp` sin autenticar — y como el server confía ciegamente en los headers `X-Auth-Request-*`, también podría falsificarlos. Por eso:

- Los MCP servers **no publican puertos**: solo son alcanzables por la red interna vía Traefik
- El smoke test verifica que el bypass esté cerrado

## 📊 Comparación de Arquitecturas

| Aspecto | Integración Directa | Proxy Desacoplado |
|---------|-------------------|-------------------|
| **Código de auth en el servicio** | Sí (mínimo con FastMCP 3) | Ninguno |
| **Clientes MCP no-navegador** | ✅ Bearer tokens nativo | ✅ Bearer vía oauth2-proxy |
| **Reutilización entre servicios** | Baja | Alta (una label por servicio) |
| **Control granular (claims, roles)** | Alto | Medio (vía headers) |
| **Riesgo de bypass** | No aplica | Requiere aislamiento de red |
| **Alineación con el spec MCP** | ✅ 100% del flujo | ~90% ([el 10% explicado](docs/AUTENTICACION.md#el-10-lo-que-falta-y-por-qué)) |

## 🎯 Casos de Uso

### Usar Proxy Desacoplado Cuando:
- Múltiples servicios necesitan autenticación
- Equipo separado maneja infraestructura de auth
- Se requiere flexibilidad en proveedores de identidad
- Los clientes son navegadores (sesiones con cookies)

### Usar Integración Directa Cuando:
- Los clientes son agentes/clientes MCP (Bearer tokens)
- Se necesita autorización basada en claims dentro de los tools
- Se quiere cumplir el flujo de autorización del spec MCP
- Control total sobre el flujo de autenticación

## 🛠️ Estado del Proyecto

- ✅ **Keycloak 26.x**: realm declarativo auto-importado
- ✅ **Traefik v3.7**: routing + middlewares forwardAuth
- ✅ **OAuth2-Proxy v7.15**: integrado (Arq. 2)
- ✅ **Arquitectura 1**: FastMCP 3 con JWTVerifier + RFC 9728
- ✅ **Arquitectura 2**: proxy desacoplado con headers inyectados, Bearer tokens y PRM
- ✅ **Cliente demo y smoke test**
- 📖 **[Guía de autenticación](docs/AUTENTICACION.md)**: conceptos (audience, scopes), flujos con diagramas y cumplimiento del spec 2026-07-28

### Versiones

| Componente | Versión |
|-----------|---------|
| FastMCP | >=3.4 |
| Python | 3.13 |
| Keycloak | 26.7.0 |
| Traefik | v3.7 |
| OAuth2-Proxy | v7.15.3 |
| n8n (opcional) | 2.31.3 |

## 🚧 Próximos Pasos

1. Autorización por roles/scopes (realm roles de Keycloak → tools restringidos)
2. Tests de integración automatizados en CI
3. Métricas y observabilidad
4. Variante con Dynamic Client Registration para clientes MCP interactivos

## 📄 Licencia

[Incluir información de licencia]
