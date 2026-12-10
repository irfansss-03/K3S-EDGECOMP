# Implementasi Klaster K3s Multi-Node pada Raspberry Pi 5 untuk Orkestrasi Layanan Web, Autoscaling HPA, dan Telemetri IoT Berbasis MQTT

Workshop Edge Computing, Kelompok 3.
Program Studi Teknologi Rekayasa Internet, Politeknik Elektronika Negeri Surabaya.
Dosen pengampu: Febby Ronaldo, S.Tr.T., M.Tr.Kom.

Repository ini berisi kode lengkap yang dipakai pada modul praktikum.

## A. Tujuan

1. Memasang cluster K3s dengan 1 server (control-plane) dan 2 agent (worker) di Raspberry Pi 5.
2. Menjelaskan perbedaan K3s dan KubeEdge.
3. Men-deploy web (Nginx) sebagai Deployment dan Service NodePort, serta menguji self-healing dan rolling update.
4. Memasang dan menguji HorizontalPodAutoscaler (HPA) dengan beban CPU asli.
5. Membangun panel kontrol web dengan keamanan berlapis (user terbatas, wrapper sudo, SSH forced-command).
6. Mengintegrasikan sensor ESP32 lewat MQTT dengan failover antar node.

## B. Alat dan bahan

| Alat / bahan | Jumlah | Keterangan |
|---|---|---|
| Raspberry Pi 5 (4 GB RAM atau lebih) | 3 | 1 server, 2 agent |
| microSD 32 GB+ dengan Raspberry Pi OS 64-bit | 3 | SSH aktif |
| Jaringan LAN/WiFi yang sama | 1 | Disarankan IP statis atau DHCP reservation |
| Laptop dengan SSH client | 1 | |
| ESP32 Dev Board dan sensor DHT | 1 | Bagian sensor |
| Arduino IDE + board ESP32 | 1 | Untuk flash sketch |

## Arsitektur

![Arsitektur cluster K3s](docs/diagram-arsitektur.png)

| Komponen | Lokasi | Port |
|---|---|---|
| `web` (Nginx, 2 sampai 6 replika) | agent | NodePort 30080 |
| `edge-api` (Python, 2 replika) | agent, satu per node | NodePort 30081 |
| `mosquitto` (broker MQTT, 1 replika) | salah satu agent | NodePort 31883 (ESP32), ClusterIP 1883 (internal) |
| K3s API server | server | 6443, koneksi dibuka oleh agent |
| Panel kontrol | server | 8080 |

Di lapisan web, Service membagi request ke Pod di kedua agent (load balancing). Di lapisan MQTT broker hanya satu replika, jadi ESP32 memakai failover: kalau IP agent pertama gagal, ia mencoba IP agent berikutnya.

## Tampilan web

**Dashboard web** (`http://<IP-agent>:30080`): menunjukkan Pod yang menjawab request, node tempatnya berjalan, dan versi aplikasi.

![Dashboard web versi 1](docs/web-dashboard.jpg)

**Panel kontrol** (`http://<IP-server>:8080`) saat `raspberrypi-a` dimatikan: node berstatus `NotReady`, Pod pengganti sudah melayani dari `raspberrypi-b`, lengkap dengan suhu tiap node, kontrol jumlah Pod, dan indikator HPA.

![Panel kontrol saat satu agent mati](docs/panel-kontrol.webp)

## Isi repository

| Path | Isi |
|---|---|
| `setup/prep-agent-pi5.sh` | Mengaktifkan cgroup memory di agent |
| `setup/install-server.sh` | Instalasi K3s server dan taint `NoSchedule` |
| `setup/install-agent.sh` | Instalasi K3s agent (join ke server) |
| `web-v1.yaml`, `web-v2.yaml` | Dashboard 3D (ConfigMap, Deployment, Service), dua versi untuk rolling update |
| `hpa-web.yaml` | HorizontalPodAutoscaler untuk `web` |
| `esp-mqtt-edge.yaml` | Broker `mosquitto` dan `edge-api` |
| `esp32/dht22_mqtt_failover.ino` | Sketch ESP32 dengan failover |
| `kontrol/` | Panel kontrol: backend, halaman, wrapper sudo, forced-command SSH, unit systemd |

`web-v1.yaml` dan `web-v2.yaml` di sini adalah versi lengkap (dashboard 3D). Contoh di modul memakai halaman HTML sederhana supaya konsepnya mudah diikuti.

## Penting sebelum mulai: nama host dan IP

Dashboard dan panel kontrol mengenali node dengan nama **`sirpannpi`** (server), **`raspberrypi-a`**, dan **`raspberrypi-b`** (agent). Diagram dan modul menyebutnya `pi-server`, `pi-agent-a`, `pi-agent-b`. Pilih salah satu:

