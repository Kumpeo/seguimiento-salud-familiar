#!/usr/bin/env bash
# Restaura un respaldo cifrado en un servidor nuevo y verifica cada original.
#
# Uso: restaurar.sh <salud-AAAAMMDDTHHMMSSZ.tar.age> <clave-privada-age>
#
# Requisitos: PostgreSQL recién creado por compose (solo el servicio postgres en marcha),
# la carpeta de documentos inexistente o vacía y la aplicación detenida.
set -euo pipefail

package=${1:?Indica el archivo de respaldo}
identity=${2:?Indica la clave privada de age}
DATA_DIR=${SALUD_DATA_DIR:-/datos}
DOCS_DIR=$DATA_DIR/documentos
read -r -a PG_RUN <<< "${SALUD_PG_RUN:-env}"

if [[ -d $DOCS_DIR ]] && [[ -n $(ls -A "$DOCS_DIR") ]]; then
  echo "La carpeta $DOCS_DIR no está vacía; no se sobrescribe." >&2
  exit 1
fi

umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

age --decrypt --identity "$identity" "$package" | tar -C "$work" -xf -
grep -qxE 'formato=salud-respaldo-[12]' "$work/VERSION" || { echo "Formato de respaldo desconocido" >&2; exit 1; }
(cd "$work" && sha256sum --check --quiet SHA256SUMS)
echo "Paquete íntegro: $(grep creado "$work/VERSION")"

# Los respaldos antiguos (formato 1) traían además la base de Keycloak, que ya no se usa.
"${PG_RUN[@]}" pg_restore -U salud --dbname salud --clean --if-exists --no-owner --role salud \
  --exit-on-error < "$work/salud.dump"
echo "Base salud restaurada"

mkdir -p "$DATA_DIR"
tar -C "$DATA_DIR" -xf "$work/documentos.tar"
chown -R "${SALUD_DOCS_OWNER:-65532:65532}" "$DOCS_DIR" 2>/dev/null || true
chmod 700 "$DOCS_DIR"

# Cada fila de documents_all (incluidas las anuladas) debe tener su original con el mismo hash.
"${PG_RUN[@]}" psql -U salud -d salud -At -F ' ' \
  -c "SELECT storage_key, sha256, size_bytes FROM documents_all ORDER BY storage_key" > "$work/manifest.txt"
python3 - "$DOCS_DIR" "$work/manifest.txt" <<'PY'
import hashlib
import sys
import uuid
from pathlib import Path

docs, manifest = Path(sys.argv[1]), Path(sys.argv[2]).read_text().split("\n")
rows = [line.split(" ") for line in manifest if line.strip()]
for key, digest, size in rows:
    path = docs / uuid.UUID(key).hex
    data = path.read_bytes()
    if len(data) != int(size) or hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"Original inconsistente: {path.name}")
print(f"{len(rows)} originales verificados")
PY
echo "Restauración completa. Inicia el resto de servicios con docker compose up -d."
echo "Si la carpeta espejo de OneDrive se perdió: docker compose exec app python -m apps.api.document_mirror"
