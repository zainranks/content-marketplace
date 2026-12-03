import socket
import urllib.request

import pytest
from netfakes import OK, PUBLIC, Network, lookup, moved

from contentlib import safefetch


def test_a_public_host_gives_every_address_it_resolves_to():
    found = safefetch.public_addresses("example.com", 443, lookup(PUBLIC, "2606:2800:220:1:248:1893:25c8:1946"))
    assert found == [PUBLIC, "2606:2800:220:1:248:1893:25c8:1946"]


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
    "::1", "fd00::1", "fe80::1%en0", "::ffff:10.0.0.1", "2002:a00:5::1",
])
def test_a_host_on_a_non_public_address_resolves_to_nothing(address):
    assert safefetch.public_addresses("intranet.example", 80, lookup(address)) == []


def test_one_internal_address_among_public_ones_refuses_the_host():
    assert safefetch.public_addresses("mixed.example", 80, lookup(PUBLIC, "10.0.0.5")) == []


@pytest.mark.parametrize("host", ["localhost", "LOCALHOST.", "", "[::1]"])
def test_local_names_are_refused(host):
    assert safefetch.public_addresses(host, 80, lookup("127.0.0.1")) == []


def test_a_name_that_does_not_resolve_is_refused():
    def failing(host, port, *args, **kwargs):
        raise socket.gaierror("no such host")

    assert safefetch.public_addresses("nowhere.example", 80, failing) == []


@pytest.mark.parametrize(("url", "allowed"), [
    ("https://example.com/page", True), ("http://example.com", True),
    ("ftp://example.com/x", False), ("file:///etc/hosts", False), ("javascript:alert(1)", False),
    ("https:///no-host", False), ("example.com/page", False),
])
def test_only_http_and_https_addresses_with_a_host_are_web_urls(url, allowed):
    assert safefetch.is_web_url(url) is allowed


def test_the_connection_goes_to_the_address_that_was_checked(monkeypatch):
    network = Network(monkeypatch, [PUBLIC])
    with safefetch.open_public(urllib.request.Request("http://example.com/page"), timeout=5) as response:
        assert response.read() == b"hello"
    assert network.attempts == [(PUBLIC, 80)]
    assert b"Host: example.com" in network.sockets[0].sent


def test_a_name_that_points_inside_the_network_is_never_connected(monkeypatch):
    network = Network(monkeypatch, ["10.0.0.5"])
    with pytest.raises(OSError, match="public"):
        safefetch.open_public(urllib.request.Request("http://intranet.example/admin"), timeout=5)
    assert network.attempts == []


def test_a_redirect_to_an_internal_address_is_not_followed(monkeypatch):
    def resolve(host, port, *args, **kwargs):
        return lookup("169.254.169.254" if host.startswith("169.") else PUBLIC)(host, port)

    network = Network(monkeypatch, [PUBLIC], responses=[moved("http://169.254.169.254/latest/meta-data/"), OK])
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    with pytest.raises(OSError):
        safefetch.open_public(urllib.request.Request("http://example.com/page"), timeout=5)
    assert network.attempts == [(PUBLIC, 80)]


def test_a_redirect_to_another_scheme_is_not_followed(monkeypatch):
    network = Network(monkeypatch, [PUBLIC], responses=[moved("ftp://example.com/file"), OK])
    with pytest.raises(OSError):
        safefetch.open_public(urllib.request.Request("http://example.com/page"), timeout=5)
    assert network.attempts == [(PUBLIC, 80)]


def test_a_secure_connection_is_pinned_and_keeps_the_host_name_for_the_certificate(monkeypatch):
    class FakeTls:
        verify_mode, check_hostname, wrapped = 2, True, []

        def wrap_socket(self, sock, server_hostname=None):
            self.wrapped.append(server_hostname)
            return sock

    network = Network(monkeypatch, [PUBLIC])
    tls = FakeTls()
    connection = safefetch.PinnedHTTPSConnection("example.com", 443, timeout=5, context=tls)
    connection.connect()
    assert network.attempts == [(PUBLIC, 443)] and tls.wrapped == ["example.com"]
    assert connection.sock is network.sockets[0]
