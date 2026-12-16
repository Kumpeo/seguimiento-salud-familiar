#!/usr/bin/env bash
# Prepara un computador con Ubuntu Server (probado para un MacBook Air 2017) como servidor
# de Salud Familiar. Ejecutar una vez con: sudo bash instalar-ubuntu.sh
#
# Hace lo siguiente:
# - Driver Wi-Fi Broadcom de los Mac y conexión a tu red.
# - Docker, git, age, rclone, control de ventilador (mbpfan) y actualizaciones de seguridad.
# - Evita que el equipo se suspenda al cerrar la tapa y apaga la pantalla tras 1 minuto.
# - Firewall: nada entra desde internet; SSH solo desde la red de la casa.
# - Carpetas /srv/salud con permisos restringidos.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo" >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y docker.io docker-compose-v2 git age unattended-upgrades \
  ufw wpasupplicant mbpfan curl ca-certificates

# Wi-Fi de los MacBook (Broadcom BCM43xx). Requiere conexión (cable o teléfono por USB).
if lspci -nn | grep -qi 'network controller.*broadcom'; then
  apt-get install -y bcmwl-kernel-source
  modprobe -r b43 bcma ssb 2>/dev/null || true
  modprobe wl || true
fi
wifi=$(ls /sys/class/net | grep '^wl' | head -n1 || true)
if [[ -n $wifi ]] && ! grep -rqs "$wifi" /etc/netplan/; then
  read -r -p "Nombre de tu red Wi-Fi (SSID): " ssid
  read -r -s -p "Contraseña del Wi-Fi: " wifipass; echo
  umask 077
  cat > /etc/netplan/60-wifi.yaml <<NETPLAN
network:
  version: 2
  wifis:
    $wifi:
      dhcp4: true
      access-points:
        "$ssid":
          password: "$wifipass"
NETPLAN
  netplan apply
  echo "Wi-Fi configurado en $wifi."
fi

systemctl enable --now docker mbpfan
dpkg-reconfigure -f noninteractive unattended-upgrades
# Con el disco cifrado, un reinicio automático dejaría el equipo esperando la clave: no se reinicia solo.
printf 'Unattended-Upgrade::Automatic-Reboot "false";\n' > /etc/apt/apt.conf.d/52salud-sin-reinicio

# Portátil como servidor: ignorar la tapa y no suspender nunca.
install -d /etc/systemd/logind.conf.d
printf '[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\nHandleLidSwitchDocked=ignore\n' \
  > /etc/systemd/logind.conf.d/90-salud.conf
systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
if ! grep -q consoleblank /etc/default/grub; then
  sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT="/&consoleblank=60 /' /etc/default/grub
  update-grub
fi

# Firewall: Tailscale funciona sin puertos de entrada. SSH solo desde redes privadas de la casa.
ufw default deny incoming
ufw default allow outgoing
for net in 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12; do ufw allow from "$net" to any port 22 proto tcp; done
ufw --force enable
install -d /etc/ssh/sshd_config.d
printf 'PermitRootLogin no\n' > /etc/ssh/sshd_config.d/90-salud.conf
systemctl reload ssh 2>/dev/null || true

install -d -m 755 /srv/salud
install -d -m 700 /srv/salud/config /srv/salud/respaldos
if [[ -n ${SUDO_USER:-} ]]; then usermod -aG docker "$SUDO_USER"; fi
echo
echo "Listo. Cierra la sesión y vuelve a entrar para usar docker sin sudo."
echo "Sigue con el paso 3 de docs/servidor-macbook.md."
