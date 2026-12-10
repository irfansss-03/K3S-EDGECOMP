#!/bin/bash
# Install the K3s SERVER (control plane). Run on the Pi named "sirpannpi".
# The server is tainted so application Pods only run on the agents.
set -euo pipefail

K3S_VERSION="${K3S_VERSION:-v1.37.2+k3s1}"
SERVER_IP="${SERVER_IP:-$(hostname -I | awk '{print $1}')}"

curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="$K3S_VERSION" INSTALL_K3S_EXEC="server \
  --node-name $(hostname) \
  --tls-san ${SERVER_IP} \
  --disable traefik \
  --disable servicelb \
  --kube-controller-manager-arg node-monitor-grace-period=15s" sh -

echo "Waiting for the node to register..."
until sudo k3s kubectl get node "$(hostname)" >/dev/null 2>&1; do sleep 3; done
sudo k3s kubectl taint node "$(hostname)" node-role.kubernetes.io/control-plane=:NoSchedule --overwrite

echo
echo "Server ready."
echo "SERVER_IP=${SERVER_IP}"
echo "TOKEN=$(sudo cat /var/lib/rancher/k3s/server/node-token)"
echo "Keep the token private."
