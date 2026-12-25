# app.py
import eventlet
eventlet.monkey_patch()

import json
import re
import shlex
import threading
import time
import traceback
from collections import deque
from datetime import datetime, timezone

import paramiko
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO

# --- CONFIG ---
SERVERS_FILE = "servers.json"
POLL_INTERVAL = 5  # seconds
SSH_TIMEOUT = 10  # seconds (connect & command read timeout)
SSH_KEEPALIVE_INTERVAL = 30  # seconds
RECONNECT_MAX_BACKOFF = 30  # seconds (exponential backoff cap when offline)
HISTORY_LEN = 120  # keep last N datapoints per server (matches frontend)
USER_FULLNAME_CACHE_TTL = 3600  # seconds (per-server fullname cache TTL)

SEC_STAT = "__SM_STAT__"
SEC_FREE = "__SM_FREE__"
SEC_DF = "__SM_DF__"
SEC_GPU = "__SM_GPU__"
SEC_PROCS = "__SM_PROCS__"
SEC_PS = "__SM_PS__"
SEC_CGROUP = "__SM_CGROUP__"
_SECTION_MARKERS = {SEC_STAT, SEC_FREE, SEC_DF, SEC_GPU, SEC_PROCS, SEC_PS, SEC_CGROUP}

_POLL_SCRIPT = (
    f"echo {SEC_STAT}; head -n1 /proc/stat; "
    f"echo {SEC_FREE}; free -m; "
    f"echo {SEC_DF}; df -P -B1 -x tmpfs -x devtmpfs -x squashfs -x efivarfs -x overlay; "
    f"echo {SEC_GPU}; "
    "if command -v nvidia-smi >/dev/null 2>&1; then "
    "nvidia-smi --query-gpu=uuid,name,utilization.gpu,memory.total,memory.used,power.draw,power.limit,temperature.gpu --format=csv,noheader,nounits; "
    f"echo {SEC_PROCS}; "
    "PROCS=$(nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_memory --format=csv,noheader,nounits 2>/dev/null || true); "
    'printf "%s\\n" "$PROCS"; '
    'if [ -n "$PROCS" ]; then '
    f"echo {SEC_PS}; ps -eo pid=,user:64=,etime=; "
    f"echo {SEC_CGROUP}; "
    "printf \"%s\\n\" \"$PROCS\" | awk -F, '{gsub(/^[ \\t]+|[ \\t]+$/, \"\", $2); if ($2 ~ /^[0-9]+$/) print $2}' | sort -u | while read -r PID; do "
    'if [ -r "/proc/$PID/cgroup" ]; then printf "%s %s\\n" "$PID" "$(tr \'\\n\' \' \' < "/proc/$PID/cgroup" 2>/dev/null || true)"; fi; '
    "done; "
    "fi; "
    "fi"
)
# 透過 sh -c 執行以確保帳號預設 shell 非 POSIX 時（如 fish/csh）仍可正常運作
POLL_COMMAND = "sh -c " + shlex.quote(_POLL_SCRIPT)

# --- Global store ---
# metrics_store[server_name] = {
#   "last_update": ts,
#   "cpu_load": 0.12,
#   "mem_total_mb": 16000, "mem_used_mb": 8200,
#   "disks": [...], "disk_total_bytes": int, "disk_used_bytes": int, "disk_used_pct": float,
#   "gpus": [{"name": "...","util": 50.0,"mem_total": 24576,"mem_used": 1234}, ...],
#   "history": {"gpus": [deque([...]), deque([...]), ...]}  # per-GPU util history
# }
metrics_store = {}
server_order = {}  # {server_name: index in servers.json}

app = Flask(__name__)
if hasattr(app, "json"):
    app.json.sort_keys = False
else:
    app.config["JSON_SORT_KEYS"] = False
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="eventlet",
    ping_interval=15,   # 每 15s 發送心跳
    ping_timeout=30     # 30s 沒回應就斷線重連
)


