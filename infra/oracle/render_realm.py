"""Genera el realm de Keycloak para producción: sin cuentas ficticias y con el origen real."""

import json
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "identity" / "salud-familiar-piloto-realm.json"
REALM = "salud-familiar"


def render_realm(origin: str, reset_password: bool) -> dict:
    if not origin.startswith("https://") or origin.rstrip("/") != origin or origin.count("/") != 2:
        raise ValueError("El origen debe ser https://host, sin ruta ni barra final")
    realm = json.loads(SOURCE.read_text(encoding="utf-8"))
    realm["realm"] = REALM
    realm["sslRequired"] = "external"
    realm["registrationAllowed"] = False
    realm["resetPasswordAllowed"] = reset_password
    realm["bruteForceProtected"] = True
    realm.pop("users", None)
    [web_client] = [client for client in realm["clients"] if client["clientId"] == "salud-familiar-web"]
    web_client["webOrigins"] = [origin]
    web_client["redirectUris"] = [f"{origin}/"]
    web_client["attributes"] = {**web_client.get("attributes", {}), "post.logout.redirect.uris": f"{origin}/"}
    return realm


if __name__ == "__main__":
    print(json.dumps(render_realm(sys.argv[1], sys.argv[2:] == ["--reset-password"]), ensure_ascii=False, indent=2))
