"""Public HTTPS probes pinned to the addresses validated for this request."""
import http.client
import ipaddress
import re
import socket
import ssl
from urllib.parse import urlsplit


class UnsafeEndpoint(ValueError):
    """The endpoint cannot be safely contacted."""


def public_endpoint(url: str) -> tuple[str, str, list[str]]:
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if (parts.scheme != "https" or not host or parts.username or parts.password
                or parts.port not in (None, 443) or parts.query or parts.fragment
                or "%" in host or "\\" in url or any(ord(c) < 33 for c in url)):
            raise UnsafeEndpoint()
        host = host.encode("idna").decode("ascii").lower().rstrip(".")
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
        if literal is None:
            if (not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host)
                    or "." not in host or ".." in host
                    or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
                           for label in host.split("."))
                    or re.fullmatch(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*", host)):
                raise UnsafeEndpoint()
        elif str(literal) != host:
            raise UnsafeEndpoint()
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(a[4][0] for a in answers))
        if not addresses:
            raise UnsafeEndpoint()
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified
                    or ip.is_loopback or ip.is_link_local or getattr(ip, "ipv4_mapped", None)):
                raise UnsafeEndpoint()
        return host, parts.path or "/", addresses
    except (ValueError, UnicodeError, OSError) as exc:
        raise UnsafeEndpoint("A public HTTPS endpoint is required.") from None


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: str):
        super().__init__(host, timeout=5, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def probe_endpoint(url: str) -> int:
    host, path, addresses = public_endpoint(url)
    connection = PinnedHTTPSConnection(host, addresses[0])
    try:
        connection.request("GET", path, headers={"Accept": "*/*", "Connection": "close"})
        response = connection.getresponse()
        # Do not follow redirects or consume arbitrary response bodies.
        if 300 <= response.status < 400:
            raise UnsafeEndpoint("Endpoint redirects are not allowed.")
        response.read(4097)
        return response.status
    finally:
        connection.close()
