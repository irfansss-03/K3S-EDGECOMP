# K3S-EDGECOMP

Posttest mata kuliah Edge Computing — Nginx di atas cluster K3s (Kubernetes ringan) yang
jalan di 3 unit Raspberry Pi 5, lengkap dengan panel kontrol web dan autoscaling (HPA)
yang diuji pakai beban CPU asli, bukan simulasi.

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
  matikan/hidupkan node, scaling manual, ganti versi, dan memicu stress test asli.

## Struktur folder

| Path | Isi |
|---|---|
| `setup/install-server.sh` | Instalasi K3s di server (control-plane + taint) |
| `setup/prep-agent-pi5.sh` | Persiapan Raspberry Pi 5 sebelum jadi agent (aktifkan cgroup memory) |
| `setup/install-agent.sh` | Instalasi K3s di tiap agent (join ke server) |
| `web-v1.yaml` / `web-v2.yaml` | Manifest Deployment + ConfigMap (HTML/Nginx) + Service, dua versi buat demo rolling update |
| `hpa-web.yaml` | Manifest `HorizontalPodAutoscaler` untuk Deployment `web` |
| `kontrol/kontrol.py` | Backend panel kontrol (Python, `http.server`), jalan sebagai service `k3sgui` di server |
| `kontrol/index.html` | Frontend panel kontrol + visualisasi 3D (Three.js) |
| `kontrol/k3sgui-aksi.sh` | Wrapper `sudo` di server -- satu-satunya perintah root yang boleh dijalankan panel |
| `kontrol/k3sgui-agen.sh` | Forced-command SSH di tiap agent -- dipakai panel buat matikan/hidupkan node dari jauh |
| `kontrol/k3sgui.service` | Unit systemd buat jalanin panel kontrol sebagai service |
| `PANDUAN-DEMO.md` | Panduan lengkap: cara demo, troubleshooting, catatan insiden |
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
```

Detail lengkap tiap langkah, cara demo, dan hal-hal yang pernah jadi masalah (perubahan
IP jaringan, dll) ada di [`PANDUAN-DEMO.md`](PANDUAN-DEMO.md).

## Catatan keamanan

Ini proyek demo posttest, bukan produksi. Panel kontrol pakai password hardcoded di
`kontrol.py` (disengaja, buat kebutuhan demo) -- jangan dipakai ulang passwordnya di
tempat lain, dan jangan jalankan panel ini di jaringan/data yang sesungguhnya penting.
