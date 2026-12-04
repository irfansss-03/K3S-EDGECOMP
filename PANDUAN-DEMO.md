# Panduan Demo: Implementasi Cluster K3s pada Raspberry Pi untuk Web Server Nginx

| Node | Peran | IP LAN |
|---|---|---|
| `sirpannpi` (Pi 5, 4 GB) | server (control plane, tanpa Pod web) | 192.168.1.127 |
| `raspberrypi-a` (Pi 5, 16 GB) | agent 1 | 192.168.1.128 |
| `raspberrypi-b` (Pi 5, 8 GB, sisa disk sekitar 3 GB) | agent 2 | 192.168.1.129 |

K3s v1.37.2+k3s1. Cluster berkomunikasi lewat LAN (`eth0`).
Web: http://100.126.74.1:30080 (Tailscale ke server) atau http://192.168.1.127:30080 (LAN).

## Masuk ke server (PowerShell di laptop)

```powershell
ssh -i "$env:USERPROFILE\.ssh\k3s_posttest" PI-PAN-TAILSCALE
```

Perintah di bawah dijalankan di server. Jalankan dua baris ini sekali setiap login:

```bash
cd ~/k3s-posttest
alias k='sudo /usr/local/bin/k3s kubectl'
```

Kondisi awal: versi 1, 2 Pod, satu di tiap agent.

`sirpannpi` diberi taint sehingga tidak menerima Pod web baru. Server tetap mengatur cluster, dan web tetap bisa dibuka lewat IP server. Untuk mengizinkan Pod di server lagi (tanda `-` di akhir menghapus taint):

```bash
k taint node sirpannpi node-role.kubernetes.io/control-plane:NoSchedule-
k rollout restart deployment web
```

## Halaman visual 3D

Buka web di browser **sebelum** menjalankan langkah demo, taruh berdampingan dengan terminal.

Alur di gambar: **Laptop → Internet → Server → Pod di agent.**

- Halaman memanggil `/info` berulang. Nginx di Pod yang menerima request menjawab nama Pod, node, dan versinya.
- Balok = Pod yang menjawab. Amplop `REQ` = request, amplop `200` = jawaban, amplop merah `GAGAL` = request gagal. Geser gambar untuk memutar. Amplop hanya animasi: tidak semua request digambar.
- Garis ungu putus-putus = server mengatur agent. Itu jalur kendali, bukan jalur request web.
- Pod baru muncul setelah menjawab pertama kali. Pod yang hilang baru dihapus dari gambar setelah sekitar 9 detik tidak menjawab.
- Yang tampil adalah pengamatan dari browser, bukan status dari API Kubernetes. Pastikan dengan `k get pods -o wide`.
- Jalur, ikon, dan papan Pi hanya ilustrasi. Ketiga papan selalu tergambar walaupun node-nya mati.
- three.js (cdnjs) dan font (Google Fonts) butuh internet. Tanpa three.js, daftar Pod di panel tetap jalan.
- Request hanya dikirim saat tab terlihat. Tombol "Jeda request" menghentikannya.

### Cara menjelaskan alurnya

"Request dari laptop lewat jaringan ke server di port 30080. Service Kubernetes meneruskannya ke salah satu Pod yang siap, yang berjalan di agent. Jawabannya kembali ke browser."

Dua hal supaya penjelasan tidak keliru:

- Yang meneruskan request adalah aturan jaringan Service (kube-proxy) di node, bukan proses API server. Kalau web dibuka lewat IP agent, request masuk lewat agent itu, tidak lewat server.
- Ikon "Internet" mewakili jaringan antara laptop dan server. Lewat alamat `100.126.74.1` itu Tailscale; lewat `192.168.1.127` hanya jaringan lokal.

## Web kontrol pengujian (dengan login)

Buka salah satu:
- **https://k3s-kel3.sirpann.biz.id** — dari internet mana saja, lewat Cloudflare Tunnel, HTTPS.
- **http://192.168.1.127:8080** (satu jaringan) atau **http://100.126.74.1:8080** (Tailscale) — langsung ke server, tanpa lewat Cloudflare.

Login diperlukan di ketiganya. Di web `:30080` ada tombol "Login panel kontrol". Tidak perlu menjalankan apa pun di laptop.

### Cloudflare Tunnel

