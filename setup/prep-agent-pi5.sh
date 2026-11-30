#!/bin/bash
# Jalankan SEKALI di tiap Raspberry Pi 5 yang akan jadi agent, SEBELUM install-agent.sh.
# Mengaktifkan cgroup memory (dimatikan secara default di Raspberry Pi OS / Debian 13
# "trixie"), yang dibutuhkan containerd/K3s untuk membatasi memori tiap Pod.
set -euo pipefail

BERKAS=/boot/firmware/cmdline.txt
TANDA=" cgroup_memory=1 cgroup_enable=memory"

if grep -q "cgroup_memory=1" "$BERKAS"; then
  echo "cgroup memory sudah aktif, tidak ada yang diubah."
  exit 0
fi

sudo cp "$BERKAS" "${BERKAS}.bak-k3s"
sudo sed -i "1s/\$/${TANDA}/" "$BERKAS"
echo "Isi $BERKAS sekarang (harus tetap SATU baris):"
cat "$BERKAS"
echo
echo "Cadangan disimpan di ${BERKAS}.bak-k3s. Reboot sekarang untuk menerapkan:"
echo "  sudo reboot"
