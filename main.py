import os
import subprocess
import sys
import time
from pathlib import Path

from backend.app import app


ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_FILE = ROOT_DIR / "frontend.py"
BACKEND_HOST = os.getenv("BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = os.getenv("BACKEND_PORT", "8000")
FRONTEND_PORT = os.getenv("FRONTEND_PORT", "8501")

__all__ = ["app"]


def start_process(command: list[str], name: str) -> subprocess.Popen:
    return subprocess.Popen(command, cwd=ROOT_DIR)


def stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return

    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_all() -> int:
    backend_command = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.app:app",
        "--host",
        BACKEND_HOST,
        "--port",
        BACKEND_PORT,
    ]
    frontend_command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(FRONTEND_FILE),
        "--server.port",
        FRONTEND_PORT,
        "--server.headless",
        "true",
    ]

    print(f"Starting backend on http://{BACKEND_HOST}:{BACKEND_PORT}")
    backend_process = start_process(backend_command, "backend")
    time.sleep(1)

    print(f"Starting frontend on http://127.0.0.1:{FRONTEND_PORT}")
    frontend_process = start_process(frontend_command, "frontend")

    processes = [backend_process, frontend_process]

    try:
        while True:
            for process, name in zip(processes, ("backend", "frontend")):
                return_code = process.poll()
                if return_code is not None:
                    print(f"{name.capitalize()} exited with code {return_code}. Stopping the other service.")
                    return return_code
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping services...")
        return 0
    finally:
        for process in reversed(processes):
            stop_process(process)


if __name__ == "__main__":
    raise SystemExit(run_all())
