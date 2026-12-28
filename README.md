# Server Monitor

[English](README.md) | [繁體中文](README.zh-TW.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](Dockerfile)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Agentless SSH](https://img.shields.io/badge/Monitoring-Agentless%20(SSH)-16a34a)](#how-it-works)

**A lightweight, agentless NVIDIA GPU & Linux multi-server monitoring dashboard over SSH — built for research labs and AI teams.**

> **If you can SSH into a server, you can monitor it.**
> No agents or exporters on target machines, no Prometheus/Grafana stack, and no subscription fees.

## Preview

![Server Monitor Demo](docs/assets/en/demo.gif)

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/en/feature-overview.png" alt="Fleet Overview & Instant Filtering" />
      <br />
      <strong>Fleet Overview &amp; 1-Click Filtering</strong><br />
      Check online hosts, idle GPUs by model, and filter by free VRAM (<code>Idle</code> / <code>≥16G</code> / <code>≥24G</code>) or active user in one click.
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/en/feature-alerts.png" alt="Built-in Lab Alerts & Offline Countdown" />
      <br />
      <strong>Lab Alerts &amp; Reconnect Countdown</strong><br />
      Highlights GPU overheating (≥80°C/85°C), multi-user contention, high disk usage (75%/90%), and live SSH retry countdowns.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/en/feature-gpu-docker.png" alt="GPU VRAM Chart & Docker Process Details" />
      <br />
      <strong>VRAM Trend Tooltip &amp; Docker Attribution</strong><br />
      Hover VRAM history curves for exact GiB/MB readings, and click any process row to expand its Docker Container ID and full command path.
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/en/feature-mobile.png" alt="Responsive Mobile Layout" />
      <br />
      <strong>Mobile-Friendly Responsive UI</strong><br />
      Adapts cleanly to phones and tablets with zero horizontal overflow so you can check GPU availability anywhere.
    </td>
  </tr>
</table>

## Why Server Monitor?

In a shared GPU lab, the questions you ask every day are simple: **Which GPUs are free right now? How much VRAM is left? Who is using this card?**

| | `nvidia-smi` / `nvitop` | Prometheus + Grafana + DCGM | **Server Monitor** |
|---|---|---|---|
| **Multi-server single view** | Single host per SSH session | Yes | **Yes** |
| **Target server setup** | Install CLI on each host | Install exporters/agents on each host | **Zero setup (SSH only)** |
| **Per-user & Docker visibility** | Terminal only | Hard to map Linux users / PIDs | **Built-in user fullname, PID, runtime & Docker ID** |
| **Find idle GPUs / free VRAM** | Manual check per server | Custom PromQL required | **1-click filters (`Idle`, `≥16G`, `≥24G`)** |
| **Lab-specific alerts** | None | Manual alert rules | **Built-in idle-occupy, contention & overheat alerts** |
| **Deployment effort** | Low (single host) | High (multi-service stack) | **Minimal (single Docker Compose)** |

## Key Features

- **Fleet Overview & Instant Filtering** — At-a-glance KPIs (online hosts, idle GPUs by model, active alerts, running jobs) with one-click filters (`Idle GPU`, `Free ≥16G`, `Free ≥24G`, `Alerts only`) and instant search by host, GPU model, or user.
- **GPU-Focused Live Monitoring** — Real-time NVIDIA GPU utilization, VRAM trend charts, power draw/limit, and temperature, alongside host CPU, memory, and per-mount disk usage bars.
- **User & Docker Container Attribution** — Displays Linux username + real name (GECOS), PID, process name, elapsed runtime (`etime`), and detects Docker container IDs (cgroup v1 & v2) instead of leaving everything as `root`.
- **Built-in Lab Anomaly Detection** — Automatically highlights multi-user GPU contention (OOM risk), suspected idle GPU occupation (VRAM ≥ 30% with Util ≤ 2% for ≥ 5 min), GPU overheating (≥ 80°C / ≥ 85°C), high disk usage per mount (75% / 90%), RAM pressure, and sustained CPU load.
- **Multi-Language UI (`en` / `zh-TW` / `zh-CN`)** — Auto-detects browser language, supports instant header switching (saved in `localStorage`) and `?lang=` URL overrides, with modular JSON locale packs in `static/i18n/` for easy community translations.
- **Lightweight & Resilient** — Single combined SSH poll command over persistent keepalive connections, WebSocket real-time push with automatic HTTP polling fallback, exponential-backoff reconnect with live countdown, and responsive UI for desktop, tablet, and mobile.

## How It Works

Server Monitor runs on a single machine and collects metrics from all configured hosts over standard SSH:

```text
                     ┌─────────────────────┐
                     │   Server Monitor    │
                     │    Web Dashboard    │
                     └──────────┬──────────┘
                                │ SSH (keepalive)
             ┌──────────────────┼──────────────────┐
             ▼                  ▼                  ▼
      GPU Server 01      GPU Server 02      GPU Server 03
      CPU / RAM / Disk   CPU / RAM / Disk   CPU / RAM / Disk
      GPU / Users / PID  GPU / Users / PID  GPU / Users / PID
```

**Monitored servers only need:**
- A working SSH server
- Standard Linux utilities (`free`, `df`, `ps`, `/proc/stat`)
- `nvidia-smi` for NVIDIA GPU metrics *(CPU, memory, and disk monitoring still work on CPU-only servers)*

---

## Quick Start (Docker Compose)

### 1. Clone and prepare the config file

```bash
git clone https://github.com/tana0101/server-monitor.git
cd server-monitor
cp servers.example.json servers.json
```

> Tip: [servers.example.json](servers.example.json) already includes three ready-to-edit templates (**SSH key**, **password**, and **Docker host**) for reference.

### 2. Set up an SSH key (Recommended, 2 commands)

Run these two commands **as-is** in the project root once to create a dedicated key pair (`./monitor_key` and `./monitor_key.pub`). It stays inside this folder and **will not overwrite** your existing `~/.ssh/` keys:

```bash
ssh-keygen -t ed25519 -f ./monitor_key -N ""
chmod 600 monitor_key
```

Next, copy the public key to each **target server you want to monitor** (replace the placeholders with your server's details):

```bash
ssh-copy-id -i ./monitor_key.pub -p <SSH_PORT> <USERNAME>@<SERVER_IP>
```

- `<SSH_PORT>`: SSH port of the target server (usually `22`; change if your lab uses a custom port)
- `<USERNAME>`: Linux login username on that target server (e.g., `student`)
- `<SERVER_IP>`: IP address or hostname of that target server (e.g., `192.168.1.101`)

> You will be prompted once for that server's login password. Repeat this command for each server you want to monitor. You can verify passwordless login with: `ssh -i ./monitor_key -p <SSH_PORT> <USERNAME>@<SERVER_IP>`.

### 3. Edit `servers.json`

Replace the entries in `servers.json` with the servers you want to monitor:

```json
[
  {
    "name": "GPU-Server-01",
    "host": "192.168.1.101",
    "port": 22,
    "username": "student",
    "private_key": "/app/monitor_key"
  }
]
```

| Field | Meaning | Example |
|---|---|---|
| `name` | Display name shown on the dashboard (any label you like) | `"GPU-Server-01"` |
| `host` | IP address or hostname of the **target server to monitor** | `"192.168.1.101"` |
| `port` | **SSH port** of the target server (default `22`) | `22` |
| `username` | Linux SSH account used to connect to that target server | `"student"` |
| `private_key` | Path to the SSH private key (`"/app/monitor_key"` for Docker, `"./monitor_key"` for Python venv) | `"/app/monitor_key"` |
| `password` | *(Optional alternative to `private_key`)* SSH login password | `"your_password"` |

> **Prefer to test with password authentication first?** Replace `"private_key"` with `"password": "your_password"` in `servers.json`, and comment out the `- ./monitor_key:/app/monitor_key:ro` line in `docker-compose.yml` (otherwise Docker will create an empty `monitor_key/` directory when the file does not exist).
>
> Never commit `servers.json` or `monitor_key` to Git.

### 4. Start the dashboard

```bash
docker compose up -d --build
```

Open **`http://127.0.0.1:5000`** on the Docker host.

> By default, `docker-compose.yml` binds only to `127.0.0.1:5000` so port 5000 is not exposed directly to the network. Use an SSH tunnel or Nginx reverse proxy for remote access (see collapsible guides below).

---

## Advanced Guides

<details>
<summary><strong>Run Locally with Python venv (Linux / macOS / Windows)</strong></summary>

Suitable for local development or testing without Docker.

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp servers.example.json servers.json
python app.py
```

**Windows PowerShell:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item servers.example.json servers.json
python app.py
```

Then open `http://127.0.0.1:5000`.

</details>

<details>
<summary><strong>Monitor the Docker Host &amp; Common Docker Commands</strong></summary>

### Monitor the Docker Host

`docker-compose.yml` already maps `host.docker.internal` to the host gateway. To monitor the machine running Docker itself, add an entry in `servers.json`:

```json
{
  "name": "Host-Local",
  "host": "host.docker.internal",
  "port": 22,
  "username": "localuser",
  "private_key": "/app/monitor_key"
}
```

Ensure SSH is enabled on the host and accepts the configured key or password.

### Common Docker Commands

```bash
docker compose up -d --build   # Start or rebuild
docker compose logs -f         # Follow logs
docker compose restart         # Reload after editing servers.json
docker compose down            # Stop and remove container
```

</details>

<details>
<summary><strong>Remote Access via SSH Tunnel (Simplest for Personal Use)</strong></summary>

You do not need to expose port `5000` or configure Nginx for personal remote access. Run on your local machine:

```bash
ssh -L 5000:127.0.0.1:5000 -p <SSH_PORT> <USER>@<SERVER_IP>
```

Then open `http://127.0.0.1:5000` in your local browser.

</details>

<details>
<summary><strong>Production Deployment (Nginx Reverse Proxy + Basic Auth + UFW Firewall)</strong></summary>

For shared team access, keep Docker bound to `127.0.0.1:5000` and place Nginx in front.

### 1. Install Nginx and Basic Auth tools (Ubuntu / Debian)

```bash
sudo apt update
sudo apt install -y nginx apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd monitor_user
```

### 2. Configure Nginx with WebSocket support

Create `/etc/nginx/sites-available/server-monitor`:

```nginx
server {
    listen 80;
    server_name _;

    auth_basic "Server Monitor";
    auth_basic_user_file /etc/nginx/.htpasswd;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;

        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;

        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }
}
```

Enable the site:

```bash
sudo ln -s /etc/nginx/sites-available/server-monitor /etc/nginx/sites-enabled/server-monitor
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

Access via `http://<SERVER_IP>`.

> If exposed to the public Internet, add **HTTPS/TLS** (e.g., Let's Encrypt / Certbot). Basic Auth does not encrypt plain HTTP traffic.

### 3. Optional UFW Firewall

> **Warning:** Confirm your actual SSH port and keep your current SSH session open before enabling UFW.

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp    # Replace with your SSH port if customized
sudo ufw allow 80/tcp
# sudo ufw allow 443/tcp # Uncomment if HTTPS is enabled
sudo ufw enable
sudo ufw status verbose
```

</details>

<details>
<summary><strong>Troubleshooting &amp; Project Structure</strong></summary>

### Troubleshooting

- **Server shows Offline:** Verify SSH connectivity directly from the monitoring host:
  ```bash
  ssh -i ./monitor_key -p <PORT> <USER>@<SERVER_IP>
  ```
- **GPU info is missing:** Confirm `nvidia-smi` works on the target server.
- **Dashboard unreachable after Docker start:** Check `docker compose ps` and `docker compose logs -f`, and confirm you are opening `http://127.0.0.1:5000` locally.
- **Other machines cannot reach port 5000:** Expected by default (`127.0.0.1:5000` binding). Use an SSH tunnel or Nginx reverse proxy.
- **Cross-network / VPN / Firewall:** Ensure the monitoring host can reach each target server's SSH port.

### Project Structure

```text
server-monitor/
├── app.py                  # Flask + Socket.IO backend & SSH poller
├── templates/
│   └── index.html          # Lightweight HTML/CSS/Chart.js dashboard
├── static/
│   └── i18n/               # Modular JSON locale packs (en, zh-TW, zh-CN)
├── servers.example.json    # Sample server configuration
├── requirements.txt        # Pinned Python dependencies
├── Dockerfile
├── docker-compose.yml
├── docs/
│   └── assets/             # Localized demo GIFs & feature screenshots (en, zh-TW, zh-CN)
├── README.md
├── README.zh-TW.md
└── README.zh-CN.md
```

Local runtime files (excluded by `.gitignore`): `servers.json`, `monitor_key`, `monitor_key.pub`.

</details>

---

## Security Notes

- Never commit `servers.json`, `monitor_key*`, or `.env` to a public repository.
- Prefer SSH keys (`chmod 600 monitor_key`) with a least-privilege monitoring account over plaintext passwords.
- Do not expose port `5000` directly to the Internet; use an SSH tunnel or Nginx + authentication + HTTPS/TLS.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
