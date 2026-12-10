#!/bin/bash
# Install the K3s AGENT (worker). Run on "raspberrypi-a" and "raspberrypi-b".
# Usage: SERVER_IP=<server-ip> TOKEN=<token> bash setup/install-agent.sh
# Optional: IFACE=eth0|wlan0 (default: interface of the default route)
set -euo pipefail

: "${SERVER_IP:?set SERVER_IP=<server-ip>}"
: "${TOKEN:?set TOKEN=<token printed by install-server.sh>}"

K3S_VERSION="${K3S_VERSION:-v1.37.2+k3s1}"
IFACE="${IFACE:-$(ip route show default | awk '{print $5; exit}')}"
NODE_IP="$(ip -4 -o addr show dev "$IFACE" | awk '{print $4}' | cut -d/ -f1 | head -1)"

curl -sfL https://get.k3s.io | \
  INSTALL_K3S_VERSION="$K3S_VERSION" \
  K3S_URL="https://${SERVER_IP}:6443" \
  K3S_TOKEN="${TOKEN}" \
  INSTALL_K3S_EXEC="agent \
    --node-name $(hostname) \
    --node-ip ${NODE_IP} \
    --flannel-iface ${IFACE} \
    --kubelet-arg node-status-update-frequency=2s" sh -

echo
echo "Agent $(hostname) installed: node-ip=${NODE_IP}, interface=${IFACE}"
echo "Check on the server:  sudo k3s kubectl get nodes"
