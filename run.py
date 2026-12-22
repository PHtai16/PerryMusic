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
    """Frees the specified TCP port by terminating any listening process safely."""
    if not isinstance(port, int) or not (1 <= port <= 65535):
        raise ValueError(f"Cổng mạng không hợp lệ: {port}")

    target_suffix = f":{port}"
    try:
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(target_suffix):
                pid = parts[4]
                if pid.isdigit() and int(pid) > 0:
                    subprocess.run(
                        ["taskkill", "/f", "/pid", pid],
                        capture_output=True,
                        check=False,
                    )
    except OSError:
        return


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
        uvicorn.run("app:app", host="0.0.0.0", port=6868, reload=True, ws="websockets")
    finally:
        free_port(6868)
