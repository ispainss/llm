"""Install missing project dependencies and run the API and Vue app on Windows."""

from __future__ import annotations

import os
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VITE_SCRIPT = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
VENV_PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"
ENV_FILE = ROOT / ".env"
ENV_TEMPLATE = ROOT / ".env.example"
PROJECT_ENV_KEYS = frozenset({
    "DATABASE_URL",
    "MYSQL_HOST", "MYSQL_PORT", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD",
    "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL",
})


def backend_environment() -> dict[str, str]:
    # Uvicorn's dotenv loader preserves inherited values by default.
    # Let the current .env provide backend settings, including deliberately absent keys.
    return {key: value for key, value in os.environ.items() if key.upper() not in PROJECT_ENV_KEYS}


def run(command: list[str], cwd: Path) -> None:
    print("\n> " + subprocess.list2cmdline(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def port_is_open(port: int) -> bool:
    with socket.socket() as connection:
        connection.settimeout(0.4)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def project_api_is_running() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/openapi.json", timeout=2) as response:
            payload = json.loads(response.read())
            return response.status == 200 and payload.get("info", {}).get("title") == "校园报修归并与工单生成系统"
    except (OSError, urllib.error.URLError):
        return False


def project_frontend_is_running() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:5173/", timeout=2) as response:
            content = response.read().decode("utf-8", errors="replace")
            return response.status == 200 and "校园报修工作台" in content and 'id="app"' in content
    except (OSError, urllib.error.URLError):
        return False


def listener_action(port_open: bool, belongs_to_project: bool) -> str:
    if not port_open:
        return "start"
    return "restart" if belongs_to_project else "abort"


def inspect_listeners() -> list[dict]:
    script = (
        "$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); "
        "$rows = Get-NetTCPConnection -State Listen -LocalPort 8000,5173 "
        "-ErrorAction SilentlyContinue | ForEach-Object { "
        "$p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.OwningProcess); "
        "[pscustomobject]@{Port=$_.LocalPort;ProcessId=$_.OwningProcess;CommandLine=$p.CommandLine} "
        "}; $rows | ConvertTo-Json -Compress"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    output = (result.stdout or "").strip()
    if not output:
        return []
    rows = json.loads(output)
    return rows if isinstance(rows, list) else [rows]


def restart_project_listeners() -> bool:
    listeners = inspect_listeners()
    if not listeners:
        return True
    frontend_script = str(VITE_SCRIPT.resolve()).lower()
    owned_pids: set[int] = set()
    foreign_ports: set[int] = set()
    for listener in listeners:
        port = int(listener["Port"])
        command_line = (listener.get("CommandLine") or "").lower().replace("/", "\\")
        is_project = False
        if port == 8000 and "uvicorn app.main:app" in command_line:
            is_project = project_api_is_running()
        elif port == 5173 and frontend_script in command_line:
            is_project = project_frontend_is_running()
        action = listener_action(port_open=True, belongs_to_project=is_project)
        if action == "restart":
            owned_pids.add(int(listener["ProcessId"]))
        else:
            foreign_ports.add(port)

    if foreign_ports:
        print(
            f"端口 {', '.join(map(str, sorted(foreign_ports)))} 被非本项目进程占用；"
            "为避免误关其他程序，未停止任何进程。请释放这些端口后重试。",
            flush=True,
        )
        return False

    for pid in sorted(owned_pids):
        print(f"正在重启本项目旧服务进程 PID={pid}……", flush=True)
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if not port_is_open(8000) and not port_is_open(5173):
            return True
        time.sleep(0.25)
    print("停止旧服务超时；请检查端口 8000 和 5173 后重试。", flush=True)
    return False


def prepare_environment() -> None:
    if ENV_FILE.exists():
        return
    shutil.copyfile(ENV_TEMPLATE, ENV_FILE)
    print(
        "已创建项目根目录 .env。请填写 MYSQL_PASSWORD；如需外部模型再填写 OPENAI_API_KEY，"
        "保存后回到此窗口按 Enter 继续。",
        flush=True,
    )
    input()

    values: dict[str, str] = {}
    for raw_line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    if not values.get("MYSQL_PASSWORD") or values["MYSQL_PASSWORD"].startswith("在这里填写"):
        raise RuntimeError("请先在 .env 中填写 MYSQL_PASSWORD。")


def stop_processes(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        if process.poll() is None:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
    for process in processes:
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def main() -> int:
    if os.name != "nt":
        print("此一键启动脚本面向 Windows / PyCharm。", flush=True)
        return 1

    node = shutil.which("node")
    npm = shutil.which("npm")
    if node is None or npm is None:
        print("未找到 Node.js/npm。请安装 Node.js 20+，重启 PyCharm 后再运行。", flush=True)
        return 1
    if not restart_project_listeners():
        return 1

    try:
        prepare_environment()

        if not VENV_PYTHON.exists():
            run([sys.executable, "-m", "venv", str(BACKEND / ".venv")], ROOT)
        run([str(VENV_PYTHON), "-m", "pip", "install", "-r", "requirements.txt"], BACKEND)

        npm_command = [npm, "ci"]
        if os.name == "nt" and Path(npm).suffix.lower() in {".cmd", ".bat"}:
            npm_command = ["cmd", "/c", npm, "ci"]
        if not VITE_SCRIPT.is_file():
            run(npm_command, FRONTEND)
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"启动准备失败：{error}", flush=True)
        return 1

    backend_command = [
        str(VENV_PYTHON), "-m", "uvicorn", "app.main:app", "--reload",
        "--env-file", str(ENV_FILE), "--host", "127.0.0.1", "--port", "8000",
    ]
    frontend_command = [node, str(VITE_SCRIPT.resolve()), "--host", "127.0.0.1", "--port", "5173", "--strictPort"]

    processes: list[subprocess.Popen] = []
    try:
        print("\n使用当前项目文件和 .env 启动前后端……", flush=True)
        processes.append(subprocess.Popen(backend_command, cwd=BACKEND, env=backend_environment()))
        processes.append(subprocess.Popen(frontend_command, cwd=FRONTEND))

        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if any(process.poll() is not None for process in processes):
                raise RuntimeError("后端或前端启动失败，请查看上方日志。")
            if port_is_open(8000) and port_is_open(5173):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("等待服务启动超时，请查看上方日志。")

        print("\n项目已启动：", flush=True)
        print("前端：http://127.0.0.1:5173", flush=True)
        print("API 文档：http://127.0.0.1:8000/docs", flush=True)
        print("按 Enter 停止前后端服务。", flush=True)
        webbrowser.open("http://127.0.0.1:5173")
        input()
    except (OSError, RuntimeError, KeyboardInterrupt) as error:
        if not isinstance(error, KeyboardInterrupt):
            print(f"\n启动失败：{error}", flush=True)
    finally:
        stop_processes(processes)
        print("项目服务已停止。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
