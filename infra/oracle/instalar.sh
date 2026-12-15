#!/usr/bin/env bash
# Prepara una VM Ubuntu 24.04 (Arm) de Oracle Cloud Always Free para Salud Familiar.
# Ejecutar como root después de clonar el repositorio en /srv/salud/app.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo" >&2; exit 1; }
REPO_DIR=/srv/salud/app
[[ -f $REPO_DIR/infra/oracle/compose.yaml ]] || { echo "Clona el repositorio en $REPO_DIR primero" >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y docker.io docker-compose-v2 age rclone unattended-upgrades git python3 netfilter-persistent
systemctl enable --now docker

# Actualizaciones automáticas de seguridad del sistema.
dpkg-reconfigure -f noninteractive unattended-upgrades

# Las imágenes de Ubuntu en OCI rechazan todo salvo SSH en iptables: abrir 80 y 443.
for rule in "-p tcp --dport 80" "-p tcp --dport 443" "-p udp --dport 443"; do
  # shellcheck disable=SC2086
  iptables -C INPUT $rule -m conntrack --ctstate NEW -j ACCEPT 2>/dev/null ||
    iptables -I INPUT 1 $rule -m conntrack --ctstate NEW -j ACCEPT
done
netfilter-persistent save

# SSH solo con llave.
install -d /etc/ssh/sshd_config.d
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' \
  > /etc/ssh/sshd_config.d/90-salud.conf
systemctl reload ssh

# Carpetas de datos. Los documentos y firmas pertenecen al usuario sin privilegios de la imagen (65532).
install -d -m 700 /srv/salud/config /srv/salud/respaldos
install -d -m 700 /srv/salud/postgres
install -d -m 700 -o 65532 -g 65532 /srv/salud/documentos /srv/salud/clamav
install -d -m 700 /srv/salud/caddy/data /srv/salud/caddy/config

[[ -f /srv/salud/config/salud.env ]] || {
  install -m 600 "$REPO_DIR/infra/oracle/env.example" /srv/salud/config/salud.env
  echo "Completa /srv/salud/config/salud.env antes de iniciar los servicios."
}

install -m 644 "$REPO_DIR/infra/oracle/systemd/salud-respaldo.service" /etc/systemd/system/
install -m 644 "$REPO_DIR/infra/oracle/systemd/salud-respaldo.timer" /etc/systemd/system/
systemctl daemon-reload
echo "Listo. Sigue los pasos de docs/produccion-oracle.md."
