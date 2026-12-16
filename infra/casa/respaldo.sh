#!/usr/bin/env bash
# Respaldo diario cifrado: base de la aplicación y originales de documentos.
#
# El servidor solo tiene la clave pública (config/respaldo.pub): puede cifrar
# pero no descifrar. La clave privada se guarda fuera del servidor (gestor de contraseñas
# y una copia impresa), y solo se usa para restaurar.
#
# Orden: primero el volcado y después los documentos. Los originales son inmutables y se
# escriben antes de confirmar su fila, así que todo documento citado por el volcado ya
# existe cuando se copia la carpeta.
set -euo pipefail

CONFIG_DIR=${SALUD_CONFIG_DIR:-/config}
DATA_DIR=${SALUD_DATA_DIR:-/datos}
RECIPIENT=$CONFIG_DIR/respaldo.pub
OUT_DIR=$DATA_DIR/respaldos
KEEP_LOCAL=${SALUD_RESPALDO_LOCALES:-7}
KEEP_REMOTE_DAYS=${SALUD_RESPALDO_DIAS_REMOTOS:-30}
# Carpeta de OneDrive (remoto rclone), por ejemplo "onedrive:Salud Familiar". Vacío: solo local.
ONEDRIVE=${SALUD_ONEDRIVE:-}
# Comando que antecede a pg_dump; en el contenedor de respaldo es "env" (PGHOST apunta a postgres).
read -r -a PG_RUN <<< "${SALUD_PG_RUN:-env}"

[[ -s $RECIPIENT ]] || { echo "Falta la clave pública $RECIPIENT" >&2; exit 1; }
umask 077
mkdir -p "$OUT_DIR"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
work=$(mktemp -d "$OUT_DIR/.trabajo-XXXXXX")
trap 'rm -rf "$work"' EXIT

"${PG_RUN[@]}" pg_dump -U salud -Fc salud > "$work/salud.dump"
tar -C "$DATA_DIR" -cf "$work/documentos.tar" documentos
(cd "$work" && sha256sum salud.dump documentos.tar > SHA256SUMS)
printf 'formato=salud-respaldo-2\ncreado=%s\n' "$stamp" > "$work/VERSION"

package="$OUT_DIR/salud-$stamp.tar.age"
tar -C "$work" -cf - VERSION SHA256SUMS salud.dump documentos.tar \
  | age --encrypt --recipients-file "$RECIPIENT" --output "$package.parcial"
mv "$package.parcial" "$package"
echo "Respaldo local: $package ($(du -h "$package" | cut -f1))"

failed=0
if [[ -n $ONEDRIVE ]]; then
  destination="$ONEDRIVE/_respaldos"
  if rclone copy --config "$CONFIG_DIR/rclone.conf" "$package" "$destination"; then
    rclone delete --config "$CONFIG_DIR/rclone.conf" --min-age "${KEEP_REMOTE_DAYS}d" \
      --include 'salud-*.tar.age' "$destination" || true
    echo "Copiado a $destination"
  else
    echo "ERROR: no se pudo copiar a $destination" >&2
    failed=1
  fi
fi

# Conserva solo los últimos respaldos locales.
ls -1t "$OUT_DIR"/salud-*.tar.age 2>/dev/null | tail -n +"$((KEEP_LOCAL + 1))" | xargs -r rm --
exit "$failed"