# --- SSH helpers ---
def ssh_run_command(client: paramiko.SSHClient, cmd: str, timeout=SSH_TIMEOUT):
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    channel = stdout.channel
    try:
        # 避免遠端指令卡死（如 NFS/GPU hang）時 stdout.read() 永久阻塞
        channel.settimeout(timeout)
        out = stdout.read().decode("utf-8", errors="ignore")
        err = stderr.read().decode("utf-8", errors="ignore")
        return out, err
    finally:
        for stream in (stdin, stdout, stderr):
            try:
                stream.close()
            except Exception:
                pass
        try:
            channel.close()
        except Exception:
            pass


def is_ssh_connected(client) -> bool:
    if client is None:
        return False
    transport = client.get_transport()
    return transport is not None and transport.is_active()


def close_ssh_client(client):
    if client is None:
        return
    try:
        client.close()
    except Exception:
        pass


def connect_ssh(server_info):
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    
    port = server_info.get("port", 22)
    username = server_info["username"]
    connect_kwargs = {
        "hostname": server_info["host"],
        "port": port,
        "username": username,
        "timeout": SSH_TIMEOUT,
        "banner_timeout": SSH_TIMEOUT,
        "auth_timeout": SSH_TIMEOUT,
    }
    if "private_key" in server_info:
        connect_kwargs["key_filename"] = server_info["private_key"]
    else:
        connect_kwargs["password"] = server_info.get("password")

    try:
        client.connect(**connect_kwargs)
        transport = client.get_transport()
        if transport is not None:
            transport.set_keepalive(SSH_KEEPALIVE_INTERVAL)
        return client
    except Exception:
        close_ssh_client(client)
        raise


def parse_poll_output(out: str) -> dict:
    """將合併指令的輸出依區段標記拆成 dict。"""
    sections = {}
    current = None
    buf = []
    for line in out.splitlines():
        stripped = line.strip()
        if stripped in _SECTION_MARKERS:
            if current is not None:
                sections[current] = "\n".join(buf)
            current = stripped
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf)
    return sections


# --- Parsers ---
def _read_cpu_idle_total_line(line: str):
    """
    解析 /proc/stat 第一行：'cpu  user nice system idle iowait irq softirq steal guest guest_nice'
    回傳 (idle_all, total)；idle_all = idle + iowait；total = 全部欄位加總（含 steal 等）
    """
    parts = line.strip().split()
    if not parts or parts[0] != "cpu":
        return None, None
    nums = []
    for x in parts[1:]:
        try:
            nums.append(int(x))
        except Exception:
            nums.append(0)
    # 安全取值
    idle   = nums[3] if len(nums) > 3 else 0
    iowait = nums[4] if len(nums) > 4 else 0
    idle_all = idle + iowait
    total = sum(nums)
    return idle_all, total

def calc_cpu_usage_percent(stat_out: str, prev_cpu):
    """
    由前後兩次 /proc/stat 第一行的差值計算 CPU 使用率百分比。
    回傳 (usage_pct_or_None, curr_cpu_or_None)。
    """
    first_line = stat_out.splitlines()[0] if stat_out and stat_out.strip() else ""
    idle2, total2 = _read_cpu_idle_total_line(first_line)
    if idle2 is None or total2 is None:
        return None, None
    curr_cpu = (idle2, total2)
    if prev_cpu is None:
        return None, curr_cpu
    idle1, total1 = prev_cpu
    totald = total2 - total1
    idled = idle2 - idle1
    if totald <= 0 or idled < 0:
        # 計數器重置或主機重開機時，重新建立基準值
        return None, curr_cpu
    usage = (1.0 - (idled / totald)) * 100.0
    usage = max(0.0, min(100.0, usage))
    return round(usage, 2), curr_cpu

def parse_free(out):
    try:
        for line in out.splitlines():
            if line.lower().startswith("mem:") or line.lower().startswith("mem "):
                toks = line.split()
                total = int(toks[1])
                used = int(toks[2])
                return total, used
    except Exception:
        pass
    return None, None


IGNORED_FS_EXACT = {"tmpfs", "devtmpfs", "squashfs", "efivarfs", "overlay"}
IGNORED_MOUNT_EXACT = {"/boot", "/boot/efi"}
IGNORED_MOUNT_PREFIXES = ("/boot/", "/snap/", "/sys/", "/proc/", "/dev/", "/run/")


