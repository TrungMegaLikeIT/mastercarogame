"""UDP peer-to-peer transport and lightweight reliability for online Caro."""
import json
from ipaddress import IPv4Address
import secrets
import socket
import time

import settings


def local_ipv4_addresses():
    """Return local IPv4 addresses that can be shared with another device."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return ()
    addresses = {IPv4Address(info[4][0]) for info in infos}
    return tuple(
        str(address) for address in sorted(addresses)
        if not address.is_loopback and not address.is_unspecified
    )


def parse_bind_port(port_text="", default_port=settings.UDP_DEFAULT_PORT):
    """Parse an optional host UDP port ('0' allows an ephemeral port)."""
    raw = (port_text or "").strip()
    if not raw:
        return default_port
    try:
        port = int(raw)
    except ValueError as exc:
        raise ValueError("Port must be a number") from exc
    if not (0 <= port <= 65535):
        raise ValueError("Port must be 0-65535")
    return port


def parse_endpoint(ip_text, port_text="", default_port=settings.UDP_DEFAULT_PORT):
    """Parse 'ip' or 'ip:port' plus optional port box into (ipv4, port)."""
    raw_ip = (ip_text or "").strip()
    raw_port = (port_text or "").strip()
    if not raw_ip:
        raise ValueError("Enter host IP")
    host = raw_ip
    inline_port = ""
    if ":" in raw_ip:
        if raw_ip.count(":") != 1:
            raise ValueError("Invalid IP format")
        host, inline_port = raw_ip.split(":", 1)
        host = host.strip()
        inline_port = inline_port.strip()
    if not host:
        raise ValueError("Enter host IP")
    try:
        port = int(inline_port or raw_port or default_port)
        conflicting_ports = inline_port and raw_port and port != int(raw_port)
    except ValueError as exc:
        raise ValueError("Port must be a number") from exc
    if conflicting_ports:
        raise ValueError("Host address and Port field specify different ports")
    if not (1 <= port <= 65535):
        raise ValueError("Port must be 1-65535")
    try:
        infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_DGRAM)
    except socket.gaierror as exc:
        raise ValueError("Invalid IP or host") from exc
    if not infos:
        raise ValueError("Invalid IP or host")
    resolved = infos[0][4][0]
    if resolved == "0.0.0.0":
        raise ValueError("Invalid IP or host")
    return resolved, port


class UdpPeer:
    """Non-blocking UDP P2P session with handshake, seq/ACK moves and keepalive."""

    STATE_IDLE = "idle"
    STATE_HOSTING = "hosting"
    STATE_CONNECTING = "connecting"
    STATE_CONNECTED = "connected"
    STATE_RECONNECTING = "reconnecting"

    HOST_PIECE = 1
    GUEST_PIECE = 2
    MAX_REORDER_WINDOW = 64

    def __init__(self):
        self.sock = None
        self.state = self.STATE_IDLE
        self.role = None
        self.local_name = ""
        self.peer_name = ""
        self.local_piece = self.HOST_PIECE
        self.peer_addr = None
        self.bind_port = None
        self.conn_id = None
        self.peer_conn_id = None
        self.out_seq = 0
        self.in_seq = 0
        self.round_id = 0
        self.rematch_local = False
        self.rematch_remote = False
        self.draw_offer_local = False
        self.draw_offer_remote = False
        self.pending = {}
        self.recv_buffer = {}
        self.connect_started_at = 0.0
        self.last_hello_at = 0.0
        self.last_ping_sent_at = 0.0
        self.last_recv_at = 0.0
        self.reconnect_started_at = 0.0
        self.reconnect_probe = None

    # -- lifecycle -------------------------------------------------------

    def host(self, port=settings.UDP_DEFAULT_PORT, name=""):
        self.close(notify=False)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", port))
            sock.setblocking(False)
        except OSError:
            sock.close()
            raise
        self.sock = sock
        self.state = self.STATE_HOSTING
        self.role = "host"
        self.local_name = (name or "").strip() or "Host"
        self.peer_name = ""
        self.local_piece = self.HOST_PIECE
        self.bind_port = sock.getsockname()[1]
        return self.bind_port

    def join(self, host, port, name="", now=None):
        self.close(notify=False)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", 0))
            sock.setblocking(False)
        except OSError:
            sock.close()
            raise
        now = time.monotonic() if now is None else now
        self.sock = sock
        self.state = self.STATE_CONNECTING
        self.role = "guest"
        self.local_name = (name or "").strip() or "Guest"
        self.peer_name = ""
        self.local_piece = self.GUEST_PIECE
        self.peer_addr = (host, port)
        self.bind_port = sock.getsockname()[1]
        self.conn_id = secrets.token_hex(4)
        self.connect_started_at = now
        self.last_hello_at = now
        self._send_hello()

    def close(self, notify=True):
        if (
            notify
            and self.sock is not None
            and self.peer_addr is not None
            and self.state in (
                self.STATE_CONNECTED, self.STATE_CONNECTING, self.STATE_RECONNECTING
            )
        ):
            payload = {"type": "BYE"}
            cid = self.conn_id or self.peer_conn_id
            if cid is not None:
                payload["conn_id"] = cid
            for _ in range(2):
                self._send(payload, self.peer_addr)
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self._reset()

    def _reset(self):
        self.sock = None
        self.state = self.STATE_IDLE
        self.role = None
        self.peer_name = ""
        self.peer_addr = None
        self.bind_port = None
        self.conn_id = None
        self.peer_conn_id = None
        self.out_seq = 0
        self.in_seq = 0
        self.round_id = 0
        self.rematch_local = False
        self.rematch_remote = False
        self.draw_offer_local = False
        self.draw_offer_remote = False
        self.pending.clear()
        self.recv_buffer.clear()
        self.connect_started_at = 0.0
        self.last_hello_at = 0.0
        self.last_ping_sent_at = 0.0
        self.last_recv_at = 0.0
        self.reconnect_started_at = 0.0
        self.reconnect_probe = None

    # -- outbound --------------------------------------------------------

    def send_move(self, row, col, player, now=None):
        if self.state != self.STATE_CONNECTED:
            return
        self._send_reliable(
            {"type": "MOVE", "row": row, "col": col, "player": player, "round": self.round_id},
            now=now,
        )

    def send_chat(self, text):
        text = self._chat_text(text)
        if self.state != self.STATE_CONNECTED or not text:
            return False
        self._send_reliable({"type": "CHAT", "text": text})
        return True

    @staticmethod
    def _chat_text(text):
        if isinstance(text, str) and len(text) <= settings.CHAT_MAX_LENGTH:
            return "".join(char for char in text if char.isprintable()).strip()
        return ""

    def request_rematch(self, now=None):
        """Request or accept a rematch; returns True if rematch starts immediately."""
        if self.state != self.STATE_CONNECTED:
            return False
        if not self.rematch_local:
            self.rematch_local = True
            self._send_reliable(
                {"type": "REMATCH_REQ", "round": self.round_id},
                now=now,
            )
        return self.rematch_local and self.rematch_remote

    def offer_draw(self):
        if self.state != self.STATE_CONNECTED or self.draw_offer_local:
            return False
        self.draw_offer_local = True
        self._send_reliable({"type": "DRAW_OFFER", "round": self.round_id})
        return True

    def answer_draw(self, accept):
        if self.state != self.STATE_CONNECTED or not self.draw_offer_remote:
            return False
        self.draw_offer_remote = False
        self._send_reliable({"type": "DRAW_REPLY", "round": self.round_id,
                             "accept": bool(accept)})
        return True

    def _send_hello(self):
        self._send(
            {"type": "HELLO", "name": self.local_name, "proto": 1, "conn_id": self.conn_id},
            self.peer_addr,
        )

    def _send_reliable(self, payload, now=None):
        now = time.monotonic() if now is None else now
        self.out_seq += 1
        packet = {**payload, "seq": self.out_seq}
        self.pending[self.out_seq] = {"packet": packet, "sent_at": now}
        self._send(packet, self.peer_addr)

    def _send(self, payload, addr):
        if self.sock is None or addr is None:
            return
        try:
            data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.sock.sendto(data, addr)
        except OSError:
            pass

    # -- inbound & timers ------------------------------------------------

    def poll(self, now=None):
        """Process incoming datagrams and timers; return event tuples."""
        if self.sock is None or self.state == self.STATE_IDLE:
            return []
        now = time.monotonic() if now is None else now
        events = []
        while self.sock is not None and self.state != self.STATE_IDLE:
            try:
                raw, addr = self.sock.recvfrom(settings.UDP_BUFFER_SIZE)
            except (BlockingIOError, InterruptedError):
                break
            except ConnectionResetError:
                # Windows raises WSAECONNRESET (10054) on ICMP port unreachable.
                continue
            except OSError:
                break
            packet = self._decode(raw)
            if packet is not None:
                self._handle_packet(packet, addr, now, events)

        self._step_timers(now, events)
        return events

    @staticmethod
    def _decode(raw):
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _handle_packet(self, packet, addr, now, events):
        kind = packet.get("type")
        if kind == "HELLO":
            self._on_hello(packet, addr, now, events)
        elif kind == "WELCOME":
            self._on_welcome(packet, addr, now, events)
        elif kind == "BUSY":
            if self.state == self.STATE_CONNECTING and addr == self.peer_addr:
                reason = packet.get("reason") or "Room is full"
                self.close(notify=False)
                events.append(("error", reason))
        elif kind == "BYE" and self.state == self.STATE_CONNECTING and addr == self.peer_addr:
            cid = packet.get("conn_id")
            if cid in (None, self.conn_id):
                self.close(notify=False)
                events.append(("error", "Host closed the room"))
        elif addr == self.peer_addr:
            if self.state == self.STATE_CONNECTED:
                self._on_peer_packet(packet, now, events)
            elif self.state == self.STATE_RECONNECTING:
                self._on_reconnect_packet(packet, now, events)

    def _on_reconnect_packet(self, packet, now, events):
        kind = packet.get("type")
        if kind in ("PING", "BYE"):
            self._on_peer_packet(packet, now, events)
        elif kind == "PONG" and packet.get("ts") == self.reconnect_probe:
            self.state = self.STATE_CONNECTED
            self.last_recv_at = now
            self.reconnect_probe = None
            events.append(("reconnected",))

    def _on_hello(self, packet, addr, now, events):
        if self.state == self.STATE_HOSTING:
            self.peer_addr = addr
            self.peer_name = str(packet.get("name") or "Guest")
            self.peer_conn_id = packet.get("conn_id")
            self.local_piece = self.HOST_PIECE
            self.state = self.STATE_CONNECTED
            self.last_recv_at = now
            self.last_ping_sent_at = now
            self._send_welcome(addr)
            events.append((
                "connected",
                {"peer_name": self.peer_name, "local_piece": self.local_piece},
            ))
        elif self.state == self.STATE_CONNECTED:
            if addr == self.peer_addr:
                cid = packet.get("conn_id")
                same_handshake = (
                    (cid is not None and cid == self.peer_conn_id)
                    or (cid is None and self.peer_conn_id is None and self.out_seq == 0 and self.in_seq == 0)
                )
                if same_handshake:
                    self.last_recv_at = now
                    self._send_welcome(addr)
                else:
                    self._send({"type": "BUSY", "reason": "Room is full"}, addr)
            else:
                self._send({"type": "BUSY", "reason": "Room is full"}, addr)

    def _send_welcome(self, addr):
        payload = {
            "type": "WELCOME",
            "name": self.local_name,
            "host_piece": self.HOST_PIECE,
            "guest_piece": self.GUEST_PIECE,
        }
        if self.peer_conn_id is not None:
            payload["conn_id"] = self.peer_conn_id
        self._send(payload, addr)

    def _on_welcome(self, packet, addr, now, events):
        if self.state != self.STATE_CONNECTING or addr != self.peer_addr:
            return
        cid = packet.get("conn_id")
        if cid is not None and cid != self.conn_id:
            return
        self.peer_name = str(packet.get("name") or "Host")
        guest_piece = packet.get("guest_piece")
        self.local_piece = (
            guest_piece
            if guest_piece in (self.HOST_PIECE, self.GUEST_PIECE)
            else self.GUEST_PIECE
        )
        self.state = self.STATE_CONNECTED
        self.last_recv_at = now
        self.last_ping_sent_at = now
        events.append((
            "connected",
            {"peer_name": self.peer_name, "local_piece": self.local_piece},
        ))

    def _on_peer_packet(self, packet, now, events):
        self.last_recv_at = now
        kind = packet.get("type")
        if kind == "ACK":
            self.pending.pop(packet.get("seq"), None)
            return
        if kind == "PING":
            self._send({"type": "PONG", "ts": packet.get("ts")}, self.peer_addr)
            return
        if kind == "PONG":
            return
        if kind == "BYE":
            cid = packet.get("conn_id")
            expected = self.conn_id or self.peer_conn_id
            if cid is not None and expected is not None and cid != expected:
                return
            self.close(notify=False)
            events.append(("disconnected", "Opponent left the game"))
            return
        if kind in ("MOVE", "REMATCH_REQ", "CHAT", "DRAW_OFFER", "DRAW_REPLY"):
            self._handle_reliable(packet, events)

    def _handle_reliable(self, packet, events):
        seq = packet.get("seq")
        if type(seq) is not int or seq <= 0 or seq > self.in_seq + self.MAX_REORDER_WINDOW:
            return
        self._send({"type": "ACK", "seq": seq}, self.peer_addr)
        if seq <= self.in_seq:
            return
        if seq > self.in_seq + 1:
            self.recv_buffer.setdefault(seq, packet)
            return
        current = packet
        while current is not None and self.state == self.STATE_CONNECTED:
            self.in_seq += 1
            self._process_reliable_packet(current, events)
            current = self.recv_buffer.pop(self.in_seq + 1, None)

    def _process_reliable_packet(self, packet, events):
        kind = packet.get("type")
        if kind == "MOVE":
            row = packet.get("row")
            col = packet.get("col")
            player = packet.get("player")
            round_id = packet.get("round", self.round_id)
            if (
                all(type(val) is int for val in (row, col, player))
                and type(round_id) is int
                and round_id == self.round_id
            ):
                events.append(("move", row, col, player))
        elif kind == "REMATCH_REQ":
            if packet.get("round") == self.round_id:
                self.rematch_remote = True
                events.append(("rematch_req",))
                self._maybe_start_rematch(events)
        elif kind == "CHAT":
            text = self._chat_text(packet.get("text"))
            if text:
                events.append(("chat", text))
        elif kind == "DRAW_OFFER":
            if packet.get("round") == self.round_id:
                self.draw_offer_remote = True
                events.append(("draw_offer",))
        elif kind == "DRAW_REPLY":
            if (packet.get("round") == self.round_id and self.draw_offer_local
                    and type(packet.get("accept")) is bool):
                self.draw_offer_local = False
                events.append(("draw_reply", packet["accept"]))

    def complete_rematch_if_ready(self):
        """Advance round state when both local and remote requested rematch."""
        events = []
        self._maybe_start_rematch(events)
        return events

    def _maybe_start_rematch(self, events):
        if not (self.rematch_local and self.rematch_remote):
            return
        self.round_id += 1
        self.rematch_local = False
        self.rematch_remote = False
        self.draw_offer_local = False
        self.draw_offer_remote = False
        self.local_piece = (
            self.GUEST_PIECE if self.local_piece == self.HOST_PIECE else self.HOST_PIECE
        )
        events.append(("rematch_start", self.local_piece))

    def _step_timers(self, now, events):
        if self.state == self.STATE_CONNECTING:
            timeout_s = settings.UDP_CONNECT_TIMEOUT_MS / 1000.0
            hello_s = settings.UDP_HELLO_INTERVAL_MS / 1000.0
            if now - self.connect_started_at >= timeout_s:
                host, port = self.peer_addr
                self.close(notify=False)
                events.append((
                    "error",
                    f"No UDP response from {host}:{port}.",
                ))
            elif now - self.last_hello_at >= hello_s:
                self.last_hello_at = now
                self._send_hello()
        elif self.state == self.STATE_CONNECTED:
            peer_timeout_s = settings.UDP_PEER_TIMEOUT_MS / 1000.0
            if now - self.last_recv_at >= peer_timeout_s:
                self.state = self.STATE_RECONNECTING
                self.reconnect_started_at = now
                self.reconnect_probe = secrets.token_hex(8)
                self._send_reconnect_probe(now)
                events.append(("reconnecting",))
                return
            resend_s = settings.UDP_RESEND_INTERVAL_MS / 1000.0
            for entry in self.pending.values():
                if now - entry["sent_at"] >= resend_s:
                    entry["sent_at"] = now
                    self._send(entry["packet"], self.peer_addr)
            ping_s = settings.UDP_PING_INTERVAL_MS / 1000.0
            if now - self.last_ping_sent_at >= ping_s:
                self.last_ping_sent_at = now
                self._send({"type": "PING", "ts": now}, self.peer_addr)
        elif self.state == self.STATE_RECONNECTING:
            if now - self.reconnect_started_at >= settings.UDP_RECONNECT_TIMEOUT_MS / 1000.0:
                self.close(notify=False)
                events.append(("disconnected", "Reconnect timed out"))
            elif now - self.last_ping_sent_at >= settings.UDP_PING_INTERVAL_MS / 1000.0:
                self._send_reconnect_probe(now)

    def _send_reconnect_probe(self, now):
        self.last_ping_sent_at = now
        self._send({"type": "PING", "ts": self.reconnect_probe}, self.peer_addr)
