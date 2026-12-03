"""Single owner-scoped SmartAPI index WebSocket and bounded SSE replay."""
import base64
from collections import deque
import hashlib
import json
import os
import re
import socket
import ssl
import struct
import threading
import time
import uuid

HOST = "smartapisocket.angelone.in"
INSTRUMENTS = {
    "NIFTY": (1, "99926000"),
    "BANKNIFTY": (1, "99926009"),
    "SENSEX": (3, "99919000"),
    "FINNIFTY": (1, "99926037"),
}
SYMBOLS = {value: key for key, value in INSTRUMENTS.items()}
CLIENT_HEADERS = ("authorization", "x-api-key", "x-client-code", "x-feed-token")


def decode_tick(payload, now, symbols=None):
    if len(payload) != 51 or payload[0] != 1:
        return None
    token = payload[2:27].split(b"\0", 1)[0].decode("ascii", errors="replace")
    symbol = (SYMBOLS if symbols is None else symbols).get((payload[1], token))
    timestamp, price = struct.unpack_from("<qq", payload, 35)
    if not symbol or price <= 0 or not now - 30 <= timestamp / 1000 <= now + 5:
        return None
    return symbol, {"time": timestamp, "price": price / 100}


def send_frame(sock, opcode, payload):
    mask = os.urandom(4)
    length = len(payload)
    size = bytes((128 | length,)) if length < 126 else b"\xfe" + struct.pack("!H", length)
    sock.sendall(bytes((128 | opcode,)) + size + mask
                 + bytes(value ^ mask[i % 4] for i, value in enumerate(payload)))


def frames(sock, active):
    buffer = bytearray()
    message = bytearray()
    kind = None
    ping = time.monotonic()
    last_read = ping
    sock.settimeout(1)
    while active():
        now = time.monotonic()
        if now - last_read > 35:
            raise TimeoutError()
        if now - ping >= 10:
            send_frame(sock, 1, b"ping")
            ping = now
        try:
            chunk = sock.recv(8192)
        except socket.timeout:
            continue
        if not chunk:
            return
        last_read = time.monotonic()
        buffer.extend(chunk)
        while len(buffer) >= 2:
            head, length = buffer[:2]
            if head & 112 or length & 128:
                raise ValueError("Unsupported WebSocket frame")
            offset = 2
            if length in (126, 127):
                offset += 2 if length == 126 else 8
                if len(buffer) < offset:
                    break
                length = int.from_bytes(buffer[2:offset], "big")
            if length > 65536:
                raise ValueError("WebSocket frame too large")
            if len(buffer) < offset + length:
                break
            payload = bytes(buffer[offset:offset + length])
            del buffer[:offset + length]
            opcode = head & 15
            if opcode >= 8:
                if not head & 128 or length > 125:
                    raise ValueError("Invalid control frame")
                if opcode == 8:
                    return
                if opcode == 9:
                    send_frame(sock, 10, payload)
                continue
            if opcode in (1, 2) and kind is None:
                kind = opcode
            elif opcode != 0 or kind is None:
                raise ValueError("Invalid WebSocket sequence")
            message.extend(payload)
            if len(message) > 65536:
                raise ValueError("WebSocket message too large")
            if head & 128:
                yield kind, bytes(message)
                kind = None
                message.clear()


