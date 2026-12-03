"""Stand-ins for DNS and sockets, so the network code can be tested without a network."""
import io
import socket

PUBLIC = "93.184.216.34"
OK = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello"


def lookup(*addresses):
    """A getaddrinfo stand-in that answers every name with the given addresses."""
    def resolve(host, port, *args, **kwargs):
        return [(socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))
                for address in addresses]
    return resolve


def moved(location):
    return f"HTTP/1.1 302 Found\r\nLocation: {location}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()


class FakeSocket:
    def __init__(self, response):
        self.response, self.sent = response, b""

    def sendall(self, data):
        self.sent += data

    def makefile(self, mode, *args, **kwargs):
        return io.BytesIO(self.response)

    def setsockopt(self, *args):
        pass

    def close(self):
        pass


class Network:
    """Records every connection attempt and answers each with the next canned response."""

    def __init__(self, monkeypatch, addresses, responses=(OK,)):
        self.attempts, self.sockets, self._responses = [], [], list(responses)
        monkeypatch.setattr(socket, "getaddrinfo", lookup(*addresses))
        monkeypatch.setattr(socket, "create_connection", self._connect)

    def _connect(self, address, *args, **kwargs):
        self.attempts.append(address)
        self.sockets.append(FakeSocket(self._responses.pop(0)))
        return self.sockets[-1]
