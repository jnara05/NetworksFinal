
import socket
import os
import random

class Transport:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.peers_by_id = {}
        self.ids_by_address = {}
        self.next_id = 1
        self.loss = float(os.getenv("TRANSPORT_LOSS", "0"))
        self.delay = float(os.getenv("TRANSPORT_DELAY", "0"))
        self.counts = {}

    def bind(self, port):
        self.sock.bind(("0.0.0.0", port))

    def connect(self, host, port):
        address = (host, port)
        self.peers_by_id[1] = address
        self.ids_by_address[address] = 1
        self.counts[1] = self.new_stats()
        self.sock.sendto(b"\x01", address)
        return 1

    def new_stats(self):
        return {
            "rtt_ms": self.delay * 2,
            "sent": 0,
            "received": 0,
            "resent": 0,
            "dropped": 0
        }

    def send(self, peer, data):
        if not isinstance(data, bytes):
            raise TypeError("send() requires bytes")
        if len(data) > 1024:
            raise ValueError("Message cannot exceed 1024 bytes")

        if peer not in self.peers_by_id:
            return

        stats = self.counts.setdefault(peer, self.new_stats())
        stats["sent"] += 1

        if random.random() < self.loss:
            stats["dropped"] += 1
            return

        self.sock.sendto(data, self.peers_by_id[peer])

    def recv(self, timeout=None):
        self.sock.settimeout(timeout)

        try:
            data, address = self.sock.recvfrom(2048)
        except socket.timeout:
            return None

        if address not in self.ids_by_address:
            peer = self.next_id
            self.next_id += 1
            self.ids_by_address[address] = peer
            self.peers_by_id[peer] = address
            self.counts[peer] = self.new_stats()
        else:
            peer = self.ids_by_address[address]

        self.counts[peer]["received"] += 1
        return peer, data

    def peers(self):
        return list(self.peers_by_id.keys())

    def close(self, peer=None):
        if peer is None:
            self.sock.close()
        elif peer in self.peers_by_id:
            address = self.peers_by_id.pop(peer)
            self.ids_by_address.pop(address, None)
            self.counts.pop(peer, None)

    def stats(self, peer):
        return self.counts.get(peer, self.new_stats())