def _is_ignored_disk(filesystem: str, mount: str) -> bool:
    fs_lower = filesystem.lower()
    if fs_lower in IGNORED_FS_EXACT or fs_lower.startswith("/dev/loop"):
        return True
    if mount in IGNORED_MOUNT_EXACT or mount.startswith(IGNORED_MOUNT_PREFIXES):
        return True
    return False


def _disk_sort_key(disk):
    mount = disk["mount"]
    if mount == "/":
        return (0, mount)
    if mount == "/home":
        return (1, mount)
    return (2, mount)


def parse_df_bytes(out):
    """
    Parse `df -P -B1 -x tmpfs -x devtmpfs -x squashfs -x efivarfs -x overlay` (bytes).
    Returns (disks, total_bytes, used_bytes).
    """
    disks = []
    seen_mounts = set()
    lines = out.strip().splitlines()
    if not lines:
        return disks, 0, 0

    for line in lines[1:]:
        toks = line.split()
        if len(toks) < 6:
            continue

        filesystem = toks[0]
        size = toks[1]
        used = toks[2]
        avail = toks[3]
        percent = toks[4]
        mount = " ".join(toks[5:])  # mount point 可能包含空白

        if _is_ignored_disk(filesystem, mount) or mount in seen_mounts:
            continue

        try:
            size_i = int(size)
            used_i = int(used)
            avail_i = int(avail)
        except Exception:
            # 有些奇怪行無法轉數字，略過
            continue

        if size_i <= 0:
            continue

        # 優先採用 df 原生百分比（反映 ext4 reserved 空間後的實際可用率）
        raw_pct = percent.rstrip("%").strip()
        use_pct = None
        try:
            use_pct = float(raw_pct)
        except ValueError:
            usable_total = used_i + avail_i
            if usable_total > 0:
                use_pct = round(used_i / usable_total * 100.0, 1)
            else:
                use_pct = 0.0
        pct_str = percent if percent.endswith("%") else f"{use_pct:.0f}%"

        seen_mounts.add(mount)
        disks.append({
            "filesystem": filesystem,
            "size_bytes": size_i,
            "used_bytes": used_i,
            "avail_bytes": avail_i,
            "size_h": human_bytes(size_i),
            "used_h": human_bytes(used_i),
            "avail_h": human_bytes(avail_i),
            "percent": pct_str,
            "use_pct": use_pct,
            "mount": mount
        })

    disks.sort(key=_disk_sort_key)
    total = sum(d["size_bytes"] for d in disks)
    used = sum(d["used_bytes"] for d in disks)
    return disks, total, used


def parse_nvidia_smi(out):
    # CSV 欄位：uuid,name,utilization.gpu,memory.total,memory.used,power.draw,power.limit,temperature.gpu (no units)
    gpus = []
    if not out:
        return gpus

    def to_float_safe(x):
        x = (x or "").strip()
        if x.upper() == "N/A" or x == "":
            return None
        try:
            return float(x)
        except Exception:
            return None

    for l in out.splitlines():
        parts = [p.strip() for p in l.split(",")]
        if len(parts) < 5:
            continue
        # 兼容舊版：可能只有前 5 或 7 欄
        uuid = parts[0]
        name = parts[1]
        util = to_float_safe(parts[2])
        memt = to_float_safe(parts[3])
        memu = to_float_safe(parts[4])
        pdraw = to_float_safe(parts[5]) if len(parts) > 5 else None
        plimit = to_float_safe(parts[6]) if len(parts) > 6 else None
        temp_c = to_float_safe(parts[7]) if len(parts) > 7 else None

        # 過濾混入 stdout 的警告或非 GPU 資料行
        if not uuid.startswith(("GPU-", "MIG-")) and memt is None:
            continue

        gpus.append({
            "uuid": uuid,
            "name": name,
            "util": util,           # %
            "mem_total": memt,      # MB
            "mem_used": memu,       # MB
            "power_draw": pdraw,    # W
            "power_limit": plimit,  # W
            "temp_c": temp_c        # °C
        })
    return gpus


def parse_nvidia_procs(out):
    """
    Parse: nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_memory --format=csv,noheader,nounits
    Return: list of {gpu_uuid, pid(int), proc(str), mem_used(float)}
    """
    rows = []
    if not out:
        return rows
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 4:
            gpu_uuid, pid, pname, used_mem = parts[:4]
            try:
                pid = int(pid)
                used_mem = float(used_mem)
            except Exception:
                continue
            rows.append({
                "gpu_uuid": gpu_uuid,
                "pid": pid,
                "proc": pname,
                "mem_used": used_mem
            })
    return rows

