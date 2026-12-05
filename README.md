# Edge Computing Terintegrasi: Orkestrasi K3s, Autoscaling, dan Telemetry IoT (ESP32) pada Raspberry Pi 5

Posttest mata kuliah Edge Computing — Nginx di atas cluster K3s (Kubernetes ringan) yang
jalan di 3 unit Raspberry Pi 5, lengkap dengan panel kontrol web, autoscaling (HPA) yang
diuji pakai beban CPU asli (bukan simulasi), dan telemetry sensor IoT fisik (ESP32 + DHT22
lewat MQTT) yang masuk ke dashboard yang sama.

## Arsitektur

```
                 ┌─────────────────────┐
  Browser  ───▶  │  sirpannpi (server)  │  control-plane, TIDAK menjalankan Pod
 (panel kontrol) │  :8080 kontrol.py    │  (di-taint NoSchedule)
                 └──────────┬──────────┘
                            │ mengatur / API Kubernetes
              ┌─────────────┴─────────────┐
              ▼                           ▼
     ┌─────────────────┐        ┌─────────────────┐
     │  raspberrypi-a    │        │  raspberrypi-b    │   agent (worker)
     │  Pod web (Nginx)  │        │  Pod web (Nginx)  │   -- di sinilah Pod
     └─────────────────┘        └─────────────────┘      aplikasi beneran jalan
```

- **Server** (`sirpannpi`): control-plane K3s saja, tidak ikut menjalankan Pod aplikasi.
- **Agent** (`raspberrypi-a`, `raspberrypi-b`): menjalankan Pod Nginx yang sesungguhnya,
  dengan self-healing, rolling update, dan **HorizontalPodAutoscaler** (2–6 Pod,
  otomatis berdasar CPU asli).
- **Panel kontrol** (`kontrol/`): web terpisah (login) buat mengetes skenario --
  matikan/hidupkan node, scaling manual, ganti versi, memicu stress test asli (dengan
  jumlah paralel bisa diatur), suhu CPU asli tiap Pi, dan hitung berapa device yang
  lagi buka panel (ditampilkan sebagai ikon laptop di visual 3D, lengkap sama animasi
  request tiap device lewat relay).
- **Sensor ESP32 + DHT22** (`esp-mqtt-edge.yaml`, opsional): broker MQTT (`mosquitto`)
  + API penadah (`edge-api`) yang nampilin suhu/kelembapan dari sensor fisik ESP32 di
  dashboard yang sama. Kalau tidak di-deploy, bagian "Sensor ESP32" di halaman cuma
  nunjukin "edge-api belum aktif" -- bukan error, itu memang kondisi default tanpa sensor.

> Belum paham istilah Kubernetes/K3s, bedanya sama KubeEdge, atau cara kerja `NodePort` &
> `kube-proxy` yang dipakai ESP32 buat auto-failover? Baca [`konsep.md`](konsep.md) -- ditulis
> dari nol, bahasa santai, lengkap sampai pembuktian langsung di cluster nyata.

## Struktur folder

| Path | Isi |
|---|---|
| `setup/install-server.sh` | Instalasi K3s di server (control-plane + taint) |
| `setup/prep-agent-pi5.sh` | Persiapan Raspberry Pi 5 sebelum jadi agent (aktifkan cgroup memory) |
| `setup/install-agent.sh` | Instalasi K3s di tiap agent (join ke server) |
| `web-v1.yaml` / `web-v2.yaml` | Manifest Deployment + ConfigMap (HTML/Nginx) + Service, dua versi buat demo rolling update |
| `hpa-web.yaml` | Manifest `HorizontalPodAutoscaler` untuk Deployment `web` |
| `esp-mqtt-edge.yaml` | (Opsional) broker MQTT `mosquitto` + `edge-api`, sumber data panel "Sensor ESP32" |
| `kontrol/kontrol.py` | Backend panel kontrol (Python, `http.server`), jalan sebagai service `k3sgui` di server |
| `kontrol/index.html` | Frontend panel kontrol + visualisasi 3D (Three.js) |
| `kontrol/k3sgui-aksi.sh` | Wrapper `sudo` di server -- satu-satunya perintah root yang boleh dijalankan panel |
| `kontrol/k3sgui-agen.sh` | Forced-command SSH di tiap agent -- dipakai panel buat matikan/hidupkan node dari jauh |
| `kontrol/k3sgui.service` | Unit systemd buat jalanin panel kontrol sebagai service |
| `PANDUAN-DEMO.md` | Panduan lengkap: cara demo, troubleshooting, catatan insiden |
| `konsep.md` | Penjelasan dari nol: container, Kubernetes, K3s vs KubeEdge, sampai cara kerja tiap fitur |
| `video-alur-k3s*.mp4` | Rekaman alur demo |

## Mulai dari nol

```bash
# 1. Di Pi yang akan jadi server
./setup/install-server.sh

# 2. Di tiap Pi yang akan jadi agent
./setup/prep-agent-pi5.sh && sudo reboot
SERVER_IP=<ip-server> TOKEN=<token-dari-langkah-1> ./setup/install-agent.sh

# 3. Dari server: pasang aplikasi + autoscaling
kubectl apply -f web-v1.yaml
kubectl apply -f hpa-web.yaml

# 4. (opsional) panel kontrol -- lihat kontrol/k3sgui.service untuk cara pasang sebagai systemd service

# 5. (opsional) sensor ESP32+DHT22, biar bagian "Sensor ESP32" di panel hidup
kubectl apply -f esp-mqtt-edge.yaml
```

Detail lengkap tiap langkah, cara demo, dan hal-hal yang pernah jadi masalah (perubahan
IP jaringan, dll) ada di [`PANDUAN-DEMO.md`](PANDUAN-DEMO.md).

## Catatan keamanan

Ini proyek demo posttest, bukan produksi. Panel kontrol pakai password hardcoded di
`kontrol.py` (disengaja, buat kebutuhan demo) -- jangan dipakai ulang passwordnya di
tempat lain, dan jangan jalankan panel ini di jaringan/data yang sesungguhnya penting.
