"""Web kontrol cluster K3s. Berjalan di server (sirpannpi) sebagai service k3sgui.

Alamat: http://<ip-server>:8080  (wajib login)
Hak akses dibatasi: di server hanya lewat /usr/local/sbin/k3sgui-aksi, di agent hanya
lewat perintah paksa /usr/local/sbin/k3sgui-agen. Tidak ada perintah bebas.
"""
import collections, json, os, re, secrets, signal, subprocess, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
# Login sederhana untuk demo (ditulis langsung di kode, atas permintaan). Jangan bagikan berkas ini,
# dan jangan pakai password ini untuk akun atau perangkat lain.
LOGIN_USER = "admin"
LOGIN_PASSWORD = "kel3josjis"
UMUR_SESI = 8 * 3600
WEB = "http://192.168.1.127:30080"
# edge-api (dibuat teman) tidak bisa diresolve lewat nama Service "edge-api" dari sini, karena
# kontrol.py jalan di host langsung (bukan di dalam Pod) -- pakai NodePort-nya, IP sama kayak WEB.
EDGE_API = WEB.rsplit(":", 1)[0] + ":30081"
NAMA_SERVER = "sirpannpi"
HOST_SAH = {f"{h}:{PORT}" for h in ("192.168.1.127", "100.126.74.1", "sirpannpi", "sirpannpi.local", "localhost", "127.0.0.1")}
# Nama domain tambahan (mis. lewat Cloudflare Tunnel), satu per baris. Berkas ini boleh tidak ada.
BERKAS_DOMAIN = "/etc/k3sgui.domain"
try:
    with open(BERKAS_DOMAIN, encoding="utf-8") as f:
        HOST_SAH |= {b.strip().lower() for b in f if b.strip() and not b.startswith("#")}
except FileNotFoundError:
    pass
KUNCI = "/var/lib/k3sgui/id"
KNOWN_HOSTS = "/var/lib/k3sgui/known_hosts"
AGEN = {"raspberrypi-a": "raspi@192.168.1.128", "raspberrypi-b": "raspi@192.168.1.129"}
MAKS_POD = 6
MAKS_GAGAL, JEDA_KUNCI = 5, 60
TOKEN = secrets.token_hex(16)
FOLDER = os.path.dirname(os.path.abspath(__file__))
PEMBANTU = ["sudo", "-n", "/usr/local/sbin/k3sgui-aksi"]


def perintah_server(*arg):
    return PEMBANTU + [str(a) for a in arg]


def perintah_agen(node, kata):
    return ["ssh", "-i", KUNCI, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
            "-o", f"UserKnownHostsFile={KNOWN_HOSTS}", "-o", "StrictHostKeyChecking=yes", AGEN[node], kata]


# ---------- status asli dari API Kubernetes ----------
status = {"api_ok": False, "nodes": {}, "pods": [], "replicas": 0, "waktu": 0.0}
kunci_status = threading.Lock()

# ---------- generator beban HTTP asli, buat memicu HPA (bukan dikirim lewat sudo:
# cuma curl ke web sendiri, hak akses biasa k3sgui sudah cukup) ----------
MAKS_PARALEL_BEBAN = 60
beban = {"p": None, "n": 0}
kunci_beban = threading.Lock()


def mulai_beban(n):
    if not 1 <= n <= MAKS_PARALEL_BEBAN:
        raise ValueError(f"Jumlah paralel harus 1 sampai {MAKS_PARALEL_BEBAN}")
    with kunci_beban:
        if beban["p"] is not None:
            raise ValueError("Stress test sudah jalan")
        skrip = (f"for i in $(seq 1 {n}); do "
                 "( while true; do curl -s -o /dev/null --max-time 2 http://localhost:30080/; done ) & "
                 "done; wait")
        beban["p"] = subprocess.Popen(["bash", "-c", skrip], start_new_session=True)
        beban["n"] = n
    tulis(f"stress test dimulai: {n} klien paralel ke web (buat memicu HPA)")


