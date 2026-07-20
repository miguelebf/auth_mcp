# MCP OAuth Authentication Patterns

Este repositorio demuestra e implementa dos patrones para autenticación OAuth2/OIDC en servidores Model Context Protocol (MCP): la integración directa de la validación en el servidor y el uso de un proxy de autenticación desacoplado. Ambas arquitecturas están operativas, comparten el mismo proveedor de identidad y pueden probarse con un cliente MCP real incluido en el repo.

Para una explicación conceptual completa (audience, scopes, descubrimiento, cumplimiento del spec), ver la [guía de autenticación](docs/AUTENTICACION.md).

## Objetivo

Comparar, con implementaciones funcionales y verificables, dos enfoques de autenticación para servidores MCP:

1. **Integración directa**: el servidor MCP valida los tokens por sí mismo.
2. **Proxy desacoplado**: un middleware de autenticación (OAuth2-Proxy) decide por el servidor.

## Arquitecturas

### Arquitectura 1: OAuth integrado en el servidor MCP

El servidor valida los JWT de Keycloak por sí mismo mediante el soporte nativo de FastMCP 3 (`JWTVerifier` y `RemoteAuthProvider`), y publica los metadatos del recurso protegido (RFC 9728) tal como exige el spec de autorización de MCP.

Servidor: `mcp_server_oauth/` — `http://mcp-oauth.localhost/mcp`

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

Características:

- El servidor conoce y aplica su propia política de autenticación.
- Compatible con clientes MCP no interactivos (Bearer tokens).
- Los claims del JWT están disponibles en cada tool (`get_access_token()`), lo que permite autorización granular.
- Cumple el flujo de autorización del spec MCP (OAuth 2.1, RFC 9728, validación de audience).

### Arquitectura 2: Proxy OAuth desacoplado

OAuth2-Proxy actúa como middleware de autenticación mediante el patrón `forwardAuth` de Traefik. El servidor MCP no contiene código de autenticación: recibe la identidad del usuario en headers inyectados por el proxy.

Servidor: `mcp_server/` — `http://mcp.localhost/mcp`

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
    T->>O: forwardAuth: OK + headers
    T->>M: 6. request + X-Auth-Request-Email,<br/>X-Auth-Request-Access-Token, Authorization
    M-->>B: Respuesta MCP
```

Características:

- Separación total de responsabilidades: el servidor solo implementa lógica de negocio.
- Reutilizable: el mismo middleware protege cualquier servicio agregando una label de Traefik (puede probarse descomentando la label en `whoami`).
- El callback OAuth ocurre en el mismo host protegido (`mcp.localhost/oauth2/callback`), de modo que la cookie de sesión no necesita compartirse entre dominios.
- Operación bimodal: cookies para navegadores y `Authorization: Bearer <jwt>` para clientes MCP (el proxy valida el JWT contra Keycloak). Publica además su Protected Resource Metadata. El detalle de qué cumple y qué no del spec está en la [guía de autenticación](docs/AUTENTICACION.md).
- Solo es seguro si el servicio es inalcanzable por otra vía que no sea el proxy (ver Consideraciones de seguridad).

## Estructura del proyecto

```
├── docker-compose.yml       # Orquestación completa (include de todos los stacks)
├── docs/
│   └── AUTENTICACION.md    # Guía: conceptos, flujos, cumplimiento del spec
├── client_demo.py           # Cliente MCP de ejemplo (mismo token en ambas arquitecturas)
├── smoke_test.sh            # Validación previa a la demo (10 checks)
├── mcp_server/              # Arquitectura 2: servidor sin auth, protegido por el proxy
│   ├── main.py             # FastMCP 3, Streamable HTTP; expone el PRM y loguea headers
│   ├── requirements.txt
│   ├── Dockerfile
│   └── docker-compose.yml
├── mcp_server_oauth/        # Arquitectura 1: servidor con OAuth integrado
│   ├── main.py             # JWTVerifier + RemoteAuthProvider (RFC 9728)
│   ├── requirements.txt
│   ├── Dockerfile
│   └── docker-compose.yml
├── oauth2-proxy/            # Proxy de autenticación
│   ├── docker-compose.yml
│   └── .env.example        # Plantilla de secretos (copiar a .env)
├── keycloak/                # Proveedor de identidad
│   ├── docker-compose.yml
│   └── realm-export/       # Realm MyRealm declarativo (importación automática)
├── traefik/                 # Reverse proxy
│   ├── docker-compose.yml  # Traefik y whoami
│   ├── traefik.yml         # Configuración estática (entrypoints, providers)
│   └── dynamic.yml         # Configuración dinámica (middlewares forwardAuth)
└── n8n/                     # Opcional: automatización (profile "n8n")
    └── docker-compose.yml
```

## Requisitos

- Docker y Docker Compose v2.20 o superior (la orquestación usa `include`).
- Puertos disponibles: 80, 8080, 8081, 4180 (y 5678 si se usa n8n).

## Puesta en marcha

```bash
git clone <repository-url>
cd auth_mcp

# Solo la primera vez:
docker network create web
cp oauth2-proxy/.env.example oauth2-proxy/.env

# Levantar todo (Keycloak importa el realm MyRealm automáticamente):
docker compose up -d --build

# Opcional, incluir n8n:
docker compose --profile n8n up -d
```

El orden de arranque es automático: OAuth2-Proxy y los servidores MCP esperan a que Keycloak supere su healthcheck.

## Verificación

```bash
# Smoke test: valida infraestructura, ambas arquitecturas, PRM y Bearer tokens
./smoke_test.sh