_DOCKER_CGROUP_RE = re.compile(r"(?:/docker/|docker-)([0-9a-f]{12,64})(?:\.scope|/|$|\s)")


def parse_cgroup_containers(out: str) -> dict:
    """
    解析 __SM_CGROUP__ 區段，回傳 {pid(int): short_container_id(12碼)}。
    支援 cgroup v1 (/docker/<id>) 與 cgroup v2 (docker-<id>.scope)。
    """
    pid2cid = {}
    if not out:
        return pid2cid
    for line in out.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) < 2:
            continue
        try:
            pid_val = int(parts[0])
        except ValueError:
            continue
        m = _DOCKER_CGROUP_RE.search(parts[1])
        if m:
            pid2cid[pid_val] = m.group(1)[:12]
    return pid2cid


def human_bytes(n):
    # 除以 1024 使用 IEC 二進位單位（KiB/MiB/GiB/TiB）
    if n is None:
        return "-"
    val = float(n)
    for unit in ["B", "KiB", "MiB", "GiB", "TiB", "PiB"]:
        if abs(val) < 1024.0:
            return f"{int(val)} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} EiB"


# --- Poll loop ---
def ensure_gpu_history(name, gpu_count):
    hist = metrics_store[name].setdefault("history", {})
    # create a deque per GPU
    ghist = hist.setdefault("gpus", [])
    # extend or shrink to match gpu_count
    while len(ghist) < gpu_count:
        ghist.append(deque(maxlen=HISTORY_LEN))
    while len(ghist) > gpu_count:
        ghist.pop()

user_fullname_cache = {}  # {(server_name, username): (fullname, expires_at)}

def get_fullname_for_user(client, server_name, username):
    now = time.monotonic()
    key = (server_name, username)
    cached = user_fullname_cache.get(key)
    if cached is not None:
        fullname, expires_at = cached
        if now < expires_at:
            return fullname

    safe_user = shlex.quote(username)
    out, _ = ssh_run_command(client, f"getent passwd {safe_user} | cut -d: -f5")
    first_line = out.splitlines()[0] if out and out.strip() else ""
    # GECOS 欄位以 ',' 分隔（如 "Name,,,"），僅取第一段
    fullname = first_line.split(",", 1)[0].strip()
    user_fullname_cache[key] = (fullname, now + USER_FULLNAME_CACHE_TTL)
    return fullname

def _build_retry_state(retry_in_sec):
    next_retry_at = datetime.fromtimestamp(
        time.time() + retry_in_sec,
        tz=timezone.utc
    ).isoformat().replace("+00:00", "Z")
    return next_retry_at