- beri hostname sesuai nama di kode (paling mudah), atau
- ganti nama itu di `kontrol/kontrol.py`, `kontrol/index.html`, `web-v1.yaml`, dan `web-v2.yaml`.

Semua IP di repository hanyalah contoh. Ganti dengan IP milikmu.

## E. Langkah kerja

### 1. Siapkan ketiga Raspberry Pi

```bash
sudo hostnamectl set-hostname <nama-node>
hostname -I
```

Pastikan SSH aktif dan ketiga Pi bisa saling ping. Clone repository ini di tiap Pi:

```bash
git clone https://github.com/irfansss-03/K3S-EDGECOMP.git ~/k3s-posttest
cd ~/k3s-posttest
```

### 2. Aktifkan cgroup memory (kedua agent)

```bash
bash setup/prep-agent-pi5.sh
sudo reboot
```

`/boot/firmware/cmdline.txt` sudah ada sejak Raspberry Pi OS di-flash. Script hanya menambahkan `cgroup_memory=1 cgroup_enable=memory` di akhir baris. Isinya harus tetap satu baris.

### 3. Pasang K3s server

```bash
bash setup/install-server.sh
```

Catat token join dan IP server dari output.

### 4. Pasang K3s agent (kedua agent)

```bash
SERVER_IP=<ip-server> TOKEN=<token> bash setup/install-agent.sh
```

Cek dari server (harus 3 node `Ready`):

```bash
echo 'alias kubectl="sudo k3s kubectl"' >> ~/.bashrc && source ~/.bashrc
kubectl get nodes -o wide
```

### 5 sampai 7. Deploy web dan HPA (di server)

```bash
kubectl apply -f web-v1.yaml
kubectl apply -f hpa-web.yaml
kubectl get pods -o wide
kubectl get hpa web
```

Buka `http://<IP-agent>:30080`. IP agent mana pun harus menjawab.

HPA: request CPU 25m, target 15%, replika 2 sampai 6, scale-down menunggu 60 detik. Target dibuat rendah supaya mudah dipicu saat praktikum.

Uji beban dari laptop:

```bash
for i in $(seq 1 200); do curl -s http://<IP-agent>:30080 > /dev/null & done
```

```bash
kubectl top pods -l app=web
kubectl get hpa web -w
```

### 8. Uji self-healing

Di salah satu agent:

```bash
sudo systemctl stop k3s-agent
sudo /usr/local/bin/k3s-killall.sh
```

Dari server, `kubectl get nodes` menunjukkan `NotReady` dan Pod dibuat ulang di agent lain. Nyalakan lagi dengan `sudo systemctl start k3s-agent`. Pod yang sudah berjalan tidak otomatis dipindah kembali; pakai `kubectl rollout restart deployment web` untuk menyebar ulang.

### 9. Uji rolling update

```bash
kubectl apply -f web-v2.yaml
kubectl rollout status deployment web
kubectl rollout undo deployment web
```

### 10. Panel kontrol (opsional)

Sebelum memasang, edit `kontrol/kontrol.py`: **ganti `LOGIN_PASSWORD`**, lalu sesuaikan `WEB`, `HOST_SAH`, `AGEN`, dan IP server pada pengecekan `ip in (...)`. Sesuaikan juga `MANIFEST` di `kontrol/k3sgui-aksi.sh` dengan folder repository di server.

Di server:

```bash
sudo useradd -r -s /usr/sbin/nologin k3sgui
sudo mkdir -p /opt/k3sgui /var/lib/k3sgui
sudo cp kontrol/kontrol.py kontrol/index.html /opt/k3sgui/
sudo chown -R k3sgui:k3sgui /opt/k3sgui /var/lib/k3sgui

sudo install -m 750 -o root -g root kontrol/k3sgui-aksi.sh /usr/local/sbin/k3sgui-aksi
echo 'k3sgui ALL=(root) NOPASSWD: /usr/local/sbin/k3sgui-aksi' | sudo EDITOR='tee -a' visudo -f /etc/sudoers.d/k3sgui

sudo -u k3sgui ssh-keygen -t ed25519 -f /var/lib/k3sgui/id -N ""
sudo cat /var/lib/k3sgui/id.pub
```

Di tiap agent, pasang forced-command lalu daftarkan public key tadi:

```bash
sudo install -m 755 -o root -g root kontrol/k3sgui-agen.sh /usr/local/sbin/k3sgui-agen
echo 'restrict,from="<IP-server>",command="/usr/local/sbin/k3sgui-agen" <isi-public-key>' >> ~/.ssh/authorized_keys
```

User agent harus bisa `sudo` tanpa password untuk perintah di dalam `k3sgui-agen`.

