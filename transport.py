import socket
import os
import random
import struct
import time
import select
import zlib


class Transport:
    HEADER = struct.Struct("!2sBIHI")
    MAGIC = b"RT"
    DATA = 1
    ACK = 2

    RTO = 0.25
    MAX_RETRIES = 10

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)

        self.peers_by_id = {}
        self.ids_by_address = {}
        self.next_id = 1

        self.send_seq = {}
        self.recv_seq = {}
        self.acks = {}
        self.inbox = {}
        self.outgoing = []

        self.loss = float(os.getenv("TRANSPORT_LOSS", "0"))
        self.delay = float(os.getenv("TRANSPORT_DELAY", "0"))

        if not 0 <= self.loss <= 1:
            raise ValueError("TRANSPORT_LOSS must be between 0 and 1")

        if self.delay < 0:
            raise ValueError("TRANSPORT_DELAY cannot be negative")

        self.counts = {}

    def bind(self, port):
        self.sock.bind(("0.0.0.0", port))

    def new_stats(self):
        return {
            "rtt_ms": 0.0,
            "sent": 0,
            "received": 0,
            "resent": 0,
            "dropped": 0
        }

    def _add_peer(self, address):
        if address not in self.ids_by_address:
            peer = self.next_id
            self.next_id += 1

            self.ids_by_address[address] = peer
            self.peers_by_id[peer] = address
            self.send_seq[peer] = 0
            self.recv_seq[peer] = 0
            self.inbox[peer] = []
            self.counts[peer] = self.new_stats()

        return self.ids_by_address[address]

    def _packet(self, kind, seq, payload=b""):
        prefix = struct.pack(
            "!2sBIH", self.MAGIC, kind, seq, len(payload)
        )
        checksum = zlib.crc32(prefix + payload) & 0xffffffff
        return self.HEADER.pack(
            self.MAGIC, kind, seq, len(payload), checksum
        ) + payload

    def _decode(self, packet):
        if len(packet) < self.HEADER.size:
            return None

        magic, kind, seq, length, checksum = self.HEADER.unpack(
            packet[:self.HEADER.size]
        )

        payload = packet[self.HEADER.size:]

        if magic != self.MAGIC or len(payload) != length:
            return None

        prefix = struct.pack("!2sBIH", magic, kind, seq, length)

        if zlib.crc32(prefix + payload) & 0xffffffff != checksum:
            return None

        if kind not in (self.DATA, self.ACK):
            return None

        return kind, seq, payload

    def _queue_packet(self, address, packet, peer):
        due = time.monotonic() + self.delay / 1000
        self.outgoing.append((due, address, packet, peer))

    def _flush(self):
        now = time.monotonic()
        remaining = []

        for due, address, packet, peer in self.outgoing:
            if due > now:
                remaining.append((due, address, packet, peer))
                continue

            if random.random() < self.loss:
                if peer in self.counts:
                    self.counts[peer]["dropped"] += 1
                continue

            try:
                self.sock.sendto(packet, address)
            except OSError:
                pass

        self.outgoing = remaining

    def _process(self, packet, address):
        decoded = self._decode(packet)

        if decoded is None:
            return

        kind, seq, payload = decoded
        peer = self._add_peer(address)

        if kind == self.ACK:
            self.acks[(peer, seq)] = time.monotonic()
            return

        expected = self.recv_seq[peer]

        if seq == expected:
            self.inbox[peer].append(payload)
            self.recv_seq[peer] += 1
            self.counts[peer]["received"] += 1

        # ACK both new messages and duplicates.
        # This lets the sender recover if an earlier ACK was lost.
        if seq <= expected:
            ack = self._packet(self.ACK, seq)
            self._queue_packet(address, ack, peer)

    def _pump(self, timeout):
        self._flush()

        now = time.monotonic()
        wait = timeout

        if self.outgoing:
            next_due = min(item[0] for item in self.outgoing)
            until_due = max(0, next_due - now)
            wait = until_due if wait is None else min(wait, until_due)

        readable, _, _ = select.select([self.sock], [], [], wait)

        if readable:
            try:
                packet, address = self.sock.recvfrom(2048)
                self._process(packet, address)
            except BlockingIOError:
                pass

        self._flush()

    def connect(self, host, port):
        address = (host, port)
        peer = self._add_peer(address)

        # The JOIN is also delivered reliably.
        self.send(peer, b"\x01")

        if peer not in self.peers_by_id:
            raise TimeoutError("Could not connect to server")

        return peer

    def send(self, peer, data):
        if not isinstance(data, bytes):
            raise TypeError("send() requires bytes")

        if len(data) > 1024:
            raise ValueError("Message cannot exceed 1024 bytes")

        if peer not in self.peers_by_id:
            return

        address = self.peers_by_id[peer]
        stats = self.counts[peer]
        seq = self.send_seq[peer]

        packet = self._packet(self.DATA, seq, data)
        stats["sent"] += 1

        for attempt in range(self.MAX_RETRIES):
            started = time.monotonic()
            self._queue_packet(address, packet, peer)
            deadline = started + self.RTO

            while time.monotonic() < deadline:
                key = (peer, seq)

                if key in self.acks:
                    ack_time = self.acks.pop(key)
                    stats["rtt_ms"] = (ack_time - started) * 1000
                    self.send_seq[peer] += 1
                    return

                self._pump(max(0, deadline - time.monotonic()))

            if attempt < self.MAX_RETRIES - 1:
                stats["resent"] += 1

        # Too many unanswered attempts: mark peer closed.
        self.close(peer)

    def recv(self, timeout=None):
        deadline = None if timeout is None else time.monotonic() + timeout

        while True:
            for peer in list(self.inbox):
                if self.inbox[peer]:
                    return peer, self.inbox[peer].pop(0)

            if deadline is not None:
                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    return None
            else:
                remaining = None

            self._pump(remaining)

    def peers(self):
        return list(self.peers_by_id.keys())

    def close(self, peer=None):
        if peer is None:
            self.sock.close()
            self.peers_by_id.clear()
            self.ids_by_address.clear()
            return

        address = self.peers_by_id.pop(peer, None)

        if address is not None:
            self.ids_by_address.pop(address, None)

        self.inbox.pop(peer, None)
        self.send_seq.pop(peer, None)
        self.recv_seq.pop(peer, None)

    def stats(self, peer):
        return self.counts.get(peer, self.new_stats()).copy()