- Service `cloudflared` di server (`sirpannpi`), terdaftar `enabled` jadi otomatis menyala saat boot. Tunnel bernama `k3s-kontrol` (ID `3ba938a6-90b4-45c5-95bd-489a5a922bcc`), rute `k3s-kel3.sirpann.biz.id → localhost:8080` diatur di dashboard Cloudflare (Networks → Tunnels → k3s-kontrol → Routes), bukan di file config lokal.
- Domain itu sudah masuk daftar `HOST_SAH` di `/etc/k3sgui.domain` di server, supaya diterima sebagai host yang sah.
- Cloudflare meneruskan info HTTPS lewat header `X-Forwarded-Proto`, jadi cookie login otomatis dapat atribut `Secure` saat diakses lewat domain ini. Sudah diuji dan benar.
- Untuk mencabut akses publik: hapus route di dashboard Cloudflare, atau matikan tunnel di server dengan `sudo systemctl disable --now cloudflared`.
- **Belum dipasang Cloudflare Access** (lapisan login tambahan dari Cloudflare). Login panel sendiri sudah tahan brute force, tapi karena sekarang bisa dicoba siapa saja di internet, pertimbangkan menambah Access kalau masih dipakai lama.

- Berjalan di `sirpannpi` sebagai service `k3sgui` (di luar K3s, otomatis menyala saat boot), jadi panel tetap hidup saat Pod atau K3s dimatikan. Kalau Pi server mati, panel ikut mati.
- Username dan password tertulis di bagian atas `kontrol/kontrol.py`. Jangan bagikan atau unggah berkas itu, dan jangan pakai password yang sama untuk akun atau Pi.
- **Koneksinya HTTP biasa (tidak terenkripsi) di jaringan lokal.** Orang di jaringan yang sama berpotensi menyadap password. Pakai hanya selama latihan dan demo, lalu matikan. Lewat Cloudflare Tunnel, koneksi dari internet ke Cloudflare sudah HTTPS; sisi Cloudflare-ke-server tetap HTTP biasa di dalam tunnel itu sendiri (lazim untuk cloudflared, bukan celah tambahan).
- Header keamanan browser (CSP, X-Frame-Options, dll.) dan proteksi brute force (5 salah lalu terkunci 60 detik, cocok di-password dan username dicek dengan `secrets.compare_digest`) sudah diaudit dan diuji langsung terhadap panel yang hidup, termasuk percobaan injeksi SQL/command di form login (tidak tembus, karena tidak ada input yang dieksekusi).
- 5 kali salah password dari satu alamat = dikunci 60 detik. Sesi login berlaku 8 jam.
- Status cluster hanya diambil saat panel sedang dibuka.
- "Memproses..." hanya mengunci tombol node yang sedang diproses. "Hidupkan" selesai begitu perintahnya terkirim; node butuh beberapa saat sampai `Ready`.
- Kalau tertulis "API mati", klik **Hidupkan** pada `sirpannpi` dulu. Selama itu status agent "tidak diketahui" dan tombol Pod serta versi terkunci.
- "Matikan" agent = menghentikan `k3s-agent` dan semua kontainer K3s. **Pi tetap menyala**; ini bukan cabut daya. "Matikan" server = menghentikan service `k3s`.
- Menutup browser tidak menghidupkan node yang sedang dimatikan, jadi hidupkan dulu semuanya.
- Tombol "Paket: lambat" memperlambat amplop. Hanya animasinya yang melambat.

Matikan atau nyalakan web kontrol (di server):

```bash
sudo systemctl disable --now k3sgui
sudo systemctl enable --now k3sgui
```

Ganti password: edit `/opt/k3sgui/kontrol.py` dengan `sudoedit`, lalu `sudo systemctl restart k3sgui`.

### Pembatasan hak

- Service berjalan sebagai user `k3sgui` (tanpa shell login). Lewat sudo ia hanya boleh menjalankan `/usr/local/sbin/k3sgui-aksi`.
- Kunci SSH miliknya ke kedua agent hanya diterima dari IP server, dan dipaksa menjalankan `/usr/local/sbin/k3sgui-agen`, yang hanya mengenal `matikan` dan `hidupkan`.

### Skenario yang sudah dites (satu kali, 2026-11-28)

