#!/usr/bin/env bash
# Ciclo del servicio de respaldo (cada 30 minutos):
# 1. Sube a OneDrive las copias legibles nuevas de los documentos (carpeta espejo).
#    Usa "rclone copy": agrega y actualiza, pero nunca borra nada en OneDrive.
# 2. Si el último respaldo cifrado tiene más de 23 horas, ejecuta respaldo.sh. Un computador
#    de casa puede estar apagado a cualquier hora, así que se respalda apenas vuelve a encenderse.
set -uo pipefail

DATA_DIR=${SALUD_DATA_DIR:-/datos}
CONFIG_DIR=${SALUD_CONFIG_DIR:-/config}
OUT_DIR=$DATA_DIR/respaldos
MIRROR_DIR=$DATA_DIR/espejo
MAX_AGE_MIN=${SALUD_RESPALDO_CADA_MINUTOS:-1380}
STATUS=$OUT_DIR/ULTIMO-RESULTADO.txt
MIRROR_STATUS=$OUT_DIR/ULTIMA-COPIA-ONEDRIVE.txt

while true; do
  if [[ -n ${SALUD_ONEDRIVE:-} && -d $MIRROR_DIR ]]; then
    if rclone copy --config "$CONFIG_DIR/rclone.conf" --exclude '.parcial-*' \
        "$MIRROR_DIR" "$SALUD_ONEDRIVE"; then
      printf '%s OK\n' "$(date '+%F %T')" > "$MIRROR_STATUS"
    else
      printf '%s ERROR (revisar: docker compose logs respaldo)\n' "$(date '+%F %T')" | tee "$MIRROR_STATUS"
    fi
  fi
  if [[ -z $(find "$OUT_DIR" -maxdepth 1 -name 'salud-*.tar.age' -mmin "-$MAX_AGE_MIN" 2>/dev/null) ]]; then
    echo "$(date '+%F %T') Iniciando respaldo"
    if /opt/salud/respaldo.sh; then
      result="OK"
    else
      result="ERROR (revisar: docker compose logs respaldo)"
    fi
    printf '%s %s\n' "$(date '+%F %T')" "$result" | tee "$STATUS"
  fi
  sleep "${SALUD_RESPALDO_REVISION_SEGUNDOS:-1800}"
done
