#!/bin/bash
# Pasang K3s sebagai AGENT (worker). Jalankan di tiap Raspberry Pi yang akan
# menjalankan Pod aplikasi beneran (di posttest ini: raspberrypi-a, raspberrypi-b).
#
# Jalankan prep-agent-pi5.sh + reboot dulu sebelum ini.
#
# Wajib diisi sebelum dijalankan:
#   SERVER_IP   IP/alamat server (hasil install-server.sh)
#   TOKEN       token join (hasil install-server.sh)
#
# Opsional:
#   IFACE       interface jaringan node ini (default: deteksi otomatis dari default route)
#               -- isi manual "eth0" kalau pakai kabel, atau "wlan0" kalau WiFi.
#               PENTING: kalau Pi ini pindah jaringan/WiFi nanti, --node-ip di SINI dan
#               K3S_URL bisa jadi basi -- lihat PANDUAN-DEMO.md bagian "insiden ganti IP".
set -euo pipefail

: "${SERVER_IP:?isi SERVER_IP=<ip-server> dulu}"
: "${TOKEN:?isi TOKEN=<token-dari-server> dulu}"

NODE_IP="$(hostname -I | awk '{print $1}')"
IFACE="${IFACE:-$(ip route show default | awk '{print $5; exit}')}"

curl -sfL https://get.k3s.io | \
  K3S_URL="https://${SERVER_IP}:6443" \
  K3S_TOKEN="${TOKEN}" \
  INSTALL_K3S_EXEC="agent \
    --node-name $(hostname) \
    --node-ip ${NODE_IP} \
    --flannel-iface ${IFACE}" sh -

echo
echo "Agent $(hostname) terpasang: node-ip=${NODE_IP}, flannel-iface=${IFACE}"
echo "Cek dari server: kubectl get nodes"
