"""Render a credential-free Keycloak import for the remote synthetic pilot."""

import json
from pathlib import Path


SOURCE = Path(__file__).with_name("salud-familiar-piloto-realm.json")
REMOTE_ORIGIN = "https://seguimiento-salud-familiar.onrender.com"


def render_realm():
    realm = json.loads(SOURCE.read_text(encoding="utf-8"))
    realm["sslRequired"] = "all"
    [web_client] = [
        client for client in realm["clients"]
        if client["clientId"] == "salud-familiar-web"
    ]
    web_client["webOrigins"] = [REMOTE_ORIGIN]
    web_client["redirectUris"] = [f"{REMOTE_ORIGIN}/"]
    return realm


if __name__ == "__main__":
    print(json.dumps(render_realm(), ensure_ascii=False, indent=2))
