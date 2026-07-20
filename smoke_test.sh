#!/usr/bin/env bash
# Smoke test de la demo: correr antes de presentar.
# Valida ambas arquitecturas y que el bypass esté cerrado.
set -u

PASS=0
FAIL=0

ok()   { echo "  ✅ $1"; PASS=$((PASS + 1)); }
bad()  { echo "  ❌ $1"; FAIL=$((FAIL + 1)); }

echo "== Infraestructura =="

if curl -sf --max-time 5 http://whoami.localhost >/dev/null; then
  ok "Traefik enruta (whoami.localhost responde)"
else
  bad "Traefik no responde en whoami.localhost"
fi

if curl -sf --max-time 5 http://keycloak.localhost/realms/MyRealm/.well-known/openid-configuration >/dev/null; then
  ok "Keycloak sirve el realm MyRealm (discovery OIDC)"
else
  bad "Keycloak no responde el discovery de MyRealm"
fi

TOKEN=$(curl -sf --max-time 5 -X POST \
  http://keycloak.localhost/realms/MyRealm/protocol/openid-connect/token \
  -d "grant_type=password&client_id=mcp-oauth&client_secret=cKGycrUgDWI694WL1oYKpaugdQghNLbT&username=demo&password=demo" \
  | python3 -c "import json,sys; print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)
if [ -n "${TOKEN}" ]; then
  ok "Keycloak emite tokens (password grant, usuario demo)"
else
  bad "Keycloak no emitió token para el usuario demo"
fi

echo "== Arquitectura 2: proxy desacoplado (mcp.localhost) =="

CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://mcp.localhost/mcp)
case "$CODE" in
  302|401|403) ok "Sin sesión → bloqueado por oauth2-proxy (HTTP $CODE)" ;;
  *) bad "Sin sesión debería bloquear, pero respondió HTTP $CODE" ;;
esac

if curl -sf --max-time 3 http://localhost:8082/mcp >/dev/null 2>&1; then
  bad "BYPASS ABIERTO: el MCP server responde directo en :8082 sin auth"
else
  ok "Bypass cerrado: no hay acceso directo al MCP server (:8082)"
fi

if curl -sf --max-time 5 http://mcp.localhost/.well-known/oauth-protected-resource | grep -q authorization_servers; then
  ok "Protected Resource Metadata público en mcp.localhost (RFC 9728)"
else
  bad "Falta el Protected Resource Metadata en mcp.localhost"
fi

if [ -n "${TOKEN}" ]; then
  if curl -sf --max-time 5 -X POST http://mcp.localhost/mcp \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"1.0"}}}' \
    | grep -q serverInfo; then
    ok "Bearer token aceptado por oauth2-proxy (clientes MCP sin navegador)"
  else
    bad "oauth2-proxy no aceptó el Bearer token"
  fi
fi

echo "== Arquitectura 1: OAuth integrado (mcp-oauth.localhost) =="

CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -X POST \
  http://mcp-oauth.localhost/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"1.0"}}}')
if [ "$CODE" = "401" ]; then
  ok "Sin token → 401 (el servidor valida JWT por sí mismo)"
else
  bad "Sin token debería dar 401, pero respondió HTTP $CODE"
fi

if [ -n "${TOKEN}" ]; then
  if curl -sf --max-time 5 -X POST http://mcp-oauth.localhost/mcp \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"1.0"}}}' \
    | grep -q serverInfo; then
    ok "Con token válido → initialize OK"
  else
    bad "Con token válido el initialize falló"
  fi
else
  bad "Sin token de Keycloak no se puede probar el acceso autenticado"
fi

if curl -sf --max-time 5 http://mcp-oauth.localhost/.well-known/oauth-protected-resource/mcp 2>/dev/null | grep -q authorization_servers \
  || curl -sf --max-time 5 http://mcp-oauth.localhost/.well-known/oauth-protected-resource 2>/dev/null | grep -q authorization_servers; then
  ok "Protected Resource Metadata publicado (RFC 9728)"
else
  bad "No se encontró el Protected Resource Metadata"
fi

echo ""
echo "Resultado: ${PASS} OK, ${FAIL} fallos"
[ "$FAIL" -eq 0 ]
