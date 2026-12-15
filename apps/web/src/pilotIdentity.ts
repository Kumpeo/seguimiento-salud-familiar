/// <reference types="vite/client" />

const clientId = 'salud-familiar-web'
const callback = window.location.origin + '/'
const flowKey = 'salud-pilot-pkce'
const configuredIssuer = import.meta.env.VITE_SALUD_OIDC_ISSUER || (
  window.location.origin === 'http://127.0.0.1:5173'
    ? 'http://127.0.0.1:8080/realms/salud-familiar-piloto'
    : ''
)

function issuer(): string {
  const value = new URL(configuredIssuer)
  if (value.username || value.password || value.search || value.hash ||
      (value.protocol !== 'https:' &&
      !(value.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(value.hostname)))) {
    throw new Error('Emisor no válido')
  }
  return value.href.replace(/\/$/, '')
}

function base64url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export const hasIdentity = Boolean(configuredIssuer)

export async function beginLogin() {
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)))
  const state = base64url(crypto.getRandomValues(new Uint8Array(32)))
  const challenge = base64url(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))))
  const endpoint = issuer() + '/protocol/openid-connect/auth'
  sessionStorage.setItem(flowKey, JSON.stringify({ state, verifier }))
  const params = new URLSearchParams({
    client_id: clientId, redirect_uri: callback, response_type: 'code',
    scope: 'openid', code_challenge: challenge, code_challenge_method: 'S256',
    state, acr_values: '2', prompt: 'login',
  })
  window.location.assign(endpoint + '?' + params)
}

export function endIdentitySession() {
  const endpoint = issuer() + '/protocol/openid-connect/logout'
  const params = new URLSearchParams({ client_id: clientId, post_logout_redirect_uri: callback })
  window.location.assign(endpoint + '?' + params)
}

export type Session = { token: string; expiresAt: number }

export async function finishLogin(): Promise<Session | null> {
  const params = new URLSearchParams(window.location.search)
  if (!params.has('code') && !params.has('error')) return null
  const saved = sessionStorage.getItem(flowKey)
  sessionStorage.removeItem(flowKey)
  history.replaceState(null, '', callback)
  if (!saved || params.has('error')) throw new Error('Inicio de sesión no confirmado')
  const { state, verifier } = JSON.parse(saved)
  if (typeof state !== 'string' || typeof verifier !== 'string' || params.get('state') !== state) {
    throw new Error('Inicio de sesión no confirmado')
  }
  const code = params.get('code')
  if (!code) throw new Error('Inicio de sesión no confirmado')
  const response = await fetch(issuer() + '/protocol/openid-connect/token', {
    method: 'POST', cache: 'no-store', redirect: 'error',
    body: new URLSearchParams({
      client_id: clientId, redirect_uri: callback,
      grant_type: 'authorization_code', code, code_verifier: verifier,
    }),
    signal: AbortSignal.timeout(15000),
  })
  if (!response.ok) throw new Error('Inicio de sesión no confirmado')
  const result: unknown = await response.json()
  if (typeof result !== 'object' || result === null ||
      !('access_token' in result) || typeof result.access_token !== 'string' ||
      !('expires_in' in result) || typeof result.expires_in !== 'number' ||
      !Number.isFinite(result.expires_in) || result.expires_in <= 0) {
    throw new Error('Respuesta de sesión no válida')
  }
  return { token: result.access_token, expiresAt: Date.now() + result.expires_in * 1000 }
}