def stop_beban():
    with kunci_beban:
        p = beban["p"]
        if p is None:
            return
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            p.wait(timeout=5)
        except (ProcessLookupError, subprocess.TimeoutExpired, OSError):
            pass
        beban["p"] = None
    tulis("stress test dihentikan")


# ---------- hitung device yang lagi buka panel, + kirim N request sekali jalan ----------
PENGUNJUNG_TTL = 8.0
MAKS_KIRIM_N = 50000  # batas maksimal request per klik tombol "Kirim request"
KONKUREN_KIRIM = 500   # berapa curl boleh jalan BARENGAN per klik -- diuji sampai sini server ~51% CPU/61% memori
pengunjung = {}  # id_perangkat -> waktu heartbeat terakhir
kunci_pengunjung = threading.Lock()


def catat_kunjungan(id_perangkat):
    with kunci_pengunjung:
        pengunjung[str(id_perangkat)[:64]] = time.time()


def daftar_pengunjung():
    """Buang yang sudah basi (tidak heartbeat), kembalikan daftar id yang masih aktif."""
    kini = time.time()
    with kunci_pengunjung:
        basi = [k for k, t in pengunjung.items() if kini - t > PENGUNJUNG_TTL]
        for k in basi:
            del pengunjung[k]
        return sorted(pengunjung.keys())


def kirim_n(n, siapa=""):
    n = max(1, min(MAKS_KIRIM_N, int(n)))
    label = siapa[:8] or "?"
    tulis(f"device {label} mulai kirim {n} request ke web ({KONKUREN_KIRIM} paralel)")

    def jalan():
        skrip = (f"seq {n} | xargs -P {KONKUREN_KIRIM} -I{{}} "
                 "curl -s -o /dev/null -w '%{http_code}\\n' --max-time 3 http://localhost:30080/")
        batas = max(60, int(n / KONKUREN_KIRIM) * 3 + 60)  # perkiraan waktu kasar + jeda aman
        try:
            r = subprocess.run(["bash", "-c", skrip], capture_output=True, text=True, timeout=batas)
            kode = r.stdout.split()
            sukses = sum(1 for k in kode if k == "200")
            tulis(f"device {label} selesai: {len(kode)}/{n} terkirim, {sukses} sukses (200), "
                  f"{len(kode) - sukses} gagal")
        except subprocess.TimeoutExpired:
            tulis(f"device {label}: kirim {n} request dihentikan paksa (lewat {batas} detik)")
        except Exception as e:
            tulis(f"device {label}: kirim {n} request error: {e}")

    threading.Thread(target=jalan, daemon=True).start()


# ---------- relay event request antar-device (biar animasi amplop device lain kelihatan
# di layar device lain juga -- tiap browser cuma tau request-nya sendiri tanpa ini) ----------
MAKS_EVENT_REQ = 300
req_feed = collections.deque(maxlen=MAKS_EVENT_REQ)
req_seq = 0
kunci_req = threading.Lock()


def catat_req(id_perangkat, pod, node, versi):
    global req_seq
    with kunci_req:
        req_seq += 1
        req_feed.append({"seq": req_seq, "id": str(id_perangkat)[:64], "pod": str(pod)[:64],
                          "node": str(node)[:64], "versi": str(versi)[:4]})


def urai(baris):
    hasil = {"api_ok": False, "nodes": {}, "pods": [], "replicas": 0, "hpa": None, "suhu_server": None}
    for b in baris:
        if b.startswith("T "):
            angka = b[2:].strip()
            if angka.isdigit():
                hasil["suhu_server"] = round(int(angka) / 1000, 1)
            continue
        if b.startswith("H "):
            bagian = b[2:].split("|")
            if len(bagian) == 3:
                sekarang, target, maks = bagian
                hasil["hpa"] = {
                    "sekarang": int(sekarang) if sekarang.isdigit() else None,
                    "target": int(target) if target.isdigit() else None,
                    "maks": int(maks) if maks.isdigit() else None,
                }
            continue
        k = b.split()
        if not k:
            continue
        if k[0] == "API":
            hasil["api_ok"] = k[1] == "1"
        elif k[0] == "N" and len(k) >= 3:
            hasil["nodes"][k[1]] = k[2].split(",")[0]
        elif k[0] == "R" and len(k) == 2:
            hasil["replicas"] = int(k[1])
        elif k[0] == "P" and len(k) == 7:
            hasil["pods"].append({"nama": k[1], "fase": k[2], "siap": k[3] == "true",
                                  "node": "" if k[4] == "<none>" else k[4],
                                  "dihapus": k[5] != "<none>", "versi": k[6]})
    return hasil


