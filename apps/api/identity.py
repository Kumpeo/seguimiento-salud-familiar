"""Validación de tokens de acceso del piloto Keycloak."""

from typing import Any
from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException

API_AUDIENCE = "salud-familiar-api"
WEB_CLIENT = "salud-familiar-web"


class TokenVerifier:
    def __init__(self, issuer: str, mfa_acr: str, jwks_url: str = ""):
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
        # En el servidor de casa el emisor público solo existe dentro de la red privada,
        # así que las llaves se leen por la red interna de Docker (por ejemplo
        # http://keycloak:8080/...). El emisor de los tokens se sigue validando igual.
        if jwks_url:
            jwks = urlsplit(jwks_url)
            if (
                not jwks.hostname or jwks.username is not None or jwks.query or jwks.fragment
                or jwks.scheme not in {"http", "https"}
            ):
                raise ValueError("La URL de llaves OIDC no es válida")
        self.keys = jwt.PyJWKClient(
            jwks_url or self.issuer + "/protocol/openid-connect/certs", timeout=5
        )

    def _verified_claims(self, token: str) -> dict[str, Any] | None:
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
            or not isinstance(claims["sub"], str)
            or not claims["sub"]
        ):
            return None
        return claims

    def __call__(self, token: str) -> str | None:
        claims = self._verified_claims(token)
        return claims["sub"] if claims is not None else None

    def verified_recipient(self, token: str) -> tuple[str, str] | None:
        """La invitación exige el correo verificado del mismo token autenticado."""
        claims = self._verified_claims(token)
        if claims is None or claims.get("email_verified") is not True:
            return None
        email = claims.get("email")
        if not isinstance(email, str) or not email.strip():
            return None
        return claims["sub"], email

