#!/bin/bash
# Dipasang di server: /usr/local/sbin/k3sgui-aksi (milik root).
# Satu-satunya perintah root yang boleh dijalankan user k3sgui lewat sudo.
set -u -o pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
MANIFEST=/home/sirpannpi/k3s-posttest   # sesuaikan dengan user di server
k() { /usr/local/bin/k3s kubectl --request-timeout=5s "$@" </dev/null; }
tolak() { echo "ditolak: $*" >&2; exit 2; }
jumlah_sah() { [[ $1 =~ ^[1-6]$ ]] || tolak "jumlah"; }
versi_sah() { [[ $1 =~ ^[12]$ ]] || tolak "versi"; }
pasang() { sed "s/replicas: 1/replicas: $2/" "$MANIFEST/web-v$1.yaml" | /usr/local/bin/k3s kubectl --request-timeout=20s apply -f -; }

case "${1:-}" in
  status)
    [ $# -eq 1 ] || tolak "argumen"
    if N=$(k get nodes --no-headers 2>/dev/null); then
      echo "API 1"
      echo "$N" | awk '{print "N", $1, $2}'
      echo "R $(k get deploy web -o 'jsonpath={.spec.replicas}' 2>/dev/null)"
      k get pods -l app=web --no-headers -o 'custom-columns=A:.metadata.name,B:.status.phase,C:.status.containerStatuses[0].ready,D:.spec.nodeName,E:.metadata.deletionTimestamp,F:.spec.containers[0].env[0].value' 2>/dev/null | awk '{print "P", $0}'
      H=$(k get hpa web -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}|{.spec.metrics[0].resource.target.averageUtilization}|{.spec.maxReplicas}' 2>/dev/null)
      [ -n "$H" ] && echo "H $H"
      S=$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null)
      [ -n "$S" ] && echo "T $S"
    else
      echo "API 0"
    fi ;;
  hapus)
    [ $# -eq 2 ] && [[ $2 =~ ^web-[a-z0-9]+-[a-z0-9]+$ ]] || tolak "nama Pod"
    k delete pod "$2" --wait=false ;;
  skala)
    [ $# -eq 2 ] || tolak "argumen"; jumlah_sah "$2"
    k scale deployment web --replicas="$2" ;;
  pasang)
    [ $# -eq 3 ] || tolak "argumen"; versi_sah "$2"; jumlah_sah "$3"
    pasang "$2" "$3" ;;
  reset)
    [ $# -eq 1 ] || tolak "argumen"
    # Pod tidak pindah sendiri setelah node hidup lagi; restart membuat sebarannya dihitung ulang
    pasang 1 2 && k rollout restart deployment web ;;
  server-matikan)
    [ $# -eq 1 ] || tolak "argumen"; systemctl stop k3s ;;
  server-hidupkan)
    [ $# -eq 1 ] || tolak "argumen"; systemctl start --no-block k3s ;;
  *) tolak "aksi tidak dikenal" ;;
esac