# Cliente MCP: rechazo sin token, obtención de JWT y llamada a fetch_weather
# contra ambas arquitecturas con el mismo token
pip install fastmcp
python client_demo.py
```

Flujo de navegador (Arquitectura 2): abrir `http://mcp.localhost/mcp`, iniciar sesión con `demo` / `demo`, y observar los headers de identidad que recibe el servidor en `docker compose logs mcp_app`.

## Servicios

| Servicio | URL | Credenciales |
|----------|-----|--------------|
| MCP Server, Arquitectura 2 (tras proxy) | http://mcp.localhost/mcp | login de navegador o Bearer token |
| MCP Server, Arquitectura 1 (OAuth integrado) | http://mcp-oauth.localhost/mcp | Bearer token |
| Keycloak Admin | http://keycloak.localhost (o http://localhost:8081) | admin / admin |
| Traefik Dashboard | http://localhost:8080 | — |
| whoami (sin auth, para comparar) | http://whoami.localhost | — |

Usuario de prueba del realm: `demo` / `demo` (demo@example.com).

## Configuración OAuth

El realm `MyRealm` se define de forma declarativa en `keycloak/realm-export/MyRealm-realm.json` y se importa automáticamente en el primer arranque (`--import-realm`). Incluye:

- Cliente confidencial `mcp-oauth` con redirect URIs para `oauth.localhost`, `mcp.localhost` y `whoami.localhost` (`/oauth2/callback` en cada uno).
- Un audience mapper que agrega `aud: mcp-server` al access token. La Arquitectura 1 lo exige (`JWTVerifier(audience="mcp-server")`) y la Arquitectura 2 lo acepta vía `OIDC_EXTRA_AUDIENCES`. Esto garantiza que un token emitido para otro servicio no sea válido aquí.
- Usuario `demo` con password grant habilitado, usado por `client_demo.py` y el smoke test.

Para modificar el realm: editar el JSON, eliminar `keycloak/keycloak_data/` y reiniciar. Los datos de Keycloak son completamente regenerables.

Los secretos incluidos en `.env.example` y en el realm JSON son exclusivamente para demo local. En un entorno real corresponde usar secretos generados, `OAUTH2_PROXY_COOKIE_SECURE=true`, TLS en todos los servicios y `sslRequired` en Keycloak.

## Consideraciones de seguridad

El patrón de proxy desacoplado solo es seguro si el servicio protegido no es alcanzable por otra vía. Si `mcp_server/docker-compose.yml` publicara `ports: 8082:8000`, cualquier proceso local podría acceder a `http://localhost:8082/mcp` sin autenticación; y dado que el servidor confía en los headers `X-Auth-Request-*`, también podría falsificarlos. Por ese motivo:

- Los servidores MCP no publican puertos: solo son alcanzables por la red interna a través de Traefik.
- El smoke test verifica que este bypass permanezca cerrado.

## Comparación de arquitecturas

| Aspecto | Integración directa | Proxy desacoplado |
|---------|--------------------|-------------------|
| Código de auth en el servicio | Sí (mínimo con FastMCP 3) | Ninguno |
| Clientes MCP no interactivos | Bearer tokens nativo | Bearer vía OAuth2-Proxy |
| Reutilización entre servicios | Baja | Alta (una label por servicio) |
| Control granular (claims, roles) | Alto | Medio (vía headers) |
| Riesgo de bypass | No aplica | Requiere aislamiento de red |
| Alineación con el spec MCP | Flujo completo | Parcial, ~90% ([detalle](docs/AUTENTICACION.md#el-10-lo-que-falta-y-por-qué)) |

## Casos de uso

Proxy desacoplado:

- Múltiples servicios necesitan autenticación con una sola pieza de infraestructura.
- Un equipo separado administra la infraestructura de identidad.
- Se requiere flexibilidad para cambiar de proveedor de identidad.
- Los clientes principales son navegadores (sesiones con cookies).

Integración directa:

- Los clientes son agentes o clientes MCP (Bearer tokens).
- Se necesita autorización basada en claims dentro de los tools.
- Se busca cumplir el flujo de autorización del spec MCP de extremo a extremo.
- Se requiere control total sobre la política de autenticación.

## Estado del proyecto

| Componente | Estado |
|-----------|--------|
| Keycloak 26 con realm declarativo auto-importado | Operativo |
| Traefik v3.7 con routing y middlewares forwardAuth | Operativo |
| OAuth2-Proxy v7.15 (cookies + Bearer, PRM publicado) | Operativo |
| Arquitectura 1: FastMCP 3 con JWTVerifier y RFC 9728 | Operativo |
| Arquitectura 2: proxy desacoplado con headers inyectados | Operativo |
| Cliente demo y smoke test | Operativo |

### Versiones

| Componente | Versión |
|-----------|---------|
| FastMCP | >=3.4 |
| Python | 3.13 |
| Keycloak | 26.7.0 |
| Traefik | v3.7 |
| OAuth2-Proxy | v7.15.3 |
| n8n (opcional) | 2.31.3 |

## Trabajo futuro

1. Autorización por roles y scopes: mapear realm roles de Keycloak a tools restringidos, con step-up authorization.
2. Tests de integración automatizados en CI.
3. Métricas y observabilidad.
4. Variante con Client ID Metadata Documents (CIMD) para registro de clientes según el spec 2026-07-28.

## Licencia

Pendiente de definir.
