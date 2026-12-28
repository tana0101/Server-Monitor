# Server Monitor

[English](README.md) | [繁體中文](README.zh-TW.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](Dockerfile)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Agentless SSH](https://img.shields.io/badge/Monitoring-Agentless%20(SSH)-16a34a)](#運作方式)

**專為研究室與 AI 團隊打造的輕量、免安裝 Agent（Agentless）多主機 NVIDIA GPU / Linux 監控儀表板。**

> **只要能 SSH 進 Server，就能監控 Server。**
> 不需在每台主機安裝監控 Agent 或 Exporter，不需架設 Prometheus / Grafana，完全免費開源。

## Preview

![Server Monitor Demo](docs/assets/zh-TW/demo.gif)

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-TW/feature-overview.png" alt="一頁總覽與快速篩選" />
      <br />
      <strong>一頁總覽與一鍵找空卡</strong><br />
      即時統整在線主機、各型號空閒 GPU，支援依 <code>空閒 GPU</code>、<code>剩 ≥16G</code>、<code>剩 ≥24G</code> 或使用者一鍵篩選。
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-TW/feature-alerts.png" alt="異常告警與離線重連倒數" />
      <br />
      <strong>研究室異常告警與離線倒數</strong><br />
      自動標示 GPU 過熱（≥80°C/85°C）、多人搶卡、磁碟水位（75%/90%）與斷線後的 SSH 自動重試倒數。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-TW/feature-gpu-docker.png" alt="VRAM 趨勢圖與 Docker 程序展開" />
      <br />
      <strong>VRAM 趨勢 Tooltip 與 Docker 歸屬</strong><br />
      滑過曲線即時讀取精確 GiB/MB 數值，點擊程序列即可展開完整指令路徑與 Docker Container ID（刷新不收合）。
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-TW/feature-mobile.png" alt="手機 RWD 響應式介面" />
      <br />
      <strong>手機／平板 RWD 響應式介面</strong><br />
      自動收斂為直排卡片、不出現水平捲軸，出門在外也能用手機隨時查看誰在用卡、訓練是否完成。
    </td>
  </tr>
</table>

## 為什麼選擇 Server Monitor？

在多人共用 GPU Server 的研究室環境裡，每天最常問的問題其實很單純：**哪張 GPU 現在有空？剩多少 VRAM？現在是誰在用這張卡？**

| 比較項目 | `nvidia-smi` / `nvitop` | Prometheus + Grafana + DCGM | **Server Monitor** |
|---|---|---|---|
| **多台主機一頁總覽** | 需逐台 SSH 登入查看 | 支援 | **支援** |
| **被監控端設定** | 每台需安裝 CLI 工具 | 每台需部署 Exporter / Agent | **零安裝（僅需既有的 SSH）** |
| **GPU 使用者與 Docker 識別** | 僅單機終端機 | 不易直接對應 Linux 帳號 / PID | **內建實名、PID、運行時間與 Docker ID** |
| **快速找空卡 / 剩餘 VRAM** | 逐台人工比對 | 需自行撰寫 PromQL | **一鍵篩選（空閒 / ≥16G / ≥24G）** |
| **研究室專屬提醒** | 無 | 需自行設定告警規則 | **開箱即用（閒置佔卡、多人搶卡、過熱）** |
| **部署與維運成本** | 低（但限單機） | 高（多服務架構） | **極低（單一 Docker Compose）** |

## 核心特色

- **一頁式總覽與快速篩選**：頂部即時彙整在線主機、各型號空閒 GPU、系統警示與活躍運算，提供一鍵篩選（`空閒 GPU`、`剩 ≥16G`、`剩 ≥24G`、`僅異常`）及主機／顯卡／使用者即時搜尋。
- **聚焦 GPU 狀態監控**：即時呈現 NVIDIA GPU 使用率、VRAM 歷史趨勢圖、功耗上限與溫度，並同步顯示主機 CPU、記憶體與各掛載點磁碟水位進度條。
- **使用者實名與 Docker 容器辨識**：自動讀取系統 GECOS 顯示真實姓名、PID、程序名稱與已運行時間（`etime`），並透過 cgroup（v1 / v2）辨識 Docker Container ID，不再只看到一堆 `root`。
- **內建研究室常見異常告警**：自動標示**同卡多人搶顯存（OOM 風險）**、**疑似閒置佔卡**（VRAM ≥ 30% 但 Util ≤ 2% 持續 ≥ 5 分鐘）、**GPU 過熱**（≥ 80°C / ≥ 85°C）、磁碟各掛載點水位（75% / 90%）、系統 RAM 吃緊與 CPU 持續滿載。
- **多國語言介面（English / 繁體中文 / 简体中文）**：自動偵測瀏覽器語系，右上角可免重整即時切換（`localStorage` 記憶）並支援 `?lang=` 參數；語言包獨立存放於 `static/i18n/`，方便擴充其他語系。
- **輕量且連線穩定**：以單一合併 SSH 指令搭配 Keepalive 長連線低負擔採集；支援 WebSocket 即時推播與 HTTP 輪詢備援、斷線指數退避自動重連倒數，並具備桌機／平板／手機 RWD 響應式版面。

## 運作方式

Server Monitor 只需部署在一台主機上，直接透過既有的 SSH 連線向各台 Server 取得系統狀態：

```text
                     ┌─────────────────────┐
                     │   Server Monitor    │
                     │    Web Dashboard    │
                     └──────────┬──────────┘
                                │ SSH（長連線）
             ┌──────────────────┼──────────────────┐
             ▼                  ▼                  ▼
      GPU Server 01      GPU Server 02      GPU Server 03
      CPU / RAM / Disk   CPU / RAM / Disk   CPU / RAM / Disk
      GPU / Users / PID  GPU / Users / PID  GPU / Users / PID
```

**被監控主機只需要：**
- 可正常連線的 SSH Server
- 常見 Linux 指令（`free`、`df`、`ps`、`/proc/stat`）
- 若需監控 NVIDIA GPU，可正常執行 `nvidia-smi` *(無 GPU 的主機仍可正常監控 CPU、Memory 與 Disk)*

---

## Quick Start（Docker Compose）

### 1. 下載專案並複製設定範本

```bash
git clone https://github.com/tana0101/server-monitor.git
cd server-monitor
cp servers.example.json servers.json
```

> 提示：[servers.example.json](servers.example.json) 內已提供三種範本（**SSH 金鑰驗證**、**密碼驗證**、**監控宿主機本機**）可以直接參考修改。

### 2. 建立並部署 SSH 金鑰（推薦，照著貼上即可）

在專案根目錄**直接複製執行**以下兩行，產生一組專用的 SSH 金鑰（`./monitor_key` 與 `./monitor_key.pub`）。金鑰只會建立在專案資料夾內，**不會覆蓋或影響你原本電腦的 `~/.ssh/` 設定**：

```bash
ssh-keygen -t ed25519 -f ./monitor_key -N ""
chmod 600 monitor_key
```

接著把公鑰複製到每台**欲監控的遠端伺服器**（將 `<...>` 換成你伺服器的實際資訊）：

```bash
ssh-copy-id -i ./monitor_key.pub -p <SSH_PORT> <USERNAME>@<SERVER_IP>
```

- `<SSH_PORT>`：欲監控伺服器的 SSH Port（一般預設為 `22`，若研究室有自訂埠如 `2026` 請填實際連接埠）
- `<USERNAME>`：該伺服器上的 Linux 登入帳號（例如 `student`）
- `<SERVER_IP>`：欲監控伺服器的 IP 或網域名稱（例如 `192.168.1.101`）

> 執行時會要求輸入一次該伺服器的登入密碼；若有多台伺服器，對每台各執行一次 `ssh-copy-id` 即可。完成後可用 `ssh -i ./monitor_key -p <SSH_PORT> <USERNAME>@<SERVER_IP>` 測試是否能免密碼登入。

### 3. 編輯 `servers.json`

將 `servers.json` 內的設定改成你要監控的主機清單：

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

| 欄位 | 說明 | 範例 |
|---|---|---|
| `name` | 顯示在儀表板上的主機名稱（可自由命名） | `"GPU-Server-01"` |
| `host` | **欲監控目標伺服器**的 IP 位址或網域名稱 | `"192.168.1.101"` |
| `port` | **欲監控目標伺服器**的 SSH Port（預設 `22`） | `22` |
| `username` | 登入該目標伺服器使用的 Linux 帳號 | `"student"` |
| `private_key` | SSH 私鑰路徑（Docker 請填 `"/app/monitor_key"`；Python venv 請填 `"./monitor_key"`） | `"/app/monitor_key"` |
| `password` | *（選用，與 `private_key` 二擇一）* 該帳號的 SSH 登入密碼 | `"your_password"` |

> **如果想先用密碼快速試跑（略過步驟 2）**：把 `servers.json` 的 `"private_key"` 換成 `"password": "你的密碼"`，並記得先將 `docker-compose.yml` 內的 `- ./monitor_key:/app/monitor_key:ro` 那一行註解掉（否則檔案不存在時 Docker 會自動建出空的 `monitor_key/` 資料夾）。
>
> 請勿將 `servers.json` 或 `monitor_key` 提交至 Git。

### 4. 啟動服務

```bash
docker compose up -d --build
```

於執行 Docker 的主機開啟瀏覽器前往 **`http://127.0.0.1:5000`** 即可開始監控。

> `docker-compose.yml` 預設僅綁定 `127.0.0.1:5000`，不會直接對外網暴露連接埠。如需從其他電腦存取，請參考下方折疊區塊的 SSH Tunnel 或 Nginx 反向代理設定。

---

## 進階設定與部署指南

<details>
<summary><strong>使用 Python venv 本機執行（Linux / macOS / Windows）</strong></summary>

適合本機開發、測試或直接修改程式碼時使用。

**Linux / macOS：**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp servers.example.json servers.json
python app.py
```

**Windows PowerShell：**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item servers.example.json servers.json
python app.py
```

啟動後開啟 `http://127.0.0.1:5000`。

</details>

<details>
<summary><strong>監控 Docker 宿主機 &amp; 常用 Docker 指令</strong></summary>

### 監控 Docker 宿主機本身

`docker-compose.yml` 已設定 `host.docker.internal:host-gateway`。若想一併監控執行 Docker 的宿主機，可在 `servers.json` 中加入：

```json
{
  "name": "Host-Local",
  "host": "host.docker.internal",
  "port": 22,
  "username": "localuser",
  "private_key": "/app/monitor_key"
}
```

請確認宿主機已啟用 SSH Server 且可透過該帳號與金鑰／密碼登入。

### 常用 Docker 指令

```bash
docker compose up -d --build   # 啟動或重新建置
docker compose logs -f         # 即時查看 Log
docker compose restart         # 修改 servers.json 後重啟套用
docker compose down            # 停止並移除容器
```

</details>

<details>
<summary><strong>遠端存取：SSH Tunnel（個人使用最簡單）</strong></summary>

如果只需自己從遠端電腦瀏覽 Dashboard，不需要開放 Port `5000` 或設定 Nginx。在自己的電腦執行：

```bash
ssh -L 5000:127.0.0.1:5000 -p <SSH_PORT> <USER>@<SERVER_IP>
```

接著在本機瀏覽器開啟 `http://127.0.0.1:5000` 即可。

</details>

<details>
<summary><strong>正式環境部署：Nginx 反向代理 + Basic Auth + UFW 防火牆</strong></summary>

若需開放給研究室或團隊長期多人存取，建議維持 Docker 僅綁定 `127.0.0.1:5000`，由 Nginx 作為外部入口。

### 1. 安裝 Nginx 與 Basic Auth 工具（Ubuntu / Debian）

```bash
sudo apt update
sudo apt install -y nginx apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd monitor_user
```

### 2. 設定 Nginx（支援 WebSocket）

建立 `/etc/nginx/sites-available/server-monitor`：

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

啟用站台設定：

```bash
sudo ln -s /etc/nginx/sites-available/server-monitor /etc/nginx/sites-enabled/server-monitor
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

完成後即可透過 `http://<SERVER_IP>` 存取。

> 若服務會經由公網 Internet 存取，強烈建議搭配 **HTTPS/TLS**（如 Let's Encrypt / Certbot），因 Basic Auth 不會加密 HTTP 傳輸內容。

### 3. 設定 UFW 防火牆（選用）

> **注意：** 啟用防火牆前請務必確認實際 SSH Port，並保留目前 SSH 連線直到新連線測試成功。

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp    # 若有修改 SSH Port 請替換為實際連接埠
sudo ufw allow 80/tcp
# sudo ufw allow 443/tcp # 若已啟用 HTTPS 請取消註解
sudo ufw enable
sudo ufw status verbose
```

</details>

<details>
<summary><strong>常見排錯（Troubleshooting）與專案結構</strong></summary>

### 常見排錯

- **主機顯示離線（Offline）**：先於監控主機手動測試 SSH 連線是否正常：
  ```bash
  ssh -i ./monitor_key -p <PORT> <USER>@<SERVER_IP>
  ```
- **沒有顯示 GPU 資訊**：登入目標主機確認 `nvidia-smi` 可正常執行。
- **Docker 啟動後打不開網頁**：檢查 `docker compose ps` 與 `docker compose logs -f`，並確認本機是開啟 `http://127.0.0.1:5000`。
- **其他電腦無法直連 Port 5000**：此為預設安全設計（僅綁定 `127.0.0.1:5000`），請改用 SSH Tunnel 或 Nginx 反向代理。
- **跨網段 / VPN / 防火牆**：請確認監控主機可連通各被監控伺服器的 SSH Port。

### 專案結構

```text
server-monitor/
├── app.py                  # Flask + Socket.IO 後端與 SSH 輪詢採集
├── templates/
│   └── index.html          # 輕量原生 HTML/CSS/Chart.js 儀表板
├── static/
│   └── i18n/               # 獨立 JSON 語言包（en、zh-TW、zh-CN）
├── servers.example.json    # 伺服器設定範例
├── requirements.txt        # 鎖定版本的 Python 相依套件
├── Dockerfile
├── docker-compose.yml
├── docs/
│   └── assets/             # 三語示範 GIF 與功能特寫圖（en、zh-TW、zh-CN）
├── README.md
├── README.zh-TW.md
└── README.zh-CN.md
```

執行時於本機建立的敏感檔案（已由 `.gitignore` 排除）：`servers.json`、`monitor_key`、`monitor_key.pub`。

</details>

---

## 安全性建議

- 切勿將 `servers.json`、`monitor_key*` 或 `.env` 提交至公開 Git Repository。
- 正式環境請優先使用 SSH Key（`chmod 600 monitor_key`）並搭配最小權限帳號，避免明碼儲存密碼。
- 請勿將 Port `5000` 直接暴露於公網；對外存取請透過 SSH Tunnel 或 Nginx + 身份驗證 + HTTPS/TLS。

## License

本專案採用 MIT License 授權，詳見 [LICENSE](LICENSE)。
