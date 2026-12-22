"""Security helpers for SSRF prevention, origin validation, and local access checks."""

from ipaddress import ip_address
import socket
from urllib.parse import urlsplit

MAX_URL_LENGTH: int = 2048
ALLOWED_URL_SCHEMES: frozenset[str] = frozenset({"http", "https"})
BLOCKED_HOSTNAMES: frozenset[str] = frozenset({
    "localhost",
    "localhost.localdomain",
    "metadata",
    "metadata.google.internal",
})
BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (
    ".localhost",
    ".local",
    ".internal",
    ".arpa",
)


def is_public_ip(ip_str: str) -> bool:
    """Checks whether an IP address string refers to a globally routable public host.

    Args:
        ip_str: IPv4 or IPv6 address literal.

    Returns:
        True when the address is globally routable, False for private or reserved ranges.
    """
    try:
        addr = ip_address(ip_str)
    except ValueError:
        return False

    if getattr(addr, "ipv4_mapped", None) is not None:
        addr = addr.ipv4_mapped

    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return False
    return addr.is_global


def validate_public_http_url(url: str, *, require_dns: bool = False) -> str:
    """Validates a user-supplied URL to block SSRF and unsafe schemes.

    Args:
        url: Candidate URL string from client input or redirect headers.
        require_dns: When True, DNS resolution failure also rejects the URL.

    Returns:
        Sanitized URL string stripped of surrounding whitespace.

    Raises:
        ValueError: If scheme, host, credentials, or resolved IP addresses are unsafe.
    """
    if not isinstance(url, str):
        raise ValueError("Liên kết không hợp lệ.")

    cleaned = url.strip()
    if not cleaned or len(cleaned) > MAX_URL_LENGTH:
        raise ValueError("Liên kết rỗng hoặc vượt quá độ dài cho phép.")

    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("Liên kết chứa ký tự điều khiển không hợp lệ.")

    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_URL_SCHEMES:
        raise ValueError("Chỉ chấp nhận liên kết HTTP hoặc HTTPS.")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Liên kết không được chứa thông tin xác thực.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("Liên kết thiếu tên miền hợp lệ.")

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(BLOCKED_HOST_SUFFIXES):
        raise ValueError("Không cho phép truy cập địa chỉ nội bộ.")

    try:
        ip_literal = ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if not is_public_ip(str(ip_literal)):
            raise ValueError("Không cho phép truy cập dải IP nội bộ hoặc đặc biệt.")
        return cleaned

    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        if require_dns:
            raise ValueError("Không thể phân giải tên miền đích.") from exc
        return cleaned

    resolved_ips = {info[4][0] for info in addr_infos if info[4]}
    if not resolved_ips and require_dns:
        raise ValueError("Không tìm thấy địa chỉ IP hợp lệ cho tên miền đích.")

    for resolved_ip in resolved_ips:
        if not is_public_ip(resolved_ip):
            raise ValueError("Tên miền đích trỏ về địa chỉ IP nội bộ bị chặn.")

    return cleaned


def is_local_client(client_host: str | None) -> bool:
    """Determines whether a request originated from the local loopback interface.

    Args:
        client_host: Remote client host string from FastAPI Request.

    Returns:
        True if client_host is a loopback address, False otherwise.
    """
    if not client_host:
        return False

    normalized = client_host.strip().lower()
    if normalized == "localhost":
        return True

    try:
        addr = ip_address(normalized)
    except ValueError:
        return False

    if getattr(addr, "ipv4_mapped", None) is not None:
        addr = addr.ipv4_mapped
    return addr.is_loopback


def is_remote_network_client(client_host: str | None) -> bool:
    """Determines whether a client host is a non-loopback network IP address.

    Args:
        client_host: Remote client host string from FastAPI Request or WebSocket.

    Returns:
        True when client_host is a valid IP address outside loopback ranges.
    """
    if not client_host:
        return False

    try:
        addr = ip_address(client_host.strip())
    except ValueError:
        return False

    if getattr(addr, "ipv4_mapped", None) is not None:
        addr = addr.ipv4_mapped
    return not addr.is_loopback


def is_same_origin_websocket(origin: str | None, host: str | None) -> bool:
    """Validates that a browser WebSocket Origin matches the server Host header.

    Args:
        origin: Value of the HTTP Origin header if sent by client.
        host: Value of the HTTP Host header.

    Returns:
        True if Origin is absent or matches Host over http/https.
    """
    if not origin:
        return True
    if not host:
        return False

    parsed = urlsplit(origin.strip())
    if parsed.scheme.lower() not in ALLOWED_URL_SCHEMES:
        return False
    return parsed.netloc.lower() == host.strip().lower()