| Skenario | Hasil |
|---|---|
| Matikan `raspberrypi-b` | Sebagian request gagal (amplop merah). Node `NotReady` setelah sekitar 55 detik. Pod pengganti dibuat di agent 1 sekitar 85 detik setelah dimatikan. Setelah itu 30 dari 30 request sukses. |
| Hidupkan lagi | Node `Ready`. Pod **tidak** pindah balik sendiri. Tombol Reset menyebarkannya lagi. |
| Hapus 1 Pod | Pod pengganti dibuat. |
| Matikan server | API mati, cluster tidak bisa diatur, tetapi web lewat IP server tetap menjawab 20 dari 20 request (diukur sekitar 25 detik setelah dimatikan). |
| Hidupkan server | API aktif lagi, 3 node `Ready`. |

Waktu-waktu itu hasil satu kali tes. Saat demo, **tunggu sekitar 1,5 menit** setelah mematikan agent. Hasil "web tetap jalan" saat server mati hanya berlaku kalau yang dihentikan service K3s. Kalau Pi server mati total, web lewat IP-nya putus.

Mematikan `raspberrypi-a` belum dites.

## 1. Cek cluster

```bash
k get nodes -o wide
k get pods -l app=web -o wide
```

## 2. Self-healing

Ambil satu nama Pod dari langkah 1, lalu hapus:

```bash
k delete pod NAMA_POD
k get pods -l app=web -o wide
```

Muncul Pod pengganti dengan nama baru.

## 3. Scaling

```bash
k scale deployment web --replicas=4
k get pods -l app=web -o wide
```

Cek kolom NODE: Pod tersebar di dua agent (saat dites: 2 dan 2). Penyebaran bersifat preferensi (`ScheduleAnyway`), bukan jaminan.

## 4. Rolling update ke versi 2 (tetap 4 Pod)

```bash
sed 's/replicas: 1/replicas: 4/' web-v2.yaml | k apply -f -
k rollout status deployment web
k get pods -l app=web -o wide
```

Tidak perlu refresh: balok v2 (hijau) muncul, balok v1 (biru) hilang, lalu label atas menjadi VERSI 2.

Pod lama diberi jeda 5 detik sebelum berhenti (`preStop`). Pada tes terakhir lewat IP LAN server: 568 request sukses, 0 gagal. Itu hasil satu kali tes, bukan jaminan.

## 5. Kembali ke kondisi awal

```bash
k apply -f web-v1.yaml
k scale deployment web --replicas=2
k rollout status deployment web
```

## Batasan

- Hanya ada satu server. Kalau `sirpannpi` mati, cluster tidak bisa diatur dan web lewat IP-nya putus. Ini bukan high availability.
- Skenario agent mati baru dites sekali pada `raspberrypi-b` (lihat tabel di atas). Manifest memakai `tolerationSeconds: 30`.
- `raspberrypi-b` disknya tipis. Jangan unduh atau build sesuatu yang besar di sana selama posttest. Kalau penuh, K3s bisa menandai DiskPressure dan mengusir Pod.
- Menjalankan K3s bersamaan dengan `mesh-batman` belum pernah dites.

## Setelah posttest: mencopot web kontrol (di server)

```bash
sudo systemctl disable --now k3sgui
sudo rm /etc/systemd/system/k3sgui.service /etc/sudoers.d/k3sgui /usr/local/sbin/k3sgui-aksi
sudo rm -r /opt/k3sgui /var/lib/k3sgui
sudo userdel k3sgui
sudo systemctl daemon-reload
```

Di **tiap Pi agent**:

```bash
sed -i '/ k3sgui-posttest$/d' ~/.ssh/authorized_keys
sudo rm /usr/local/sbin/k3sgui-agen
```

## Autoscaling otomatis (HPA) + stress test beneran

`hpa-web.yaml` pasang `HorizontalPodAutoscaler` buat Deployment `web`: 2-6 Pod, target CPU **15%** dari
`requests.cpu: 25m` (dites: Nginx statis di Pi 5 nggak pernah bisa dipaksa sampai 50% pakai beban `curl`
biasa, jadi 15% itu angka yang realistis sekaligus efektif didemokan). `kubectl apply -f hpa-web.yaml`.

Tombol **"Mulai/Hentikan stress test"** di panel kontrol (kiri, di bawah Jumlah Pod) ngejalanin 60 proses
`curl` paralel ke web sendiri (bukan tombol +/&minus; manual) &mdash; beban CPU **asli**, bukan simulasi.
Begitu CPU lewat 15%, HPA nambah Pod **sendiri** (sampai 6), begitu beban dihentikan, ~60-90 detik
kemudian Pod berkurang **sendiri** balik ke 2 (sesuai `stabilizationWindowSeconds: 60` di manifest).