def poll_server_loop(server_info):
    name = server_info.get("name") or server_info["host"]
    metrics_store.setdefault(name, {})
    client = None
    prev_cpu = None
    backoff = POLL_INTERVAL
    retry_count = 0

    def emit_offline(err_msg, retry_in_sec=None, next_retry_at=None, reconnecting=False):
        metrics_store[name]["online"] = False
        metrics_store[name]["reconnecting"] = reconnecting
        metrics_store[name]["last_error"] = err_msg
        metrics_store[name]["retry_count"] = retry_count
        metrics_store[name]["retry_in_sec"] = retry_in_sec
        metrics_store[name]["next_retry_at"] = next_retry_at

        socketio.emit("server_update", {
            "name": name,
            "order": server_order.get(name),
            "online": False,
            "reconnecting": reconnecting,
            "error": err_msg,
            "retry_count": retry_count,
            "retry_in_sec": retry_in_sec,
            "next_retry_at": next_retry_at,
            "metrics": None
        })

    while True:
        loop_start = time.monotonic()

        if not is_ssh_connected(client):
            close_ssh_client(client)
            client = None
            prev_cpu = None
            if retry_count > 0:
                emit_offline(
                    metrics_store[name].get("last_error"),
                    retry_in_sec=0,
                    next_retry_at=None,
                    reconnecting=True,
                )
            try:
                client = connect_ssh(server_info)
            except Exception as e:
                retry_count += 1
                err_msg = f"SSH connect error: {e}"
                next_retry_at = _build_retry_state(backoff)
                emit_offline(
                    err_msg,
                    retry_in_sec=backoff,
                    next_retry_at=next_retry_at,
                    reconnecting=False,
                )
                time.sleep(backoff)
                backoff = min(backoff * 2, RECONNECT_MAX_BACKOFF)
                continue

        try:
            # 單一遠端指令一次取得 /proc/stat、free、df、GPU 與必要的 ps
            out_all, err_all = ssh_run_command(client, POLL_COMMAND, timeout=SSH_TIMEOUT)
            sections = parse_poll_output(out_all)
            if not (SEC_STAT in sections and SEC_FREE in sections and SEC_DF in sections):
                raise RuntimeError("incomplete poll output from remote host")

            # 跨次 poll 差值計算 CPU 使用率 (%)
            cpu_usage_pct, prev_cpu = calc_cpu_usage_percent(sections[SEC_STAT], prev_cpu)

            # Memory (MB)
            mem_total, mem_used = parse_free(sections[SEC_FREE])

            # Disks (bytes, filtered & sorted by mount)
            disks, disk_total_b, disk_used_b = parse_df_bytes(sections[SEC_DF])
            disk_avail_b = sum(d["avail_bytes"] for d in disks)
            disk_usable_b = disk_used_b + disk_avail_b
            disk_used_pct = round(disk_used_b / disk_usable_b * 100, 1) if disk_usable_b > 0 else None

            # GPUs（忽略非致命 stderr 警告，改以解析內容驗證）
            out_gpu = sections.get(SEC_GPU, "")
            gpus = parse_nvidia_smi(out_gpu) if out_gpu and out_gpu.strip() else []
            if gpus and err_all and err_all.strip():
                print(f"[{name}] nvidia-smi warning: {err_all.strip()}")

            for g in gpus:
                g["procs"] = []
                g["other_mem_mb"] = 0.0

            if gpus:
                procs = parse_nvidia_procs(sections.get(SEC_PROCS, ""))
                if procs:
                    out_ps = sections.get(SEC_PS, "")
                    pid2info = {}
                    for line in out_ps.splitlines():
                        toks = line.strip().split()
                        if len(toks) < 2:
                            continue
                        try:
                            pid_val = int(toks[0])
                        except Exception:
                            continue
                        user_val = toks[1]
                        etime_val = toks[2] if len(toks) >= 3 else ""
                        pid2info[pid_val] = (user_val, etime_val)

                    pid2cid = parse_cgroup_containers(sections.get(SEC_CGROUP, ""))

                    uuid2idx = {g.get("uuid"): i for i, g in enumerate(gpus)}
                    for r in procs:
                        idx = uuid2idx.get(r["gpu_uuid"])
                        if idx is None:
                            continue
                        user, etime = pid2info.get(r["pid"], ("?", ""))
                        fullname = get_fullname_for_user(client, name, user) if user not in ("?", "") else ""
                        r["user"] = user
                        r["fullname"] = fullname
                        r["etime"] = etime
                        r["container_id"] = pid2cid.get(r["pid"])
                        gpus[idx]["procs"].append(r)

                # 依顯存由大到小排序，並計算未列於 compute process 的差額顯存（如 Xorg/GUI 或驅動開銷）
                for g in gpus:
                    g["procs"].sort(key=lambda x: x["mem_used"], reverse=True)
                    compute_mem = sum(p.get("mem_used", 0.0) for p in g["procs"])
                    mem_used = g.get("mem_used")
                    g["other_mem_mb"] = round(max(0.0, mem_used - compute_mem), 1) if mem_used is not None else 0.0

            ts = datetime.utcnow().isoformat() + "Z"
            rec = {
                "last_update": ts,
                "cpu_usage_pct": cpu_usage_pct,
                "mem_total_mb": mem_total,
                "mem_used_mb": mem_used,
                "disks": disks,
                "disk_total_bytes": disk_total_b,
                "disk_used_bytes": disk_used_b,
                "disk_avail_bytes": disk_avail_b,
                "disk_used_pct": disk_used_pct,
                "disk_total_h": human_bytes(disk_total_b),
                "disk_used_h": human_bytes(disk_used_b),
                "disk_avail_h": human_bytes(disk_avail_b),
                "gpus": gpus
            }

            # update store
            retry_count = 0
            metrics_store[name]["online"] = True
            metrics_store[name]["reconnecting"] = False
            metrics_store[name]["last_error"] = None
            metrics_store[name]["retry_count"] = 0
            metrics_store[name]["retry_in_sec"] = None
            metrics_store[name]["next_retry_at"] = None
            metrics_store[name].update(rec)

            # history per GPU memory (MB)
            ensure_gpu_history(name, len(gpus))
            for idx, g in enumerate(gpus):
                metrics_store[name]["history"]["gpus"][idx].append({
                    "ts": ts,
                    "mem_used": g.get("mem_used", 0.0),   # MB
                    "mem_total": g.get("mem_total", 0.0)  # MB
                })

            # push realtime
            socketio.emit("server_update", {
                "name": name,
                "order": server_order.get(name),
                "online": True,
                "reconnecting": False,
                "error": None,
                "retry_count": 0,
                "retry_in_sec": None,
                "next_retry_at": None,
                "metrics": rec
            })

            backoff = POLL_INTERVAL
            elapsed = time.monotonic() - loop_start
            time.sleep(max(0.0, POLL_INTERVAL - elapsed))
        except Exception as e:
            # 採集或連線失敗：關閉長連線並重設 CPU 基準，下次迴圈重連並退避
            close_ssh_client(client)
            client = None
            prev_cpu = None
            retry_count += 1

            err_msg = f"poll error: {e}\n{traceback.format_exc()}"
            next_retry_at = _build_retry_state(backoff)
            emit_offline(
                err_msg,
                retry_in_sec=backoff,
                next_retry_at=next_retry_at,
                reconnecting=False,
            )
            time.sleep(backoff)
            backoff = min(backoff * 2, RECONNECT_MAX_BACKOFF)


