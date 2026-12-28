# Server Monitor

[English](README.md) | [繁體中文](README.zh-TW.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](Dockerfile)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Agentless SSH](https://img.shields.io/badge/Monitoring-Agentless%20(SSH)-16a34a)](#工作原理)

**专为实验室与 AI 团队打造的轻量、免安装 Agent（Agentless）多主机 NVIDIA GPU / Linux 监控仪表盘。**

> **只要能 SSH 连上服务器，就能监控服务器。**
> 无需在每台被监控主机安装 Agent 或 Exporter，无需搭建 Prometheus / Grafana，完全免费开源。

## 效果预览

![Server Monitor Demo](docs/assets/zh-CN/demo.gif)

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-CN/feature-overview.png" alt="集群总览与一键筛选" />
      <br />
      <strong>集群总览与一键找空闲卡</strong><br />
      实时汇总在线主机与各型号空闲 GPU，支持按 <code>空闲 GPU</code>、<code>剩 ≥16G</code>、<code>剩 ≥24G</code> 或用户一键筛选。
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-CN/feature-alerts.png" alt="实验室异常告警与离线倒计时" />
      <br />
      <strong>实验室异常告警与离线倒计时</strong><br />
      自动高亮 GPU 过热（≥80°C/85°C）、多人抢卡、磁盘水位（75%/90%）以及断线后的 SSH 自动重试倒计时。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-CN/feature-gpu-docker.png" alt="显存趋势图与 Docker 进程详情" />
      <br />
      <strong>显存趋势 Tooltip 与 Docker 归属</strong><br />
      悬停显存曲线查看精确 GiB/MB 数值，点击进程行即可展开完整命令路径与 Docker Container ID（刷新保持展开）。
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/zh-CN/feature-mobile.png" alt="移动端 RWD 响应式界面" />
      <br />
      <strong>手机／平板 RWD 响应式界面</strong><br />
      自动收敛为单列直排、无水平滚动条，随时在手机上查看显卡占用与训练进度。
    </td>
  </tr>
</table>

## 为什么选择 Server Monitor？

在多人共用 GPU 服务器的实验室环境里，每天最常问的问题其实很简单：**哪张卡现在空闲？还剩多少显存？现在是谁在用这张卡？**

| 对比项 | `nvidia-smi` / `nvitop` | Prometheus + Grafana + DCGM | **Server Monitor** |
|---|---|---|---|
| **多台服务器同页总览** | 需逐台 SSH 登录查看 | 支持 | **支持** |
| **被监控端配置** | 每台需安装 CLI 工具 | 每台需部署 Exporter / Agent | **零安装（仅需已有 SSH）** |
| **GPU 用户与 Docker 识别** | 仅单机终端可见 | 不易直接对应 Linux 用户 / PID | **内置真实姓名、PID、运行时长与 Docker ID** |
| **快速找空闲卡 / 剩余显存** | 逐台人工比对 | 需自行编写 PromQL | **一键筛选（空闲 / ≥16G / ≥24G）** |
| **实验室场景告警** | 无 | 需自行配置告警规则 | **开箱即用（闲置占卡、多人抢卡、过热）** |
| **部署与维护成本** | 低（但仅限单机） | 高（多服务架构） | **极低（单个 Docker Compose）** |

## 核心特性

- **集群总览与快速筛选**：顶部实时汇总在线主机、各型号空闲 GPU、系统告警与活跃任务，支持一键筛选（`空闲 GPU`、`剩 ≥16G`、`剩 ≥24G`、`仅异常`）以及按主机名／显卡型号／用户名实时搜索。
- **聚焦 GPU 状态监控**：实时展示 NVIDIA GPU 利用率、显存（VRAM）历史趋势图、功耗上限与温度，并同步显示主机 CPU、内存及各挂载点磁盘水位进度条。
- **用户实名与 Docker 容器识别**：自动读取系统 GECOS 显示真实姓名、PID、进程名与已运行时长（`etime`），并通过 cgroup（v1 / v2）识别 Docker Container ID，不再满屏都是 `root`。
- **内置实验室常见异常检测**：自动高亮**同卡多人抢显存（OOM 风险）**、**疑似闲置占卡**（显存占用 ≥ 30% 但利用率 ≤ 2% 持续 ≥ 5 分钟）、**GPU 过热**（≥ 80°C / ≥ 85°C）、各挂载点磁盘水位（75% / 90%）、系统内存吃紧与 CPU 持续满载。
- **多语言界面（English / 繁體中文 / 简体中文）**：自动识别浏览器语言，右上角免刷新实时切换（`localStorage` 记忆）并支持 `?lang=` 参数；语言包以独立 JSON 存放于 `static/i18n/`，便于扩展其他语种。
- **轻量且连接稳定**：单条合并 SSH 命令搭配 Keepalive 长连接低开销采集；支持 WebSocket 实时推送与 HTTP 轮询兜底、断线指数退避自动重连倒计时，并支持桌面／平板／手机响应式布局（RWD）。

## 工作原理

Server Monitor 只需部署在一台机器上，直接通过已有的 SSH 连接拉取各台目标服务器的系统信息：

```text
                     ┌─────────────────────┐
                     │   Server Monitor    │
                     │    Web Dashboard    │
                     └──────────┬──────────┘
                                │ SSH（长连接）
             ┌──────────────────┼──────────────────┐
             ▼                  ▼                  ▼
      GPU Server 01      GPU Server 02      GPU Server 03
      CPU / RAM / Disk   CPU / RAM / Disk   CPU / RAM / Disk
      GPU / Users / PID  GPU / Users / PID  GPU / Users / PID
```

**被监控服务器仅需满足：**
- 可正常连接的 SSH 服务
- 常见 Linux 基础命令（`free`、`df`、`ps`、`/proc/stat`）
- 如需监控 NVIDIA GPU，可正常运行 `nvidia-smi` *（无 GPU 的服务器仍可正常监控 CPU、内存与磁盘）*

---

## 快速开始（Docker Compose）

### 1. 克隆仓库并复制配置模板

```bash
git clone https://github.com/tana0101/server-monitor.git
cd server-monitor
cp servers.example.json servers.json
```

> 提示：[servers.example.json](servers.example.json) 中已内置三种完整模板（**SSH 密钥认证**、**密码认证**、**监控宿主机本机**），可直接参考修改。

### 2. 生成并配置 SSH 密钥（推荐，照抄即可）

在项目根目录**直接复制运行**以下两条命令，生成一对专用的 SSH 密钥（`./monitor_key` 与 `./monitor_key.pub`）。密钥仅保存在当前项目目录下，**不会覆盖或影响你本机原有的 `~/.ssh/` 配置**：

```bash
ssh-keygen -t ed25519 -f ./monitor_key -N ""
chmod 600 monitor_key
```

接着将公钥复制到每一台**需要监控的远程服务器**（把 `<...>` 替换为对应服务器的实际信息）：

```bash
ssh-copy-id -i ./monitor_key.pub -p <SSH_PORT> <USERNAME>@<SERVER_IP>
```

- `<SSH_PORT>`：目标服务器的 SSH 端口（一般默认为 `22`，如实验室修改过端口请填写实际端口）
- `<USERNAME>`：该服务器上的 Linux 登录账号（例如 `student`）
- `<SERVER_IP>`：目标服务器的 IP 地址或域名（例如 `192.168.1.101`）

> 运行时会提示输入一次该服务器的登录密码；如果有多台服务器，对每台各执行一次 `ssh-copy-id` 即可。完成后可执行 `ssh -i ./monitor_key -p <SSH_PORT> <USERNAME>@<SERVER_IP>` 验证是否已支持免密登录。

### 3. 编辑 `servers.json`

将 `servers.json` 修改为你要监控的服务器列表：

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

| 字段 | 说明 | 示例 |
|---|---|---|
| `name` | 仪表盘上显示的主机名称（可自由命名） | `"GPU-Server-01"` |
| `host` | **被监控目标服务器**的 IP 地址或域名 | `"192.168.1.101"` |
| `port` | **被监控目标服务器**的 SSH 端口（默认 `22`） | `22` |
| `username` | 登录该目标服务器所使用的 Linux 账号 | `"student"` |
| `private_key` | SSH 私钥路径（Docker 请填 `"/app/monitor_key"`；Python venv 请填 `"./monitor_key"`） | `"/app/monitor_key"` |
| `password` | *（可选，与 `private_key` 二选一）* 该账号的 SSH 登录密码 | `"your_password"` |

> **如果想先用密码快速体验（跳过第 2 步）**：将 `servers.json` 中的 `"private_key"` 改为 `"password": "你的密码"`，并记得先把 `docker-compose.yml` 中的 `- ./monitor_key:/app/monitor_key:ro` 一行注释掉（否则本地缺少该文件时，Docker 会自动创建一个空的 `monitor_key/` 目录）。
>
> 请勿将 `servers.json` 或 `monitor_key` 提交到 Git 仓库。

### 4. 启动服务

```bash
docker compose up -d --build
```

在运行 Docker 的主机打开浏览器访问 **`http://127.0.0.1:5000`** 即可使用。

> `docker-compose.yml` 默认仅绑定 `127.0.0.1:5000`，不会直接向外网暴露端口。如需从其他电脑访问，请展开下方的 SSH 隧道或 Nginx 反向代理指南。

---

## 进阶配置与部署指南

<details>
<summary><strong>使用 Python venv 本地运行（Linux / macOS / Windows）</strong></summary>

适合本地开发、调试或直接修改代码时使用。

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

启动后访问 `http://127.0.0.1:5000`。

</details>

<details>
<summary><strong>监控 Docker 宿主机 &amp; 常用 Docker 命令</strong></summary>

### 监控 Docker 宿主机本机

`docker-compose.yml` 已配置 `host.docker.internal:host-gateway`。如需同时监控运行 Docker 的宿主机本身，可在 `servers.json` 中添加：

```json
{
  "name": "Host-Local",
  "host": "host.docker.internal",
  "port": 22,
  "username": "localuser",
  "private_key": "/app/monitor_key"
}
```

请确保宿主机已开启 SSH 服务，且该账号可通过配置的密钥或密码正常登录。

### 常用 Docker 命令

```bash
docker compose up -d --build   # 启动或重新构建镜像
docker compose logs -f         # 实时查看运行日志
docker compose restart         # 修改 servers.json 后重启生效
docker compose down            # 停止并移除容器
```

</details>

<details>
<summary><strong>远程访问：SSH 隧道（个人使用最简单）</strong></summary>

如果只需自己从本地电脑查看仪表盘，无需开放 `5000` 端口或配置 Nginx。在你自己的电脑上执行：

```bash
ssh -L 5000:127.0.0.1:5000 -p <SSH_PORT> <USER>@<SERVER_IP>
```

随后在本地浏览器打开 `http://127.0.0.1:5000` 即可。

</details>

<details>
<summary><strong>生产环境部署：Nginx 反向代理 + Basic Auth + UFW 防火墙</strong></summary>

如需提供给实验室或团队多人长期远程访问，建议保持 Docker 仅监听 `127.0.0.1:5000`，由 Nginx 作为外部入口。

### 1. 安装 Nginx 与 Basic Auth 工具（Ubuntu / Debian）

```bash
sudo apt update
sudo apt install -y nginx apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd monitor_user
```

### 2. 配置 Nginx（支持 WebSocket）

新建 `/etc/nginx/sites-available/server-monitor`：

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

启用站点配置：

```bash
sudo ln -s /etc/nginx/sites-available/server-monitor /etc/nginx/sites-enabled/server-monitor
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

完成后可通过 `http://<SERVER_IP>` 访问。

> 如果服务会暴露到公网，强烈建议配置 **HTTPS/TLS**（如 Let's Encrypt / Certbot），因为 Basic Auth 不会加密明文 HTTP 流量。

### 3. 配置 UFW 防火墙（可选）

> **警告：** 开启防火墙前请先确认实际 SSH 端口，并保留当前 SSH 会话，待新终端测试连接成功后再关闭原连接。

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp    # 若修改过 SSH 端口，请替换为实际端口
sudo ufw allow 80/tcp
# sudo ufw allow 443/tcp # 若已启用 HTTPS 请取消注释
sudo ufw enable
sudo ufw status verbose
```

</details>

<details>
<summary><strong>故障排查（Troubleshooting）与项目结构</strong></summary>

### 常见问题排查

- **主机显示离线（Offline）**：先在监控主机上手动测试 SSH 是否能连上目标服务器：
  ```bash
  ssh -i ./monitor_key -p <PORT> <USER>@<SERVER_IP>
  ```
- **未显示 GPU 信息**：登录目标服务器确认 `nvidia-smi` 可正常输出。
- **Docker 启动后无法打开网页**：运行 `docker compose ps` 与 `docker compose logs -f` 检查日志，并确认本地访问的是 `http://127.0.0.1:5000`。
- **其他电脑无法直连 5000 端口**：这是默认安全行为（仅绑定 `127.0.0.1:5000`），请通过 SSH 隧道或 Nginx 反向代理访问。
- **跨网段 / VPN / 防火墙**：请确保监控主机能够访问每台目标服务器的 SSH 端口。

### 项目结构

```text
server-monitor/
├── app.py                  # Flask + Socket.IO 后端与 SSH 轮询采集
├── templates/
│   └── index.html          # 轻量原生 HTML/CSS/Chart.js 仪表盘
├── static/
│   └── i18n/               # 独立 JSON 语言包（en、zh-TW、zh-CN）
├── servers.example.json    # 服务器配置模板
├── requirements.txt        # 锁定版本的 Python 依赖
├── Dockerfile
├── docker-compose.yml
├── docs/
│   └── assets/             # 三语演示 GIF 与功能特写图（en、zh-TW、zh-CN）
├── README.md
├── README.zh-TW.md
└── README.zh-CN.md
```

运行时在本地生成的敏感文件（已由 `.gitignore` 忽略）：`servers.json`、`monitor_key`、`monitor_key.pub`。

</details>

---

## 安全建议

- 切勿将 `servers.json`、`monitor_key*` 或 `.env` 提交到公开 Git 仓库。
- 生产环境优先使用 SSH 密钥（`chmod 600 monitor_key`）并搭配最小权限监控账号，避免明文保存密码。
- 请勿直接将 `5000` 端口暴露到公网；对外访问请使用 SSH 隧道或 Nginx + 身份认证 + HTTPS/TLS。

## 开源协议

本项目基于 MIT License 开源，详见 [LICENSE](LICENSE)。