**PENTING, pelajaran dari insiden nyaris runaway process:** jangan pernah jalanin skrip beban manual lewat
SSH di luar tombol panel (kejadian 2026-11-30: salah ketik perintah sampai nyangkut 380+ proses `curl`
punya user `k3sgui` yang nggak bisa dibunuh tanpa sudo). Selalu pakai tombol di panel, yang sudah dibatasi
`MAKS_PARALEL_BEBAN=60` dan dicegah dobel-start di `kontrol.py`. Kalau kepepet harus bersihin manual:
`sudo pkill -9 -u k3sgui -f curl` lalu `sudo systemctl restart k3sgui` (biar status internal ikut reset).

Selama HPA aktif, tombol **+/&minus; manual kemungkinan "dilawan"** oleh HPA (dia bakal balikin replika sesuai
hasil hitungannya sendiri setiap ~15 detik) &mdash; ini perilaku normal, bukan bug, kalau mau kontrol manual
penuh lagi: `kubectl delete hpa web`.

## Suhu CPU per node + device counter + kirim N request

Panel kontrol sekarang nampilin **suhu CPU asli** tiap Raspberry Pi (bukan simulasi), di panel kiri (ikon
🌡️ di tiap kotak node) dan melayang di atas tiap node di visual 3D. Diambil dari
`/sys/class/thermal/thermal_zone0/temp`: server dibaca lokal lewat `k3sgui-aksi status` (baris `T <millideg>`),
kedua agent lewat forced-command SSH baru `suhu` di `k3sgui-agen` (polling terpisah tiap ~5 detik per agent,
jangan dibikin lebih sering dari itu karena lewat SSH, bukan lokal).

Panel juga menghitung **berapa device yang lagi buka panel ini** (bukan simulasi, device beneran): tiap
browser dapat ID acak disimpan di `localStorage`, heartbeat tiap 3 detik (`aksi: kunjung`), dianggap
"offline" kalau >8 detik tidak heartbeat (`PENGUNJUNG_TTL` di `kontrol.py`). Catatan: ini per-**device**
(per localStorage), jadi 2 tab di browser yang sama tetap kehitung 1 device.

Tiap device punya kontrol sendiri: input angka + tombol **"Kirim request"** (`aksi: kirim_n`) yang ngirim
N request HTTP asli ke web sekali jalan (bukan terus-menerus kayak stress test) &mdash; dibatasi maks 30
`curl` jalan BARENGAN per klik (`KONKUREN_KIRIM` di kontrol.py) biar Pi tidak kewalahan walau N-nya besar
(misal 10000), efeknya sama kayak stress test: CPU naik, HPA bisa nambah Pod otomatis.

**Bug nyata yang ditemukan & diperbaiki pas bikin fitur ini (2026-12-04), KELUAR dari "4 titik IP" yang
biasa dicek:**
1. `/var/lib/k3sgui/known_hosts` (punya user `k3sgui` di server) masih nyimpen IP SANGAT lama
   (`192.168.1.x`), bukan IP agent yang sekarang &mdash; ini bikin SSH `StrictHostKeyChecking=yes` nolak
   konek. Fix: `ssh-keyscan` ulang IP agent yang sekarang, fingerprint-nya sama (bukan MITM, mesinnya
   sama cuma IP beda), tinggal ditambahin ke known_hosts.
2. `authorized_keys` di KEDUA agent, baris kunci `k3sgui-posttest`, punya restriksi
   `from="192.168.1.127"` (IP server yang sama tuanya) &mdash; ini bikin SSH DITOLAK TOTAL walau key dan
   known_hosts sudah benar, karena source IP koneksi (IP server sekarang) tidak cocok sama yang diizinkan.
   **Ini kemungkinan sudah lama bikin tombol Matikan/Hidupkan di panel gagal diam-diam tiap kali IP server
   ganti**, cuma baru ketahuan sekarang. Fix: update `from=` ke IP server yang sekarang di kedua agent.

