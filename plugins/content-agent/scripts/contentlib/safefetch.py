"""Reading a page somebody else chose (a search result, a sitemap entry) without letting it reach
inside the network.

The address comes from outside, so a name is only trusted after it is resolved: every address it
resolves to must be on the public internet, and the connection is then made to one of those
checked addresses (not to the name again, so a second, different DNS answer cannot slip in).
Redirects go through the same door. Only http and https are spoken; proxies are not used.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

ALLOWED_SCHEMES = ("http", "https")
LOCAL_NAMES = ("localhost",)
ALPN_PROTOCOLS = ["http/1.1"]

Resolver = Callable[..., list]


class BlockedAddress(OSError):
    """The host is not a public internet address, so no connection was made."""


def is_web_url(url: str) -> bool:
    """True for an http(s) address that names a host."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    return parts.scheme in ALLOWED_SCHEMES and bool(parts.hostname)


def _is_public(text: str) -> bool:
    try:
        address = ipaddress.ip_address(text.split("%")[0])
    except ValueError:
        return False
    embedded = [getattr(address, "ipv4_mapped", None), getattr(address, "sixtofour", None)]
    return all(a.is_global and not a.is_multicast for a in [address, *embedded] if a is not None)


def public_addresses(host: str, port: int, resolver: Resolver | None = None) -> list[str]:
    """Every address `host` resolves to, or nothing when any of them is not on the public internet."""
    name = host.strip("[]").rstrip(".").lower()
    if not name or name in LOCAL_NAMES:
        return []
    try:
        answers = (resolver or socket.getaddrinfo)(name, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    addresses = [str(answer[4][0]) for answer in answers]
    return addresses if addresses and all(_is_public(address) for address in addresses) else []


def _connect(host: str, port: int, timeout: object) -> socket.socket:
    addresses = public_addresses(host, port)
    if not addresses:
        raise BlockedAddress(f"{host} is not a public internet address")
    failure: OSError | None = None
    for address in addresses:
        try:
            return socket.create_connection((address, port), timeout)
        except OSError as exc:
            failure = exc
    raise failure or BlockedAddress(f"could not connect to {host}")


class PinnedHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        self.sock = _connect(self.host, self.port, self.timeout)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args: object, context: ssl.SSLContext | None = None, **kwargs: object) -> None:
        super().__init__(*args, context=context, **kwargs)
        self._tls = context if context is not None else _tls_context()

    def connect(self) -> None:
        plain = _connect(self.host, self.port, self.timeout)
        self.sock = self._tls.wrap_socket(plain, server_hostname=self.host)


def _tls_context() -> ssl.SSLContext:
    context = ssl.create_default_context()  # verifies the certificate and the host name
    context.set_alpn_protocols(ALPN_PROTOCOLS)
    return context


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(PinnedHTTPConnection, req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self) -> None:
        super().__init__()
        self._tls = _tls_context()

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(PinnedHTTPSConnection, req, context=self._tls)


def _opener() -> urllib.request.OpenerDirector:
    opener = urllib.request.OpenerDirector()
    for handler in (_PinnedHTTPHandler(), _PinnedHTTPSHandler(), urllib.request.HTTPRedirectHandler(),
                    urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor(),
                    urllib.request.UnknownHandler()):
        opener.add_handler(handler)
    return opener


def open_public(request: urllib.request.Request, timeout: float) -> http.client.HTTPResponse:
    """Open an http(s) request on the public internet; raises OSError when it must not or cannot."""
    if not is_web_url(request.full_url):
        raise BlockedAddress(f"{request.full_url} is not an http or https address")
    return _opener().open(request, timeout=timeout)
