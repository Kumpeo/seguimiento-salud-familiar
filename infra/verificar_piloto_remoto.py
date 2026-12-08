"""Verifica los endpoints públicos del piloto sin credenciales."""
import argparse
import json
import sys
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


class SinRedirecciones(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def url_https(value):
    mensaje = "Se requiere una URL HTTPS válida sin credenciales, consulta ni fragmento."
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port
    except ValueError:
        raise argparse.ArgumentTypeError(mensaje) from None

    if port == 0 or any(char.isspace() for char in value):
        raise argparse.ArgumentTypeError(mensaje)
    if url.scheme != "https" or not host or url.username is not None or "?" in value or "#" in value:
        raise argparse.ArgumentTypeError(mensaje)
    return value.rstrip("/")


def leer_json(url):
    with build_opener(SinRedirecciones()).open(url, timeout=60) as respuesta:
        if respuesta.status != 200:
            raise ValueError("HTTP inesperado")
        datos = respuesta.read(65537)
        if len(datos) > 65536:
            raise ValueError("Respuesta demasiado grande")
        return json.loads(datos)


def comprobar_ruta_protegida(url):
    try:
        with build_opener(SinRedirecciones()).open(url, timeout=60):
            return False
    except HTTPError as error:
        with error:
            desafio = error.headers.get("WWW-Authenticate", "").split()
            return error.code == 401 and bool(desafio) and desafio[0].lower() == "bearer"
    except (HTTPException, OSError, ValueError):
        return False


def comprobar(app, issuer, leer=leer_json, verificar_ruta=comprobar_ruta_protegida):
    controles = (
        ("API", app + "/api/v1/health", {"environment": "pilot", "status": "ok"}),
        ("Base configurada", app + "/api/v1/ready", {"status": "ok"}),
        ("Emisor de identidad", issuer + "/.well-known/openid-configuration", {"issuer": issuer}),
    )
    correcto = True
    for nombre, url, esperado in controles:
        try:
            resultado = leer(url)
            valido = isinstance(resultado, dict) and all(
                resultado.get(campo) == valor for campo, valor in esperado.items()
            )
        except (HTTPException, OSError, ValueError):
            valido = False
        print(f"{nombre}: {'OK' if valido else 'FALLÓ'}")
        correcto = correcto and valido
    protegida = verificar_ruta(app + "/api/v1/expedientes/preflight-sintetico")
    print(f"Ruta de expedientes sin sesión: {'OK' if protegida else 'FALLÓ'}")
    correcto = correcto and protegida
    print("La verificación autenticada del piloto integrado se realiza por separado.")
    return correcto


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=url_https)
    parser.add_argument("--issuer", required=True, type=url_https)
    args = parser.parse_args()
    return 0 if comprobar(args.app, args.issuer) else 1


if __name__ == "__main__":
    sys.exit(main())