terakhir_dilihat = 0.0

# ---------- suhu CPU per Raspberry Pi (server dibaca lokal, agent lewat SSH) ----------
suhu = {}  # nama_node -> derajat Celsius
kunci_suhu = threading.Lock()


def pantau():
    while True:
        if time.time() - terakhir_dilihat > 15:
            time.sleep(1)
            continue
        try:
            r = subprocess.run(perintah_server("status"), capture_output=True, text=True, timeout=25)
            baru = urai(r.stdout.splitlines())
            with kunci_status:
                if baru["api_ok"]:
                    status.update(baru)
                else:
                    status["api_ok"] = False
                status["waktu"] = time.time()
            if baru["suhu_server"] is not None:
                with kunci_suhu:
                    suhu[NAMA_SERVER] = baru["suhu_server"]
        except Exception as e:
            print("pemantau:", e)
        time.sleep(2)


def pantau_suhu_agen():
    """Jalan di thread terpisah karena lewat SSH (lebih lambat dari status kubectl)."""
    while True:
        for node in AGEN:
            try:
                r = subprocess.run(perintah_agen(node, "suhu"), capture_output=True, text=True, timeout=8)
                angka = r.stdout.strip()
                if angka.isdigit():
                    with kunci_suhu:
                        suhu[node] = round(int(angka) / 1000, 1)
            except Exception as e:
                print(f"suhu {node}:", e)
            time.sleep(1)  # jeda antar-agent, jangan tembak SSH barengan
        time.sleep(4)


# ---------- aksi ----------
catatan = []
nomor_catatan = 0
# kunci sibuk per sasaran: aksi yang lama pada satu node tidak boleh memblokir tombol lain
KUNCI_AKSI = {nama: threading.Lock() for nama in ["web", NAMA_SERVER, *AGEN]}
# node -> ("mati" | "hidup", waktu). Dipakai untuk menjelaskan jeda sebelum API menyadari perubahan.
diminta = {}
TUNGGU_PULIH, TUNGGU_POD, SELANG_CEK = 120, 120, 3


def sasaran(d):
    """Daftar kunci yang dibutuhkan satu permintaan."""
    if d.get("aksi") == "pulihkan":
        return list(KUNCI_AKSI)
    return [d["node"]] if d.get("aksi") in ("matikan", "hidupkan") else ["web"]


def ambil_kunci(nama):
    """Ambil semua kunci sekaligus, atau tidak sama sekali."""
    terpegang = []
    for n in nama:
        if not KUNCI_AKSI[n].acquire(blocking=False):
            lepas(terpegang)
            return None
        terpegang.append(KUNCI_AKSI[n])
    return terpegang


def lepas(kunci):
    for k in kunci:
        k.release()


def tulis(teks):
    global nomor_catatan
    nomor_catatan += 1
    catatan.append({"id": nomor_catatan, "jam": time.strftime("%H:%M:%S"), "teks": teks})
    del catatan[:-40]


def keterangan_diminta(nodes, api_ok):
    """Buang catatan yang sudah tidak relevan, lalu kembalikan sisanya untuk ditampilkan."""
    hasil = {}
    for node, (apa, sejak) in list(diminta.items()):
        umur = time.time() - sejak
        siap = api_ok and (node == NAMA_SERVER or nodes.get(node) == "Ready")
        # "hidup": selesai begitu node siap. "mati": kalau 100 detik kemudian masih siap, ia menyala lagi dari luar panel
        if siap and ((apa == "hidup" and umur > 6) or (apa == "mati" and umur > 100)):
            diminta.pop(node, None)
        else:
            hasil[node] = {"apa": apa, "detik": int(umur)}
    return hasil