**PENTING buat ke depan:** kalau IP jaringan ganti lagi (sering terjadi di cluster ini), jangan cuma cek
node-ip/K3S_URL/AGEN+WEB seperti biasa &mdash; **cek juga known_hosts dan authorized_keys punya `k3sgui`**,
soalnya itu dua hal yang diam-diam bisa bikin SSH dari panel ke agent gagal tanpa pesan error yang jelas
di `kubectl get nodes` (beda dari masalah node-ip yang langsung kelihatan NotReady).

Device lain yang buka panel ini juga digambar di visual 3D: ikon "Laptop" (device sendiri, selalu ada)
dan "Device lain" (biru, satu per device lain yang masih heartbeat), sama-sama nyambung ke ikon Internet.
Posisi/garis dibangun ulang otomatis setiap daftar device berubah (`sinkronPerangkatLain` di index.html).

**`index.html` panel kontrol dan `index.html` di web publik (`:30080`) itu SATU FILE YANG SAMA** (beda cuma
mode tampilannya, dideteksi otomatis dari `/api/status`) &mdash; tapi yang di `:30080` itu salinan STATIS di
dalam ConfigMap `web-ui-v1`/`web-ui-v2`, jadi **tidak otomatis ikut ter-update** kalau cuma `kontrol/index.html`
yang diedit dan di-deploy ke panel (`:8080`). Setiap kali `kontrol/index.html` diubah, WAJIB disinkronkan ke
`web-v1.yaml`/`web-v2.yaml` juga (skrip Python yang mengganti isi blok `index.html: |` di ConfigMap, lalu
`kubectl apply` cuma dokumen ConfigMap-nya + `kubectl rollout restart deployment web` &mdash; **jangan**
apply seluruh file yang berisi Deployment, soalnya field `replicas: 1` di situ bakal nge-reset replika
yang lagi dikelola HPA).

## Sensor ESP32 digabung ke tampilan utama + relay req/rep antar-device

Fitur "Sensor ESP32 (DHT22)" dari project terpisah temanmu (`edge-api`+`mosquitto`, lihat
`esp-mqtt-edge.yaml`/`web-sensor-v1.yaml` di server) sudah digabung ke `index.html` utama: suhu + kelembapan
real-time, siapa yang nge-handle (Pod/node), status (Online/ALERT/MQTT terputus). Proxy `/api/sensor`
ditambah di dua tempat: Nginx `default.conf.template` (langsung ke Service `edge-api` by name, karena Nginx
jalan di dalam cluster) dan `kontrol.py` (`EDGE_API` konstanta, lewat NodePort `:30081`, karena panel jalan
di host langsung, bukan di Pod, jadi nggak bisa resolve nama Service).

**Relay req/rep antar-device**: sebelumnya "Device lain" di 3D cuma nunjukin kehadiran (nggak kelihatan
dia lagi kirim request). Sekarang tiap device yang berhasil `/info` (request simulasi ke web) ikut lapor ke
`kontrol.py` (`aksi: req_event`, disimpan di `req_feed` + nomor urut `req_seq`), lalu SEMUA browser yang buka
panel baca feed itu lewat `/api/status` dan animasiin amplop punya device lain (warna biru, berangkat dari
ikon laptop device itu, bukan dari laptop utama) -- bukan cuma device sendiri. Dedup pakai nomor urut
(`terakhirReqSeq` per browser), jadi event yang sama nggak dianimasiin dua kali.

## Setelah posttest: mengembalikan kedua Pi agent

Lakukan untuk `raspberrypi-a` dan `raspberrypi-b`, satu per satu.

1. Di Pi agent: `sudo /usr/local/bin/k3s-agent-uninstall.sh`
2. Di server: `k delete node NAMA_NODE`
3. Di Pi agent, hapus hanya opsi yang ditambahkan, cek hasilnya (harus tetap satu baris), lalu reboot atas izin pemilik:

```bash
sudo sed -i 's/ cgroup_memory=1 cgroup_enable=memory//' /boot/firmware/cmdline.txt
cat /boot/firmware/cmdline.txt
sudo reboot
```

4. Cabut key SSH posttest di Pi agent: `sed -i '/ k3s-posttest$/d' ~/.ssh/authorized_keys`
5. Di Pi agent, folder `~/k3s-setup` (installer dan catatan kondisi awal) boleh dihapus.

Cadangan file boot di tiap Pi agent: `/boot/firmware/cmdline.txt.bak-k3s`.
