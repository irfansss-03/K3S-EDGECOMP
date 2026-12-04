#!/bin/sh
# Dipasang di tiap Pi agent: /usr/local/sbin/k3sgui-agen (milik root).
# Dipaksa lewat authorized_keys: kunci milik web kontrol hanya bisa menjalankan dua hal ini.
PATH=/usr/sbin:/usr/bin:/sbin:/bin
case "${SSH_ORIGINAL_COMMAND:-}" in
  matikan)  sudo -n systemctl stop k3s-agent && sudo -n /usr/local/bin/k3s-killall.sh >/dev/null 2>&1 ;;
  hidupkan) sudo -n systemctl start --no-block k3s-agent ;;
  suhu)     cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null ;;
  *) echo "perintah ditolak" >&2; exit 2 ;;
esac