def susun(d):
    """Ubah permintaan web menjadi (judul, daftar argumen). Tanpa shell, dan nilainya divalidasi."""
    aksi = d.get("aksi")
    with kunci_status:
        pods, replicas = list(status["pods"]), status["replicas"]
    if aksi == "pulihkan":
        return "Pulihkan semua", None
    if aksi == "hapus_pod":
        nama = str(d.get("pod", ""))
        cocok = [p for p in pods if p["nama"] == nama]
        if not re.fullmatch(r"web-[a-z0-9]+-[a-z0-9]+", nama) or not cocok:
            raise ValueError("Pod tidak dikenal")
        if cocok[0]["dihapus"]:
            raise ValueError("Pod itu sedang dihapus")
        return f"kubectl delete pod {nama}", perintah_server("hapus", nama)
    if aksi == "skala":
        n = int(d.get("jumlah", 0))
        if not 1 <= n <= MAKS_POD:
            raise ValueError(f"Jumlah Pod harus 1 sampai {MAKS_POD}")
        return f"kubectl scale deployment web --replicas={n}", perintah_server("skala", n)
    if aksi == "versi":
        v = str(d.get("versi", ""))
        if v not in ("1", "2"):
            raise ValueError("Versi tidak dikenal")
        n = max(1, min(MAKS_POD, replicas or 2))
        return f"kubectl apply -f web-v{v}.yaml (replicas {n})", perintah_server("pasang", v, n)
    if aksi == "reset":
        return "kubectl apply -f web-v1.yaml (replicas 2) + rollout restart", perintah_server("reset")
    if aksi in ("matikan", "hidupkan"):
        node = d.get("node")
        if node == NAMA_SERVER:
            kata = "stop" if aksi == "matikan" else "start"
            return f"[server] systemctl {kata} k3s", perintah_server("server-" + aksi)
        if node not in AGEN:
            raise ValueError("Node tidak dikenal")
        judul = (f"[{node}] hentikan k3s-agent dan semua kontainernya" if aksi == "matikan"
                 else f"[{node}] systemctl start k3s-agent")
        return judul, perintah_agen(node, aksi)
    raise ValueError("Aksi tidak dikenal")


