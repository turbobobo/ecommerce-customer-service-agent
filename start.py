"""统一启动入口：使用安装了项目依赖的 Python 运行此文件。"""
import socket
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler


class Application:
    def __init__(self):
        self.root = Path(__file__).resolve().parent
        self.processes = []

    @staticmethod
    def check_ports():
        for port in (8000, 8501):
            with socket.socket() as sock:
                try:
                    sock.bind(("127.0.0.1", port))
                except OSError as exc:
                    raise RuntimeError(f"端口 {port} 已被占用，请先关闭已有服务。") from exc

    def launch(self, *args):
        env = os.environ.copy()
        # 禁用首次运行的邮箱收集，避免界面启动前等待控制台输入。
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        env["STREAMLIT_SERVER_HEADLESS"] = "true"
        process = subprocess.Popen(
            [sys.executable, "-m", *args], cwd=self.root, env=env,
            stdin=subprocess.DEVNULL,
        )
        self.processes.append(process)
        return process

    def stop(self):
        for process in reversed(self.processes):
            if process.poll() is None:
                process.terminate()
        for process in self.processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def run(self):
        try:
            self.check_ports()
            if not (self.root / ".env").exists():
                (self.root / ".env").write_bytes((self.root / ".env.example").read_bytes())
                print("已生成 .env，请填写 DeepSeek API Key 后使用聊天功能。", flush=True)
            api = self.launch("uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
            opener = build_opener(ProxyHandler({}))  # 本机探测不经过系统代理
            last_error = "未收到健康检查响应"
            deadline = time.monotonic() + 60
            while True:
                if api.poll() is not None:
                    raise RuntimeError("后端启动失败，请查看上方错误并检查依赖和数据库配置。")
                try:
                    with opener.open("http://127.0.0.1:8000/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError as exc:
                    last_error = str(exc)
                if time.monotonic() > deadline:
                    raise RuntimeError(f"健康检查超时：http://127.0.0.1:8000/health；最后错误：{last_error}")
                time.sleep(0.3)
            self.launch("streamlit", "run", "ui.py", "--server.address=127.0.0.1", "--server.port=8501")
            print("聊天界面：http://localhost:8501\n接口文档：http://localhost:8000/docs\n按 Ctrl+C 停止全部服务。", flush=True)
            while True:
                if any(p.poll() is not None for p in self.processes):
                    raise RuntimeError("一个服务已退出，正在关闭其他服务。")
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n正在关闭服务…", flush=True)
        finally:
            self.stop()


if __name__ == "__main__":
    try:
        Application().run()
    except Exception as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        sys.exit(1)
