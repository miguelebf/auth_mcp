# MCP OAuth Authentication Patterns

Este repositorio demuestra dos patrones diferentes para implementar autenticación OAuth2/OIDC en servidores Model Context Protocol (MCP), comparando la integración directa versus el uso de un proxy de autenticación desacoplado.

## 🎯 Objetivo

Explorar y comparar dos enfoques arquitectónicos para la autenticación en servidores MCP:

1. **Integración Directa**: OAuth implementado dentro del servidor MCP
2. **Proxy Desacoplado**: Autenticación manejada por OAuth2-Proxy como middleware

## 🏗️ Arquitecturas

### Arquitectura 1: Integración Directa OAuth en MCP Server

En este patrón, el servidor MCP maneja directamente el flujo de autenticación OAuth2/OIDC.

```
[Cliente] → [MCP Server con OAuth] → [Keycloak/IdP]
```

**Características:**
- El servidor MCP incluye la lógica de autenticación
- Manejo directo de tokens y validación
- Mayor acoplamiento entre autenticación y lógica de negocio
- Control total sobre el flujo de autenticación

<!-- Diagrama Arquitectura 1 -->
*[ESPACIO RESERVADO PARA DIAGRAMA DE ARQUITECTURA DIRECTA]*

### Arquitectura 2: Proxy OAuth Desacoplado

En este patrón, OAuth2-Proxy actúa como middleware de autenticación, separando completamente la autenticación del servidor MCP.

```
[Cliente] → [Traefik] → [OAuth2-Proxy] → [MCP Server] 
                     ↕
                 [Keycloak/IdP]
```

**Características:**
- Separación de responsabilidades
- OAuth2-Proxy maneja toda la autenticación
- MCP Server se enfoca únicamente en la lógica de negocio
- Reutilizable para múltiples servicios
- Headers de autenticación inyectados automáticamente

<!-- Diagrama Arquitectura 2 -->
*[ESPACIO RESERVADO PARA DIAGRAMA DE ARQUITECTURA CON PROXY]*

## 📂 Estructura del Proyecto

```
├── mcp_server/              # Servidor MCP básico (sin OAuth integrado)
│   ├── main.py             # Servidor FastMCP de ejemplo
│   ├── requirements.txt    # Dependencias Python
│   ├── Dockerfile         # Imagen Docker
│   └── docker-compose.yml # Configuración para despliegue
├── mcp_server_oauth/       # [WIP] Servidor MCP con OAuth integrado
├── oauth2-proxy/           # Configuración OAuth2-Proxy
│   └── docker-compose.yml # Proxy de autenticación
├── keycloak/              # Proveedor de identidad
│   └── docker-compose.yml # Servidor Keycloak
├── traefik/               # Reverse proxy y load balancer
│   ├── docker-compose.yml # Configuración Traefik
│   └── traefik.yml        # Reglas de enrutamiento
└── n8n/                   # [Opcional] Herramienta de automatización
    └── docker-compose.yml
```

## 🚀 Configuración y Uso

### Prerrequisitos

- Docker y Docker Compose
- Puertos disponibles: 80, 8080, 4180, 8082

### Inicio Rápido

1. **Clonar el repositorio:**
   ```bash
   git clone <repository-url>
   cd auth_mcp
   ```

2. **Configurar Keycloak (Proveedor de Identidad):**
   ```bash
   cd keycloak
   docker-compose up -d
   ```

3. **Configurar Traefik (Reverse Proxy):**
   ```bash
   cd ../traefik
   docker-compose up -d
   ```

4. **Para Arquitectura con Proxy (Recomendado):**
   ```bash
   # Iniciar OAuth2-Proxy
   cd ../oauth2-proxy
   docker-compose up -d
   
   # Iniciar MCP Server
   cd ../mcp_server
   docker-compose up -d
   ```

### Acceso a los Servicios

- **Keycloak Admin**: http://keycloak.localhost (admin/admin)
- **MCP Server**: http://mcp.localhost
- **Traefik Dashboard**: http://localhost:8080
- **OAuth2-Proxy**: http://oauth.localhost

## 🔧 Configuración OAuth

### Keycloak Setup

1. Acceder a Keycloak admin console
2. Crear realm "MyRealm"
3. Crear cliente "mcp-oauth" con:
   - Client Protocol: openid-connect
   - Access Type: confidential
   - Valid Redirect URIs: `http://oauth.localhost/oauth2/callback`

### OAuth2-Proxy Configuración

El proxy está configurado para:
- Proveedor: Keycloak OIDC
- Inyección automática de headers de autenticación
- Manejo de cookies seguras
- Logging detallado para debugging

## 📊 Comparación de Arquitecturas

| Aspecto | Integración Directa | Proxy Desacoplado |
|---------|-------------------|-------------------|
| **Complejidad de Implementación** | Alta | Baja |
| **Separación de Responsabilidades** | Baja | Alta |
| **Reutilización** | Baja | Alta |
| **Control Granular** | Alto | Medio |
| **Mantenimiento** | Complejo | Simple |
| **Escalabilidad** | Media | Alta |
| **Debugging** | Complejo | Simple |

## 🛠️ Estado del Proyecto

- ✅ **Keycloak**: Configurado y funcional
- ✅ **Traefik**: Configurado con routing
- ✅ **OAuth2-Proxy**: Configurado e integrado
- ✅ **MCP Server Básico**: Funcional sin autenticación
- 🚧 **MCP Server con OAuth**: En desarrollo
- 📋 **Documentación**: En progreso

## 🎯 Casos de Uso

### Usar Proxy Desacoplado Cuando:
- Múltiples servicios necesitan autenticación
- Equipo separado maneja infraestructura de auth
- Se requiere flexibilidad en proveedores de identidad
- Prioridad en mantenibilidad y escalabilidad

### Usar Integración Directa Cuando:
- Control total sobre el flujo de autenticación
- Lógica de negocio fuertemente acoplada a autenticación
- Requisitos específicos de autorización
- Aplicación monolítica

## 🚧 Próximos Pasos

1. Completar implementación de `mcp_server_oauth/`
2. Agregar diagramas de arquitectura
3. Implementar tests de integración
4. Documentar patrones de autorización
5. Agregar métricas y observabilidad

## 📝 Contribución

Las contribuciones son bienvenidas. Por favor:

1. Fork el proyecto
2. Crear feature branch
3. Commit cambios
4. Push a la branch
5. Crear Pull Request

## 📄 Licencia

[Incluir información de licencia]

---

**Nota**: Este proyecto está en desarrollo activo. La implementación completa de ambas arquitecturas estará disponible próximamente.