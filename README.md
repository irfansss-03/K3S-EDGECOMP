# Multi-Node K3s Cluster on Raspberry Pi 5: Web Orchestration, HPA Autoscaling, and MQTT IoT Telemetry

Edge Computing Workshop, Group 3.
Internet Engineering Technology, Politeknik Elektronika Negeri Surabaya.
Lecturer: Febby Ronaldo, S.Tr.T., M.Tr.Kom.

Follow the steps from top to bottom to rebuild the whole system.

## Objectives

1. Build a K3s cluster with 1 server (control plane) and 2 agents (workers) on Raspberry Pi 5.
2. Deploy a web application as a Deployment and NodePort Service.
3. Observe self-healing, rolling updates, and CPU autoscaling (HPA).
4. Operate the cluster from a web control panel with limited privileges.
5. Collect ESP32 sensor data over MQTT, with failover between agents.

## Architecture

![K3s cluster architecture](docs/diagram-arsitektur.png)

The diagram uses generic names. The code uses `sirpannpi` (server), `raspberrypi-a` and `raspberrypi-b` (agents).

| Component | Runs on | Port |
|---|---|---|
| `web` (Nginx, 2 to 6 replicas) | agents | NodePort 30080 |
| `edge-api` (Python, 2 replicas) | agents, one per node | NodePort 30081 |
| `mosquitto` (MQTT broker, 1 replica) | one of the agents | NodePort 31883 (ESP32), ClusterIP 1883 (in-cluster) |
| K3s API server | server | 6443 (the agents open the connection) |
| Control panel | server | 8080 |

The web layer is **load balanced** across Pods on both agents. The MQTT layer uses **failover**: there is one broker, and the ESP32 tries the next agent address if the first one fails.

## Result

**Web dashboard** (`http://<agent-ip>:30080`): which Pods answer, on which node, and which version.

![Web dashboard](docs/web-dashboard.jpg)

**Control panel** (`http://<server-ip>:8080`) while `raspberrypi-a` is stopped: the node is `NotReady` and replacement Pods are served from `raspberrypi-b`.

![Control panel during a node failure](docs/panel-kontrol.webp)

The dashboard labels are in Indonesian.

## Equipment

| Item | Qty | Notes |
|---|---|---|
| Raspberry Pi 5 (4 GB RAM or more) | 3 | 1 server, 2 agents |
| microSD 32 GB+ with Raspberry Pi OS 64-bit | 3 | SSH enabled |
| One LAN or WiFi network with internet access | 1 | DHCP reservation recommended |
| Laptop with an SSH client | 1 | |
| ESP32 Dev Board and a DHT11 or DHT22 sensor | 1 | |
| Arduino IDE with the ESP32 board package | 1 | |

## Before you start

- Use these **exact hostnames**: `sirpannpi`, `raspberrypi-a`, `raspberrypi-b`. The dashboard and panel rely on them.
- Use the user name `raspi` on both agents (or pass `AGENT_USER=` in step 9).
- Keep each Pi on **one network only** (cable or WiFi, not both).
- Keep the IP addresses fixed. The cluster is configured with them.

## Procedure

### Step 1. Prepare all three Pis

Run on each Pi, using that Pi's name:

```bash
sudo hostnamectl set-hostname sirpannpi        # or raspberrypi-a / raspberrypi-b
sudo apt update && sudo apt install -y git curl netcat-openbsd
git clone https://github.com/irfansss-03/K3S-EDGECOMP.git ~/k3s-posttest
cd ~/k3s-posttest
hostname -I
```

Write down the three IP addresses. All later commands are run inside `~/k3s-posttest`.

### Step 2. Enable the memory cgroup (both agents)

```bash
bash setup/prep-agent-pi5.sh
sudo reboot
```

After the reboot, `cat /boot/firmware/cmdline.txt` must be a single line ending with `cgroup_memory=1 cgroup_enable=memory`. The file already exists on Raspberry Pi OS; the script only appends to it.

### Step 3. Install the K3s server

On `sirpannpi`:

```bash
bash setup/install-server.sh
echo 'alias kubectl="sudo k3s kubectl"' >> ~/.bashrc && source ~/.bashrc
```

The script prints `SERVER_IP` and `TOKEN`.

### Step 4. Join the agents

On each agent:

```bash
cd ~/k3s-posttest
SERVER_IP=<server-ip> TOKEN=<token> bash setup/install-agent.sh
```

Check on the server (all three nodes must become `Ready`):

```bash
kubectl get nodes -o wide
kubectl describe node sirpannpi | grep Taints
```

All remaining `kubectl` commands run on the server.

### Step 5. Deploy the web application (version 1)

```bash
kubectl apply -f web-v1.yaml
kubectl apply -f hpa-web.yaml
kubectl get pods -o wide
```

After about a minute there are 2 `web` Pods, only on the agents. Open `http://<agent-ip>:30080`; **both** agent addresses must answer.

### Step 6. Autoscaling (HPA)

HPA settings: CPU request 25m, target 15%, 2 to 6 replicas, 60 s scale-down window. The target is low on purpose so the lab can trigger it.

Check that `TARGETS` shows a percentage, not `<unknown>`:

