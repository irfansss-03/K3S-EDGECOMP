#!/bin/bash
set -euo pipefail

FILE=/boot/firmware/cmdline.txt
FLAGS=" cgroup_memory=1 cgroup_enable=memory"

if grep -q "cgroup_memory=1" "$FILE"; then
  echo "Memory cgroup already enabled, nothing to change."
  exit 0
fi

sudo cp "$FILE" "${FILE}.bak-k3s"
sudo sed -i "1s/\$/${FLAGS}/" "$FILE"
echo "$FILE now reads (it must stay ONE line):"
cat "$FILE"
echo
echo "Backup saved to ${FILE}.bak-k3s. Now reboot:  sudo reboot"
