import signal
import subprocess
import sys
import threading
from pathlib import Path


ROOT = Path(__file__).resolve().parent
stop_requested = threading.Event()


def main() -> int:
    signal.signal(signal.SIGTERM, lambda *_: stop_requested.set())
    processes = []

    try:
        for script in ("server.py", "server-mcp.py"):
            processes.append(
                subprocess.Popen([sys.executable, str(ROOT / script)], cwd=ROOT)
            )

        while not stop_requested.wait(0.5):
            for process in processes:
                return_code = process.poll()
                if return_code is not None:
                    return return_code if return_code != 0 else 1
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
