import time
import threading
import queue
from transport import Transport

PORT = 5001

messages = queue.Queue()
running = threading.Event()
running.set()


def test(name, condition):
    print(("PASS" if condition else "FAIL") + " - " + name)


def host_listener(host):
    while running.is_set():
        msg = host.recv(timeout=0.05)
        if msg is not None:
            messages.put(msg)


def get_message(timeout=3):
    try:
        return messages.get(timeout=timeout)
    except queue.Empty:
        return None


def main():
    host = Transport()
    host.bind(PORT)

    listener = threading.Thread(
        target=host_listener,
        args=(host,),
        daemon=True
    )
    listener.start()

    client = Transport()

    try:
        peer = client.connect("127.0.0.1", PORT)

        # Test 1: JOIN
        join = get_message()
        test("Client JOIN", join is not None and join[1] == b"\x01")

        # Test 2: One-byte message
        client.send(peer, b"A")
        msg = get_message()
        test("1-byte message", msg is not None and msg[1] == b"A")

        # Test 3: 1024-byte message
        data = b"B" * 1024
        client.send(peer, data)
        msg = get_message()
        test("1024-byte message", msg is not None and msg[1] == data)

        # Test 4: Reject 1025 bytes
        try:
            client.send(peer, b"C" * 1025)
            result = False
        except ValueError:
            result = True

        test("1025-byte message rejected", result)

        # Test 5: Receive timeout
        start = time.monotonic()
        msg = client.recv(timeout=0.05)
        elapsed = time.monotonic() - start

        test(
            "50ms timeout",
            msg is None and 0.04 <= elapsed <= 0.2
        )

        # Test 6: 1000 messages in order
        for i in range(1000):
            client.send(peer, str(i).encode())

        received = []

        for i in range(1000):
            msg = get_message(timeout=5)

            if msg is None:
                break

            received.append(msg[1])

        expected = [str(i).encode() for i in range(1000)]

        print("Messages received:", len(received))
        print("Messages expected: 1000")

        test("1000 messages in order", received == expected)

        print("Transport statistics:", client.stats(peer))

    finally:
        running.clear()
        listener.join(timeout=1)
        client.close()
        host.close()

if __name__ == "__main__":
    main()