Kembali di server, daftarkan host key agent (panel memakai `StrictHostKeyChecking=yes`), lalu jalankan service:

```bash
ssh-keyscan -t ed25519 <IP-agent-a> <IP-agent-b> | sudo tee -a /var/lib/k3sgui/known_hosts
sudo chown k3sgui:k3sgui /var/lib/k3sgui/known_hosts
sudo cp kontrol/k3sgui.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now k3sgui
```

Buka `http://<IP-server>:8080`. Pada bagian ini lokasi kunci SSH mengikuti kode (`/var/lib/k3sgui/`).

### 11. Sensor ESP32 lewat MQTT

```bash
kubectl apply -f esp-mqtt-edge.yaml
kubectl get pods -o wide
nc -zv <IP-agent-a> 31883
nc -zv <IP-agent-b> 31883
```

`edge-api` mengunduh `paho-mqtt` setiap container start, jadi Pod harus bisa mengakses internet.

Wiring sensor:

| Kabel sensor | Pin ESP32 |
|---|---|
| Merah (VCC) | 3V3 |
| Hitam (GND) | GND |
| Kuning (SIG) | GPIO 26 |
| Putih (NC) | tidak disambung |

Pasang library **DHT sensor library** (Adafruit) dan **PubSubClient** (Nick O'Leary). Isi `WIFI_SSID`, `WIFI_PASSWORD`, dan `MQTT_AGENTS[]` di sketch, sesuaikan `DHT_TYPE` dengan sensormu (`DHT11` atau `DHT22`), lalu upload.

### 12. Checklist akhir

- [ ] 3 node `Ready`, server bertaint `NoSchedule`.
- [ ] `:30080` menjawab di kedua IP agent.
- [ ] Mematikan satu agent membuat Pod pindah ke agent lain.
- [ ] Update ke v2 berjalan tanpa request gagal.
- [ ] HPA menambah replika saat dibebani dan menurunkannya setelah beban berhenti.
- [ ] Panel kontrol bisa login dan menampilkan ketiga node.
- [ ] Data sensor ESP32 tampil, juga setelah Pod `mosquitto` dihapus.

## Kalau pindah jaringan

Konfigurasi terikat ke IP. Setelah IP berubah, perbarui `--node-ip` dan `K3S_URL` pada service `k3s-agent`, IP di `kontrol.py`, `from=` di `authorized_keys`, `known_hosts` panel, dan `MQTT_AGENTS[]` di ESP32. Server sebaiknya hanya aktif di satu jaringan (kabel atau WiFi, tidak keduanya).

## D. Soal pendahuluan

Jawab berdasarkan dokumentasi resmi dan sertakan sumbernya.

1. Jelaskan perbedaan taint `NoSchedule` dan `NoExecute`. Apa yang berbeda pada perilaku cluster jika server memakai `NoExecute`?
2. Berapa nilai default `metric-resolution` pada metrics-server, dan mengapa HPA tidak bisa real-time per detik?
3. Jelaskan perbedaan Service NodePort, LoadBalancer, dan Ingress. Mengapa NodePort dipilih untuk cluster Raspberry Pi tanpa cloud provider?
4. Jelaskan perbedaan MQTT QoS 0, 1, dan 2, serta konsekuensi QoS 0 jika satu paket data sensor hilang.

## F. Tugas

Kembangkan sistem serupa dengan studi kasus berbeda:

1. Deployment `logger-db` (PostgreSQL `postgres:16-alpine`) dengan PersistentVolumeClaim.
2. Deployment `logger-api` yang setiap 10 detik menulis log (timestamp, nama node, suhu CPU node) ke database.
3. Halaman statis (Nginx) berisi 20 log terakhir, diakses lewat Service NodePort terpisah.
4. HPA pada `logger-api` dengan target CPU minimal 30%, disertai alasan pemilihan angkanya.
5. Dokumentasikan satu skenario kegagalan yang disimulasikan dan apakah ada data yang hilang.

## Catatan keamanan

Ini proyek praktikum, bukan produksi. Panel memakai HTTP biasa dan password yang ditulis di `kontrol.py`, dan broker MQTT menerima koneksi tanpa autentikasi. Ganti password sebelum dipakai, jalankan hanya di jaringan praktikum, dan jangan commit password, token, atau kunci ke repository.

## G. Referensi

- [K3s](https://docs.k3s.io/)
- [Kubernetes: Horizontal Pod Autoscaling](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)
- [Kubernetes: Taints and Tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Kubernetes: Service](https://kubernetes.io/docs/concepts/services-networking/service/)
- [KubeEdge](https://kubeedge.io/en/docs/)
- [Eclipse Mosquitto](https://mosquitto.org/documentation/)
- [MQTT](https://mqtt.org/)
- [PubSubClient](https://github.com/knolleary/pubsubclient)
