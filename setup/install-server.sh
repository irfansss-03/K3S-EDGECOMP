#!/bin/bash
# Pasang K3s sebagai SERVER (control-plane). Jalankan di Raspberry Pi yang akan
# jadi otak cluster (di posttest ini: "sirpannpi").
#
# Server sengaja TIDAK ikut menjalankan Pod aplikasi (lihat taint di bawah) --
# dia cuma mengatur, Pod web yang sesungguhnya jalan di node agent.
set -euo pipefail

# Ganti ke alamat Tailscale/LAN server kamu sendiri (dipakai di sertifikat TLS
# supaya agent & panel kontrol tetap bisa konek walau lewat jaringan itu).
TLS_SAN="${TLS_SAN:-$(hostname -I | awk '{print $1}')}"

curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="server \
  --node-name $(hostname) \
  --tls-san ${TLS_SAN} \
  --disable traefik \
  --disable servicelb" sh -

# Taint supaya node ini TIDAK PERNAH kebagian Pod aplikasi -- murni control-plane.
sudo k3s kubectl taint node "$(hostname)" node-role.kubernetes.io/control-plane=:NoSchedule --overwrite

echo
echo "Server siap. Token buat join agent (JAGA KERAHASIAANNYA):"
sudo cat /var/lib/rancher/k3s/server/node-token
echo
echo "IP server (dipakai agent & panel kontrol): ${TLS_SAN}"