def satu_perintah(judul, perintah):
    """Jalankan satu perintah dan catat hasilnya. Mengembalikan True kalau berhasil."""
    tulis("$ " + judul)
    print("aksi:", judul, flush=True)
    try:
        r = subprocess.run(perintah, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        tulis("GAGAL: waktu habis: " + judul)
        return False
    except OSError as e:
        tulis(f"GAGAL: {e}")
        return False
    if r.returncode == 0:
        tulis("selesai: " + judul)
        return True
    pesan = (r.stderr or r.stdout).strip().splitlines()
    tulis("GAGAL: " + (pesan[-1] if pesan else f"kode {r.returncode}"))
    return False


def baca_cluster():
    try:
        r = subprocess.run(perintah_server("status"), capture_output=True, text=True, timeout=25)
    except (subprocess.TimeoutExpired, OSError):
        return urai([])
    return urai(r.stdout.splitlines())


def tunggu_sampai(syarat, batas):
    akhir = time.time() + batas
    while True:
        s = baca_cluster()
        if syarat(s):
            return True, s
        if time.time() >= akhir:
            return False, s
        time.sleep(SELANG_CEK)


def pod_siap(s):
    return [p for p in s["pods"] if p["siap"] and not p["dihapus"] and s["nodes"].get(p["node"]) == "Ready"]


def pulihkan():
    """Tombol penyelamat demo: hidupkan semua, tunggu Ready, lalu kembalikan web ke kondisi awal."""
    tulis("PULIHKAN: menghidupkan server dan semua agent")
    if satu_perintah("[server] systemctl start k3s", perintah_server("server-hidupkan")):
        diminta[NAMA_SERVER] = ("hidup", time.time())
    for node in AGEN:
        if satu_perintah(f"[{node}] systemctl start k3s-agent", perintah_agen(node, "hidupkan")):
            diminta[node] = ("hidup", time.time())
    tulis("PULIHKAN: menunggu semua node Ready")
    lengkap, s = tunggu_sampai(lambda s: s["api_ok"] and all(s["nodes"].get(n) == "Ready" for n in AGEN), TUNGGU_PULIH)
    if not s["api_ok"]:
        tulis("GAGAL: API server belum menjawab, cek Pi server")
        return
    if not lengkap:
        belum = ", ".join(n for n in AGEN if s["nodes"].get(n) != "Ready")
        tulis(f"GAGAL: belum Ready: {belum}. Cek Pi itu menyala dan IP-nya tetap")
    if not satu_perintah("kubectl apply -f web-v1.yaml (replicas 2) + rollout restart", perintah_server("reset")):
        return
    tulis("PULIHKAN: menunggu 2 Pod siap")
    beres, s = tunggu_sampai(lambda s: s["api_ok"] and len(s["pods"]) == 2 and len(pod_siap(s)) == 2
                             and all(p["versi"] == "1" for p in s["pods"]), TUNGGU_POD)
    if beres and lengkap:
        sebaran = ", ".join(sorted(p["node"] for p in s["pods"]))
        tulis(f"SIAP DEMO: 3 node, 2 Pod v1 ({sebaran})")
    elif beres:
        tulis("PERHATIAN: 2 Pod siap, tetapi tidak semua node Ready")
    else:
        tulis("GAGAL: Pod belum siap, coba Pulihkan lagi")


def jalankan(judul, perintah, kunci, permintaan):
    try:
        if perintah is None:
            pulihkan()
        elif satu_perintah(judul, perintah) and permintaan.get("aksi") in ("matikan", "hidupkan"):
            diminta[permintaan["node"]] = ("mati" if permintaan["aksi"] == "matikan" else "hidup", time.time())
    except Exception as e:  # kunci harus tetap lepas, dan kegagalan harus terlihat di panel
        print("aksi gagal:", repr(e), flush=True)
        tulis(f"GAGAL: {e}")
    finally:
        lepas(kunci)


# ---------- login ----------
sesi = {}  # kode sesi -> waktu kedaluwarsa
gagal_login = {}  # alamat IP -> (jumlah gagal, dikunci sampai)

HALAMAN_LOGIN = """<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Login Kontrol K3s</title>
<style>
 *{box-sizing:border-box;margin:0;padding:0}
 body{min-height:100vh;display:flex;align-items:center;justify-content:center;padding:16px;color:#f2f0ff;
      font-family:'Space Grotesk',system-ui,sans-serif;background:radial-gradient(ellipse at 50% 20%,#2a1263 0%,#0d0730 45%,#05030f 100%)}
 form{width:100%;max-width:340px;padding:28px;border-radius:20px;background:rgba(22,14,52,.7);border:1px solid rgba(170,140,255,.3);box-shadow:0 0 60px -12px #9d6bff}
 h1{font-size:22px;background:linear-gradient(90deg,#22e4ff,#9d6bff 50%,#ff4fd8);-webkit-background-clip:text;background-clip:text;color:transparent}
 p{font-size:12.5px;color:#a9a3d1;margin:6px 0 18px}
 label{display:block;font-size:12px;color:#a9a3d1;margin-bottom:5px}
 input{width:100%;padding:11px 13px;margin-bottom:13px;border-radius:11px;border:1px solid rgba(170,140,255,.35);background:rgba(5,3,15,.6);color:#fff;font:inherit}
 input:focus{outline:2px solid #22e4ff;border-color:transparent}
 button{width:100%;padding:11px;border:0;border-radius:99px;font:inherit;font-weight:700;color:#12052e;cursor:pointer;background:linear-gradient(90deg,#22e4ff,#ff4fd8)}
 .salah{color:#ff8fa3;margin:0 0 12px}
</style></head><body>
<form method="post" action="/login">
 <h1>K3s Control Center</h1>
 <p>Posttest Edge Computing &middot; masuk untuk mengontrol cluster</p>
 <!--PESAN-->
 <label for="u">Username</label><input id="u" name="user" autocomplete="username" required autofocus>
 <label for="s">Password</label><input id="s" name="password" type="password" autocomplete="current-password" required>
 <button type="submit">Masuk</button>
</form></body></html>"""


# ---------- web ----------
class Server(ThreadingHTTPServer):
    request_queue_size = 32  # bawaan 5 terlalu kecil untuk halaman yang meminta data terus-menerus


class Penangan(BaseHTTPRequestHandler):
    timeout = 15  # koneksi yang diam tidak boleh menahan thread selamanya
    server_version = "k3sgui"  # jangan bocorkan versi Python/BaseHTTP persis ke internet
    sys_version = ""

    def log_message(self, *a):
        pass

    def kirim(self, kode, isi, jenis="application/json", tambahan=()):
        data = isi if isinstance(isi, bytes) else json.dumps(isi).encode()
        self.send_response(kode)
        self.send_header("Content-Type", jenis)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        # header pengaman standar: klik-bajak, sniff MIME, bocor Referer, dan skrip pihak ketiga
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                          "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                          "font-src https://fonts.gstatic.com; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
                          "connect-src 'self'; frame-ancestors 'none'")
        for nama, nilai in tambahan:
            self.send_header(nama, nilai)
        self.end_headers()
        self.wfile.write(data)

    def host_sah(self):
        return self.headers.get("Host") in HOST_SAH

    def kode_sesi(self):
        cocok = re.search(r"(?:^|;\s*)sesi=([a-f0-9]+)", self.headers.get("Cookie", ""))
        return cocok.group(1) if cocok else ""

    def sudah_login(self):
        return sesi.get(self.kode_sesi(), 0) > time.time()

    def halaman_login(self, kode=200, pesan=""):
        isi = HALAMAN_LOGIN.replace("<!--PESAN-->", f'<p class="salah">{pesan}</p>' if pesan else "")
        self.kirim(kode, isi.encode(), "text/html; charset=utf-8")

    def arahkan(self, cookie):
        self.kirim(303, b"", "text/plain", [("Location", "/"), ("Set-Cookie", cookie)])

    def alamat_pengunjung(self):
        # lewat tunnel, semua koneksi datang dari server sendiri; alamat asli ada di header Cloudflare
        ip = self.client_address[0]
        if ip in ("127.0.0.1", "192.168.1.127"):
            return self.headers.get("CF-Connecting-IP", ip)[:64]
        return ip

    def masuk(self):
        ip = self.alamat_pengunjung()
        jumlah, sampai = gagal_login.get(ip, (0, 0))
        if sampai > time.time():
            return self.halaman_login(429, "Terlalu banyak percobaan. Tunggu sebentar.")
        try:
            panjang = int(self.headers.get("Content-Length", 0))
        except ValueError:
            panjang = 0
        if not 0 < panjang < 1000:
            return self.halaman_login(400, "Permintaan tidak wajar")
        isi = urllib.parse.parse_qs(self.rfile.read(panjang).decode(errors="replace"))
        user_cocok = secrets.compare_digest(isi.get("user", [""])[0].encode(), LOGIN_USER.encode())
        sandi_cocok = secrets.compare_digest(isi.get("password", [""])[0].encode(), LOGIN_PASSWORD.encode())
        if not (user_cocok and sandi_cocok):
            time.sleep(1)
            jumlah += 1
            gagal_login[ip] = (0, time.time() + JEDA_KUNCI) if jumlah >= MAKS_GAGAL else (jumlah, 0)
            print("login gagal dari", ip, flush=True)
            return self.halaman_login(401, "Username atau password salah")
        gagal_login.pop(ip, None)
        kode = secrets.token_hex(24)
        sesi[kode] = time.time() + UMUR_SESI
        aman = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        self.arahkan(f"sesi={kode}; HttpOnly; SameSite=Strict; Path=/; Max-Age={UMUR_SESI}{aman}")

    def do_GET(self):
        if not self.host_sah():
            return self.kirim(403, {"pesan": "host ditolak"})
        jalur = self.path.split("?")[0]
        if not self.sudah_login():
            if jalur == "/":
                return self.halaman_login()
            return self.kirim(401, {"pesan": "belum login"})
        if jalur == "/":
            with open(os.path.join(FOLDER, "index.html"), "rb") as f:
                return self.kirim(200, f.read(), "text/html; charset=utf-8")
        if jalur == "/info":
            try:
                with urllib.request.urlopen(WEB + "/info", timeout=2) as r:
                    return self.kirim(200, r.read())
            except Exception:
                return self.kirim(502, {"pesan": "web cluster tidak menjawab"})
        if jalur == "/api/sensor":
            try:
                with urllib.request.urlopen(EDGE_API + "/api/sensor", timeout=2) as r:
                    return self.kirim(200, r.read())
            except Exception:
                return self.kirim(502, {"pesan": "edge-api tidak menjawab"})
        if jalur == "/api/status":
            global terakhir_dilihat
            terakhir_dilihat = time.time()
            with kunci_status:
                s = dict(status)
            # data basi (panel baru dibuka, atau kubectl lambat) bukan berarti server mati
            memuat = time.time() - s.pop("waktu") > 20
            s.pop("suhu_server", None)  # internal saja; suhu asli digabung dari dict suhu{} di bawah
            with kunci_suhu:
                suhu_kini = dict(suhu)
            s.update(mode="kontrol", token=TOKEN, memuat=memuat, catatan=catatan[-20:],
                     diminta={} if memuat else keterangan_diminta(s["nodes"], s["api_ok"]),
                     sibuk=[n for n, k in KUNCI_AKSI.items() if k.locked()], maks=MAKS_POD,
                     beban=beban["n"] if beban["p"] is not None else 0,
                     suhu=suhu_kini, pengunjung_daftar=daftar_pengunjung(),
                     req_feed=list(req_feed)[-40:])
            return self.kirim(200, s)
        self.kirim(404, {"pesan": "tidak ada"})

    def do_POST(self):
        if not self.host_sah():
            return self.kirim(403, {"pesan": "host ditolak"})
        if self.path == "/login":
            return self.masuk()
        if self.path == "/logout":
            sesi.pop(self.kode_sesi(), None)
            return self.arahkan("sesi=; Path=/; Max-Age=0")
        if not self.sudah_login():
            return self.kirim(401, {"pesan": "belum login"})
        if self.headers.get("X-Token") != TOKEN or self.path != "/api/aksi":
            return self.kirim(403, {"pesan": "ditolak"})
        try:
            panjang = int(self.headers.get("Content-Length", 0))
            if not 0 < panjang < 2000:
                raise ValueError("permintaan tidak wajar")
            permintaan = json.loads(self.rfile.read(panjang))
            if permintaan.get("aksi") == "beban":
                if permintaan.get("mulai"):
                    mulai_beban(int(permintaan.get("n", 40)))
                else:
                    stop_beban()
                return self.kirim(200, {"pesan": "ok"})
            if permintaan.get("aksi") == "kunjung":
                catat_kunjungan(permintaan.get("id", ""))
                return self.kirim(200, {"pesan": "ok"})
            if permintaan.get("aksi") == "kirim_n":
                kirim_n(permintaan.get("n", 0), str(permintaan.get("id", "")))
                return self.kirim(200, {"pesan": "ok"})
            if permintaan.get("aksi") == "req_event":
                catat_req(permintaan.get("id", ""), permintaan.get("pod", ""),
                          permintaan.get("node", ""), permintaan.get("versi", ""))
                return self.kirim(200, {"pesan": "ok"})
            judul, perintah = susun(permintaan)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return self.kirim(400, {"pesan": str(e)})
        kunci = ambil_kunci(sasaran(permintaan))
        if kunci is None:
            return self.kirim(409, {"pesan": "aksi sebelumnya belum selesai"})
        threading.Thread(target=jalankan, args=(judul, perintah, kunci, permintaan), daemon=True).start()
        self.kirim(200, {"pesan": "dijalankan"})


if __name__ == "__main__":
    server = Server(("0.0.0.0", PORT), Penangan)
    threading.Thread(target=pantau, daemon=True).start()
    threading.Thread(target=pantau_suhu_agen, daemon=True).start()
    print(f"web kontrol di port {PORT}", flush=True)
    server.serve_forever()