# --- Routes ---
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/servers")
def api_servers():
    include_history = request.args.get("history", "1").lower() not in ("0", "false", "no")
    snapshot = {}
    ordered_names = list(server_order.keys()) + [k for k in metrics_store.keys() if k not in server_order]
    for idx, k in enumerate(ordered_names):
        if k not in metrics_store:
            continue
        v = metrics_store[k]
        is_online = v.get("online", False)
        last_error = v.get("last_error")
        entry = {
            "order": server_order.get(k, idx),
            "online": is_online,
            "reconnecting": bool(v.get("reconnecting", False)),
            "retry_count": v.get("retry_count", 0),
            "retry_in_sec": v.get("retry_in_sec"),
            "next_retry_at": v.get("next_retry_at"),
            "error": last_error,
            "last_error": last_error,
            "last_update": v.get("last_update"),
            "cpu_usage_pct": v.get("cpu_usage_pct"),
            "mem_total_mb": v.get("mem_total_mb"),
            "mem_used_mb": v.get("mem_used_mb"),
            "disks": v.get("disks"),
            "disk_total_bytes": v.get("disk_total_bytes"),
            "disk_used_bytes": v.get("disk_used_bytes"),
            "disk_avail_bytes": v.get("disk_avail_bytes"),
            "disk_used_pct": v.get("disk_used_pct"),
            "disk_total_h": v.get("disk_total_h"),
            "disk_used_h": v.get("disk_used_h"),
            "disk_avail_h": v.get("disk_avail_h"),
            "gpus": v.get("gpus"),
        }
        if include_history:
            history = v.get("history", {})
            gpu_hist = history.get("gpus", [])
            entry["history"] = {
                "gpus": [list(d) for d in gpu_hist]
            }
        snapshot[k] = entry
    return jsonify(snapshot)


def start_pollers():
    with open(SERVERS_FILE, "r") as f:
        servers = json.load(f)
    for idx, s in enumerate(servers):
        name = s.get("name") or s["host"]
        server_order.setdefault(name, idx)
        metrics_store.setdefault(name, {})
        t = threading.Thread(target=poll_server_loop, args=(s,), daemon=True)
        t.start()


if __name__ == "__main__":
    start_pollers()
    socketio.run(app, host="0.0.0.0", port=5000, use_reloader=False)