def broker_ticks(session, active, instruments=INSTRUMENTS):
    symbols = {value: name for name, value in instruments.items()}
    credentials = [session.get(key) for key in ("jwt", "key", "client", "feed")]
    if not all(isinstance(value, str) and re.fullmatch(r"[!-~]{1,8192}", value)
               for value in credentials):
        return
    key = base64.b64encode(os.urandom(16)).decode()
    expected = base64.b64encode(hashlib.sha1(
        (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    headers = dict(zip(CLIENT_HEADERS, credentials))
    headers.update({
        "Host": HOST, "Upgrade": "websocket", "Connection": "Upgrade",
        "Sec-WebSocket-Version": "13", "Sec-WebSocket-Key": key,
    })
    request = "GET /smart-stream HTTP/1.1\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in headers.items()) + "\r\n"
    with socket.create_connection((HOST, 443), timeout=8) as raw:
        with ssl.create_default_context().wrap_socket(raw, server_hostname=HOST) as sock:
            sock.sendall(request.encode("ascii"))
            with sock.makefile("rb", buffering=0) as response:
                if not response.readline(1024).startswith(b"HTTP/1.1 101 "):
                    raise ValueError("Angel WebSocket rejected")
                accept = None
                for _ in range(40):
                    line = response.readline(2048)
                    if line == b"\r\n":
                        break
                    if not line.endswith(b"\r\n"):
                        raise ValueError("Invalid WebSocket response")
                    if line.lower().startswith(b"sec-websocket-accept:"):
                        accept = line.split(b":", 1)[1].strip()
                else:
                    raise ValueError("Invalid WebSocket response")
                if accept != expected.encode():
                    raise ValueError("Unverified WebSocket response")
            subscription = {"correlationID": "cxindices", "action": 1, "params": {
                "mode": 1, "tokenList": [
                    {"exchangeType": exchange, "tokens": [
                        token for kind, token in instruments.values() if kind == exchange
                    ]} for exchange in sorted({kind for kind, _ in instruments.values()})
                ],
            }}
            send_frame(sock, 1, json.dumps(subscription, separators=(",", ":")).encode())
            for opcode, message in frames(sock, active):
                if opcode == 1 and message.startswith(b"{"):
                    if json.loads(message).get("errorCode"):
                        raise ValueError("Angel WebSocket subscription rejected")
                if opcode == 2:
                    tick = decode_tick(message, time.time(), symbols)
                    if tick:
                        yield tick


def mark_nifty_ticks(feed, stream_id):
    """Mark observed transport continuity, independent of exchange sequencing."""
    ordinal = 0
    for symbol, tick in feed:
        if symbol == "NIFTY":
            ordinal += 1
            tick = {**tick, "capture": {"connection": stream_id, "ordinal": ordinal,
                                         "received_ms": time.time_ns() // 1_000_000}}
        yield symbol, tick


class TickHub:
    def __init__(self):
        self.condition = threading.Condition()
        self.rows = deque(maxlen=4096)
        self.session_id = None
        self.deadline = 0
        self.worker = None
        self.cursor = time.time_ns() // 1000

    def _run(self, session, valid, key, instruments):
        identity = session["verifiedAt"]

        def active():
            return (self.session_id == key and time.monotonic() < self.deadline
                    and valid(identity))

        try:
            while active():
                try:
                    feed = broker_ticks(session, active) if instruments is INSTRUMENTS else broker_ticks(session, active, instruments)
                    for symbol, tick in mark_nifty_ticks(feed, uuid.uuid4().hex):
                        with self.condition:
                            if not active():
                                return
                            self.cursor = max(self.cursor + 1, time.time_ns() // 1000)
                            self.rows.append((self.cursor, symbol, tick))
                            self.condition.notify_all()
                except (OSError, ValueError, AttributeError):
                    pass
                time.sleep(3)
        finally:
            with self.condition:
                if self.worker is threading.current_thread():
                    self.worker = None
                self.condition.notify_all()

    def stream(self, session, valid, symbol, after, instruments=INSTRUMENTS):
        identity = session["verifiedAt"]
        key = (identity, tuple(instruments.items()))
        cutoff = time.monotonic() + 25
        with self.condition:
            if self.session_id != key:
                self.session_id = key
                self.rows.clear()
                self.worker = None
                self.deadline = 0
            self.deadline = max(self.deadline, cutoff + 6)
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, args=(session, valid, key, instruments), daemon=True)
                self.worker.start()
            cursor = after if 0 < after <= self.cursor else self.cursor
        while time.monotonic() < cutoff and valid(identity):
            with self.condition:
                if self.session_id != key:
                    return
                self.condition.wait_for(
                    lambda: self.session_id != key or any(
                        seq > cursor and name == symbol for seq, name, _ in reversed(self.rows)
                    ),
                    timeout=min(5, max(0, cutoff - time.monotonic())),
                )
                if self.session_id != key or not valid(identity):
                    return
                batch = [(seq, tick) for seq, name, tick in self.rows if seq > cursor and name == symbol]
                if batch:
                    cursor = batch[-1][0]
            if batch:
                for seq, tick in batch:
                    yield f"id: {seq}\ndata: {json.dumps(tick, separators=(',', ':'))}\n\n".encode()
            else:
                yield b": heartbeat\n\n"


HUB = TickHub()


FUTURES_HUB = TickHub()
