# Autenticación en MCP: guía completa de este repo

Esta guía explica, desde cero, cómo funciona la autenticación en este proyecto y
cómo se relaciona con el **spec de autorización de MCP** (revisión 2026-07-28).
Está pensada para nivel inicial e intermedio: primero los conceptos, después los
flujos con diagramas, y al final qué cumplimos del spec y qué no (el famoso 90% / 10%).

---

## 1. Los conceptos, sin jerga

### ¿Qué problema estamos resolviendo?

Un servidor MCP expone *tools* (funciones) que un agente de IA puede ejecutar.
Si el servidor está en una red, **cualquiera podría llamar esas tools**. Necesitamos:

1. Saber **quién** está llamando (autenticación)
2. Decidir **qué** puede hacer (autorización)

### Los cuatro roles de OAuth

| Rol | En este repo | Qué hace |
|-----|--------------|----------|
| **Resource Owner** (usuario) | `demo` / `demo` | La persona dueña de los datos |
| **Client** (cliente) | `client_demo.py`, un navegador, Claude… | Quien quiere usar el MCP server en nombre del usuario |
| **Authorization Server** | Keycloak (`keycloak.localhost`) | Autentica al usuario y emite tokens |
| **Resource Server** (recurso protegido) | Los MCP servers | Recibe tokens y decide si deja pasar |

### ¿Qué es un access token (JWT)?

Un texto firmado criptográficamente que Keycloak le entrega al cliente. Piensa en
una **entrada de cine**: no eres tú, pero prueba que pagaste. Dentro trae *claims*
(afirmaciones), y dos nos importan especialmente:

```json
{
  "iss": "http://keycloak.localhost/realms/MyRealm",  ← quién lo emitió
  "aud": "mcp-server",                                ← PARA QUIÉN es el token
  "email": "demo@example.com",                        ← quién es el usuario
  "scope": "openid profile email",                    ← QUÉ permite hacer
  "exp": 1784354864                                   ← cuándo expira
}
```

### Audience (`aud`): *dónde* vale el token

El audience dice **para qué servicio fue emitido** el token. Siguiendo la analogía:
la entrada dice *para qué cine* es.

**El ataque que evita**: te conectas a un MCP server malicioso con tu token. Si los
servers no validan audience, el malicioso puede **reusar tu token** contra otro
server haciéndose pasar por ti (*confused deputy*). Con audience, el token solo
vale en un lugar y los demás lo rechazan aunque la firma sea válida.

El spec MCP lo hace obligatorio en dos mitades:

- El **cliente** pide el token diciendo para qué server lo quiere
  (parámetro `resource`, RFC 8707)
- El **server** valida que el `aud` del token sea él mismo (MUST)

> En este repo el audience es `mcp-server` (fijo, vía un *audience mapper* en el
> realm de Keycloak). El spec pide usar la URI canónica del server
> (`http://mcp-oauth.localhost/mcp`), pero **Keycloak no implementa RFC 8707
> dinámico** (ignora el parámetro `resource`), así que se emula con un mapper fijo.
> El concepto que importa —el token solo vale aquí— queda igual de demostrado.

### Scopes: *qué* te deja hacer el token

Si audience es "en qué cine vale la entrada", scope es "**a qué sala puedes
entrar**". Son permisos con nombre: `weather:read`, `files:write`, etc.

Lo nuevo del spec 2026 es **cómo se negocian**:

1. En el primer rechazo (401), el server **anuncia qué scopes necesita** en el
   header `WWW-Authenticate`. Así un cliente genérico sabe qué pedir sin conocer
   tu dominio.
2. Si en runtime llamas un tool que exige más permisos, el server responde
   `403` con `error="insufficient_scope"` y el scope que falta. El cliente
   re-autoriza pidiendo **la unión** de lo que tenía + lo nuevo (*step-up
   authorization*): el usuario ve una pantalla de consentimiento incremental.

```mermaid
sequenceDiagram
    participant C as Cliente MCP
    participant M as MCP Server
    participant A as Keycloak

    Note over C: Tiene token con scope "weather:read"
    C->>M: tools/call purge_cache
    M-->>C: 403 error="insufficient_scope"<br/>scope="weather:admin"
    Note over C: Step-up: pide la UNIÓN<br/>weather:read + weather:admin
    C->>A: Re-autorización (consentimiento del usuario)
    A-->>C: Token nuevo con ambos scopes
    C->>M: tools/call purge_cache (token nuevo)
    M-->>C: ✅ OK
```

> Este repo no define scopes custom todavía (los tools no los exigen); el
> mecanismo que sí demostramos completo es el de audience.

---

## 2. Cómo descubre un cliente MCP dónde autenticarse