```bash
kubectl get hpa web
```

Generate load from the laptop (stop with `Ctrl+C`):

```bash
while true; do for i in $(seq 1 30); do curl -s http://<agent-ip>:30080 > /dev/null & done; wait; done
```

Watch on the server:

```bash
kubectl get hpa web -w
kubectl top pods -l app=web
```

Replicas rise while loaded and fall back to 2 a few minutes after the load stops.

### Step 7. Self-healing

On one agent:

```bash
sudo systemctl stop k3s-agent
sudo /usr/local/bin/k3s-killall.sh
```

On the server, the node turns `NotReady` after about 15 s, and replacement Pods appear on the other agent about 30 s later:

```bash
kubectl get nodes
kubectl get pods -o wide
```

Start the agent again with `sudo systemctl start k3s-agent`. Running Pods are not moved back automatically; rebalance with:

```bash
kubectl rollout restart deployment web
```

### Step 8. Rolling update (no downtime)

```bash
sed 's/replicas: 1/replicas: 2/' web-v2.yaml | kubectl apply -f -
kubectl rollout status deployment web
```

The dashboard changes to version 2 one Pod at a time. Roll back with `kubectl rollout undo deployment web`.

### Step 9. Web control panel

On the server (you will be asked to choose a password):

```bash
AGENT_A_IP=<agent-a-ip> AGENT_B_IP=<agent-b-ip> bash setup/install-panel.sh
```

The script ends by printing one command. Run that command on **each agent**, inside `~/k3s-posttest`.

Open `http://<server-ip>:8080`, log in as `admin`, and check that all three nodes show a temperature. The panel can stop/start nodes, scale Pods, switch versions, and run a CPU stress test.

The panel only has these privileges: it runs as the user `k3sgui` (no login shell), may run one `sudo` wrapper with a fixed list of actions, and its SSH key on the agents can only run `stop`, `start`, and `read temperature`, from the server address only.

### Step 10. MQTT broker and sensor API

```bash
kubectl apply -f esp-mqtt-edge.yaml
kubectl get pods -o wide
nc -zv <agent-a-ip> 31883
nc -zv <agent-b-ip> 31883
```

Both `nc` tests succeed even though there is only one broker Pod. `edge-api` downloads `paho-mqtt` when its container starts, so Pods need internet access; give them a minute to become `1/1`.

### Step 11. ESP32 sensor

| Sensor wire | ESP32 pin |
|---|---|
| Red (VCC) | 3V3 |
| Black (GND) | GND |
| Yellow (SIG) | GPIO 26 |
| White (NC) | not connected |

1. In Arduino IDE install **DHT sensor library** (Adafruit) and **PubSubClient** (Nick O'Leary).
2. Open `esp32/dht22_mqtt_failover.ino`.
3. Set `WIFI_SSID`, `WIFI_PASSWORD`, and the two agent addresses in `MQTT_AGENTS[]`.
4. Set `DHT_TYPE` to your sensor (`DHT11` or `DHT22`).
5. Upload and open the Serial Monitor at 115200 baud.

Readings appear on the dashboard about every 2.5 s. To test failover:

```bash
kubectl delete pod -l app=mosquitto
```

The ESP32 reconnects and keeps publishing.

### Step 12. Final checklist

- [ ] 3 nodes `Ready`, server tainted `NoSchedule`
- [ ] `:30080` answers on both agent addresses
- [ ] Stopping one agent moves its Pods to the other
- [ ] The update to version 2 completes without failed requests
- [ ] HPA adds replicas under load and removes them afterwards
- [ ] The panel shows all three nodes with temperatures
- [ ] Sensor data is displayed, also after the broker Pod is deleted

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Node `NotReady` after changing network | Addresses are fixed in the configuration. Re-run steps 3, 4 and 9 with the new addresses |
| Agent cannot join | Wrong `TOKEN` or `SERVER_IP`; check `sudo journalctl -u k3s-agent -f` |
| `edge-api` stays `0/1` | Pods cannot reach the internet to download `paho-mqtt` |
| HPA shows `<unknown>` | Wait a minute for metrics-server |
| Panel shows no agent temperature | Run the agent command from step 9 again on that agent |
| All Pods on one node | `kubectl rollout restart deployment web` |

## Repository layout

| Path | Content |
|---|---|
| `setup/` | Installation scripts for the server, agents, and control panel |
| `web-v1.yaml`, `web-v2.yaml` | 3D dashboard (ConfigMap, Deployment, Service) |
| `hpa-web.yaml` | HorizontalPodAutoscaler |
| `esp-mqtt-edge.yaml` | `mosquitto` broker and `edge-api` |
| `esp32/` | ESP32 sketch with failover |
| `kontrol/` | Control panel source |

## Security note

This is a lab project, not production software. The panel uses plain HTTP and the broker accepts anonymous connections. Run it only on a lab network, and never commit passwords, tokens, or keys.

## References

- [K3s](https://docs.k3s.io/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)
- [Taints and Tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Service](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Eclipse Mosquitto](https://mosquitto.org/documentation/)
- [PubSubClient](https://github.com/knolleary/pubsubclient)

## License

[MIT](LICENSE)
