import socket
import subprocess
import threading
import time
import webbrowser
import uvicorn


def get_lan_ip() -> str:
    """Get the machine's LAN IP address."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def free_port(port: int = 6868) -> None:
    """Tự động giải phóng cổng mạng nếu có tiến trình ngầm cũ chiếm giữ."""
    try:
        result = subprocess.run(
            f"netstat -ano | findstr :{port}",
            shell=True,
            capture_output=True,
            text=True,
        )
        for line in result.stdout.strip().splitlines():
            if "LISTENING" in line:
                parts = line.split()
                if len(parts) >= 5:
                    pid = parts[-1]
                    subprocess.run(f"taskkill /f /pid {pid}", shell=True, capture_output=True)
    except Exception:
        pass


def open_browser() -> None:
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:6868")


if __name__ == "__main__":
    free_port(6868)
    lan_ip = get_lan_ip()
    print(f"\n  🎵 Perry's Music Player")
    print(f"  ├─ Local:   http://127.0.0.1:6868")
    print(f"  └─ Network: http://{lan_ip}:6868\n")
    threading.Thread(target=open_browser, daemon=True).start()
    try:
        uvicorn.run("app:app", host="0.0.0.0", port=6868, reload=True)
    finally:
        free_port(6868)