Esta es la pieza que hace que todo sea *automático*. Un cliente MCP genérico
(Claude, Cursor, un script) no sabe nada de tu Keycloak. El spec define una
cadena de descubrimiento:

```mermaid
flowchart LR
    A["1️⃣ Cliente llama al<br/>MCP server sin token"] --> B["2️⃣ Server responde 401"]
    B --> C["3️⃣ Cliente lee el<br/>Protected Resource Metadata<br/>(/.well-known/oauth-protected-resource)"]
    C --> D["4️⃣ El PRM dice:<br/>'mi authorization server<br/>es Keycloak, realm MyRealm'"]
    D --> E["5️⃣ Cliente hace el<br/>flujo OAuth con Keycloak"]
    E --> F["6️⃣ Reintenta con<br/>Authorization: Bearer"]
```

El **Protected Resource Metadata (PRM, RFC 9728)** es un JSON público que todo
MCP server protegido **debe** publicar. El nuestro:

```json
{
  "resource": "http://mcp.localhost/mcp",
  "authorization_servers": ["http://keycloak.localhost/realms/MyRealm"],
  "bearer_methods_supported": ["header"]
}
```

Pruébalo: `curl http://mcp.localhost/.well-known/oauth-protected-resource`

---

## 3. Las dos arquitecturas de este repo frente al spec

### Arquitectura 1 (`mcp-oauth.localhost`): OAuth integrado — 100% del flujo

El servidor valida los JWT por sí mismo (FastMCP `JWTVerifier`) y publica su PRM
(`RemoteAuthProvider`). Cumple el rol de *resource server* tal como lo pide el
spec: audiencia validada, Bearer tokens, 401 correcto, metadata publicada.

### Arquitectura 2 (`mcp.localhost`): proxy desacoplado — el 90%

El servidor **no tiene código de auth**; oauth2-proxy decide por él. Con los dos
"gaps" resueltos, un cliente MCP con token pasa perfectamente:

- **Gap 1 resuelto** — oauth2-proxy acepta `Authorization: Bearer <jwt>` además
  de cookies (`OAUTH2_PROXY_SKIP_JWT_BEARER_TOKENS=true` +
  `OAUTH2_PROXY_OIDC_EXTRA_AUDIENCES=mcp-server`). Valida firma, issuer y
  audience contra Keycloak, igual que lo haría el server.
- **Gap 2 resuelto** — el PRM se sirve públicamente en
  `mcp.localhost/.well-known/oauth-protected-resource` (una ruta estática en el
  server, con un router de Traefik **sin** middleware de auth).

### El 90%: lo que SÍ funciona hoy en la Arquitectura 2

```mermaid
sequenceDiagram
    participant C as Cliente MCP<br/>(con token)
    participant T as Traefik
    participant O as OAuth2-Proxy
    participant K as Keycloak
    participant M as MCP Server<br/>(cero código de auth)

    rect rgb(220, 245, 220)
    Note over C,M: ✅ Descubrimiento (Gap 2 resuelto)
    C->>T: GET /.well-known/oauth-protected-resource
    T->>M: (router sin middleware de auth)
    M-->>C: { authorization_servers: [Keycloak] }
    C->>K: Flujo OAuth → obtiene JWT (aud=mcp-server)
    end

    rect rgb(220, 245, 220)
    Note over C,M: ✅ Acceso con Bearer (Gap 1 resuelto)
    C->>T: POST /mcp + Authorization: Bearer <jwt>
    T->>O: forwardAuth /oauth2/auth (reenvía el header)
    O->>O: Valida JWT: firma (JWKS de Keycloak),<br/>issuer y audience — sin cookies
    O-->>T: 202 OK + X-Auth-Request-Email, Authorization
    T->>M: request + headers de identidad
    M-->>C: Respuesta MCP ✅
    end

    rect rgb(220, 245, 220)
    Note over C,M: ✅ El navegador sigue funcionando igual (cookies)
    end
```

Resultado práctico: **el mismo token de Keycloak funciona en ambas
arquitecturas** (`python client_demo.py` lo demuestra, pasos 3 y 4).

### El 10%: lo que falta y por qué

El spec dice que cuando el server rechaza con 401, la respuesta **debería**
incluir un header `WWW-Authenticate` apuntando al PRM:

```
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer resource_metadata="http://mcp.localhost/.well-known/oauth-protected-resource"
```

Ese header es el "cartel oficial" que le dice al cliente dónde empezar. Nuestro
oauth2-proxy no sabe emitirlo: su 401 viene pensado para humanos (la página HTML
de login). Ahí está el 10%:

