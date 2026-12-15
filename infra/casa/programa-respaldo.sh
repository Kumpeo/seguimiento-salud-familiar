#!/usr/bin/env bash
# Revisa cada 30 minutos si el último respaldo tiene más de 23 horas. Si es así,
# ejecuta respaldo.sh. Un computador de casa puede estar apagado a cualquier hora,
# así que en vez de una hora fija se respalda apenas vuelve a estar encendido.
set -uo pipefail

OUT_DIR=${SALUD_DATA_DIR:-/datos}/respaldos
MAX_AGE_MIN=${SALUD_RESPALDO_CADA_MINUTOS:-1380}
STATUS=$OUT_DIR/ULTIMO-RESULTADO.txt

while true; do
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
