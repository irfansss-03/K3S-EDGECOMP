#!/bin/bash
# Install the web control panel. Run on the SERVER, from the repository folder.
# Usage: AGENT_A_IP=<ip> AGENT_B_IP=<ip> [AGENT_USER=raspi] [SERVER_IP=<ip>] bash setup/install-panel.sh
# The panel password is asked interactively (or taken from PANEL_PASSWORD).
set -euo pipefail

: "${AGENT_A_IP:?set AGENT_A_IP=<ip of raspberrypi-a>}"
: "${AGENT_B_IP:?set AGENT_B_IP=<ip of raspberrypi-b>}"
AGENT_USER="${AGENT_USER:-raspi}"
SERVER_IP="${SERVER_IP:-$(hostname -I | awk '{print $1}')}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"

if [ -z "${PANEL_PASSWORD:-}" ]; then
  read -rsp "Choose a panel password (user: admin): " PANEL_PASSWORD
  echo
fi
[ -n "$PANEL_PASSWORD" ] || { echo "Password must not be empty."; exit 1; }

id k3sgui >/dev/null 2>&1 || sudo useradd -r -s /usr/sbin/nologin k3sgui
sudo mkdir -p /opt/k3sgui /var/lib/k3sgui

TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
PANEL_PASSWORD="$PANEL_PASSWORD" python3 "$REPO/setup/configure-panel.py" \
  "$REPO/kontrol/kontrol.py" "$TMP" "$SERVER_IP" "$AGENT_A_IP" "$AGENT_B_IP" "$AGENT_USER"
sudo install -m 640 -o k3sgui -g k3sgui "$TMP" /opt/k3sgui/kontrol.py
sudo install -m 644 -o k3sgui -g k3sgui "$REPO/kontrol/index.html" /opt/k3sgui/index.html

# the sudo wrapper reads the manifests from this folder
sed "s#^MANIFEST=.*#MANIFEST=${REPO}#" "$REPO/kontrol/k3sgui-aksi.sh" > "$TMP"
sudo install -m 750 -o root -g root "$TMP" /usr/local/sbin/k3sgui-aksi
echo 'k3sgui ALL=(root) NOPASSWD: /usr/local/sbin/k3sgui-aksi' | sudo tee /etc/sudoers.d/k3sgui >/dev/null
sudo chmod 440 /etc/sudoers.d/k3sgui
sudo visudo -cf /etc/sudoers.d/k3sgui >/dev/null

sudo chown -R k3sgui:k3sgui /var/lib/k3sgui
sudo test -f /var/lib/k3sgui/id || sudo -u k3sgui ssh-keygen -q -t ed25519 -N "" -C k3sgui-panel -f /var/lib/k3sgui/id
ssh-keyscan -t ed25519 "$AGENT_A_IP" "$AGENT_B_IP" 2>/dev/null | sudo tee /var/lib/k3sgui/known_hosts >/dev/null
sudo chown k3sgui:k3sgui /var/lib/k3sgui/known_hosts
sudo chmod 600 /var/lib/k3sgui/known_hosts

sudo install -m 644 "$REPO/kontrol/k3sgui.service" /etc/systemd/system/k3sgui.service
sudo systemctl daemon-reload
sudo systemctl enable k3sgui >/dev/null
sudo systemctl restart k3sgui

echo
echo "Panel running at http://${SERVER_IP}:8080 (user: admin)"
echo
echo "Now run this on EACH agent, inside the repository folder:"
echo
echo "SERVER_IP=${SERVER_IP} PUBKEY='$(sudo cat /var/lib/k3sgui/id.pub)' bash setup/install-panel-agent.sh"
