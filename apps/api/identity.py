"""Validación de tokens de acceso del piloto Keycloak."""

from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException

API_AUDIENCE = "salud-familiar-api"
WEB_CLIENT = "salud-familiar-web"


class TokenVerifier:
    def __init__(self, issuer: str, mfa_acr: str):
        url = urlsplit(issuer)
        if (
            not url.hostname or url.username is not None or url.query or url.fragment
            or url.scheme not in {"http", "https"}
            or (url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"})
        ):
            raise ValueError("El emisor OIDC debe usar HTTPS o loopback local")
        self.issuer = issuer.rstrip("/")
        if mfa_acr in {"0", "1"}:
            raise ValueError("Configura un ACR específico del flujo multifactor del piloto")
        self.mfa_acr = mfa_acr
        self.keys = jwt.PyJWKClient(
            self.issuer + "/protocol/openid-connect/certs", timeout=5
        )

    def __call__(self, token: str) -> str | None:
        try:
            signing_key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=API_AUDIENCE,
                options={"require": ["exp", "iat", "sub"]},
            )
        except jwt.PyJWKClientConnectionError as exc:
            raise HTTPException(503, "Identidad temporalmente no disponible") from exc
        except jwt.PyJWTError:
            return None
        if (
            claims.get("typ") != "Bearer"
            or claims.get("azp") != WEB_CLIENT
            or claims.get("acr") != self.mfa_acr
            or not claims["sub"]
        ):
            return None
        return claims["sub"]