```mermaid
sequenceDiagram
    participant C as Cliente MCP<br/>(SIN token, primera vez)
    participant T as Traefik
    participant O as OAuth2-Proxy
    participant M as MCP Server

    C->>T: POST /mcp (sin Authorization)
    T->>O: forwardAuth /oauth2/auth
    O-->>T: 401 (sin sesión, sin bearer)

    rect rgb(250, 225, 225)
    Note over T,C: ❌ EL 10% QUE FALTA
    T-->>C: 401 + página HTML de sign-in<br/>SIN header WWW-Authenticate<br/>SIN puntero al resource_metadata
    Note over C: El cliente no recibe la señal<br/>estándar de "dónde autenticarse"
    end

    rect rgb(255, 246, 220)
    Note over C: 🩹 La red de seguridad del spec:<br/>ante un 401 "pelado", el cliente PUEDE<br/>derivar la URL del PRM desde la URL<br/>del server (well-known por defecto,<br/>RFC 9728). Los clientes reales lo hacen.
    C->>T: GET /.well-known/oauth-protected-resource
    T-->>C: ✅ PRM (Gap 2) → el flujo continúa
    end
```

Y el mapa completo de decisiones del cliente, para ver dónde cae cada caso:

```mermaid
flowchart TD
    A[Cliente MCP llama al server] --> B{¿Respuesta?}
    B -->|200| Z[✅ Todo OK]
    B -->|401| C{¿Trae WWW-Authenticate<br/>con resource_metadata?}
    C -->|Sí — spec completo| D[Sigue el puntero al PRM]
    C -->|"No — nuestro caso (el 10%)"| E[🩹 Fallback: adivina el PRM en<br/>/.well-known/oauth-protected-resource]
    D --> F[Descubre Keycloak en el PRM]
    E --> F
    F --> G[Flujo OAuth 2.1 + PKCE<br/>con parámetro resource]
    G --> H[Reintenta con Bearer]
    H --> Z

    style E fill:#fff3cd,stroke:#b8860b,color:#000
    style C fill:#f8d7da,stroke:#a94442,color:#000
```

**¿Por qué no lo arreglamos?** Se puede, pero no limpiamente: habría que
interceptar los 401 de oauth2-proxy y reescribir headers (otro servicio, otra
pieza que mantener). Esta es exactamente la carencia que los **MCP gateways**
comerciales (Kong, Cloudflare, agentgateway…) resuelven de fábrica: son proxies
desacoplados que hablan el flujo MCP completo, header incluido. Es la moraleja
de la comparación: *el patrón desacoplado sobrevive, pero el proxy tiene que
aprender a hablar MCP*.

---

## 4. Tabla de cumplimiento del spec (revisión 2026-07-28)

| Requisito del spec | Arq. 1 (integrado) | Arq. 2 (proxy) |
|---|---|---|
| Server actúa como OAuth 2.1 resource server | ✅ | ✅ (lo hace el proxy) |
| Publica Protected Resource Metadata (RFC 9728) — MUST | ✅ | ✅ (Gap 2) |
| Valida audience del token (RFC 8707) — MUST | ✅ `aud=mcp-server` | ✅ (Gap 1) |
| Acepta `Authorization: Bearer` — MUST | ✅ | ✅ (Gap 1) |
| 401 con `WWW-Authenticate` → resource_metadata — SHOULD | ✅ | ❌ el 10% |
| Anuncia scopes en `WWW-Authenticate` — SHOULD | ⚠️ sin scopes custom aún | ❌ |
| `resource` parameter dinámico (RFC 8707 en el AS) | ⚠️ Keycloak no lo soporta (audience fijo vía mapper) | ⚠️ ídem |

---

## 5. Glosario rápido

- **JWT**: token firmado con los datos del usuario y del permiso. Se verifica con la clave pública de Keycloak (JWKS), sin llamar a Keycloak en cada request.
- **JWKS**: el "llavero" público de Keycloak (`/protocol/openid-connect/certs`). Con él, cualquier servicio verifica firmas offline.
- **Issuer (`iss`)**: quién emitió el token. Se valida siempre.
- **Audience (`aud`)**: para quién es el token. El server rechaza tokens de otros.
- **Scope**: qué permite hacer el token (permisos con nombre).
- **PRM (RFC 9728)**: JSON público donde el recurso dice quién es su authorization server.
- **PKCE**: extensión de OAuth que evita robo del código de autorización. Obligatoria en OAuth 2.1.
- **forwardAuth**: patrón de Traefik: antes de pasar un request al backend, le pregunta a un servicio externo (oauth2-proxy) si lo deja pasar.
- **Step-up authorization**: pedir más scopes sobre la marcha cuando una operación lo exige, sin perder los que ya tenías.

## 6. Para probar todo esto

```bash
./smoke_test.sh          # valida ambas arquitecturas, PRM y Bearer
python client_demo.py    # mismo token contra las dos arquitecturas
curl http://mcp.localhost/.well-known/oauth-protected-resource   # el PRM a mano
```
