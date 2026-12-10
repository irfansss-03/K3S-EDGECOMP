#!/bin/bash
# Let the control panel stop/start K3s and read the temperature on this agent.
# Run on EACH agent as the agent user (not root). install-panel.sh prints the exact command.
set -euo pipefail

: "${SERVER_IP:?set SERVER_IP=<server-ip>}"
: "${PUBKEY:?set PUBKEY='<public key printed by install-panel.sh>'}"
[ "$(id -u)" -ne 0 ] || { echo "Run as the normal agent user, not root."; exit 1; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"

sudo install -m 755 -o root -g root "$REPO/kontrol/k3sgui-agen.sh" /usr/local/sbin/k3sgui-agen
echo "$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl stop k3s-agent, /usr/bin/systemctl start --no-block k3s-agent, /usr/local/bin/k3s-killall.sh" \
  | sudo tee /etc/sudoers.d/k3sgui-agent >/dev/null
sudo chmod 440 /etc/sudoers.d/k3sgui-agent
sudo visudo -cf /etc/sudoers.d/k3sgui-agent >/dev/null

mkdir -p ~/.ssh
touch ~/.ssh/authorized_keys
sed -i '/ k3sgui-panel$/d' ~/.ssh/authorized_keys
echo "restrict,from=\"${SERVER_IP}\",command=\"/usr/local/sbin/k3sgui-agen\" ${PUBKEY}" >> ~/.ssh/authorized_keys
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys

echo "Done on $(hostname)."
