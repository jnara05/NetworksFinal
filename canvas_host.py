from transport import Transport

PORT = 5000
WIDTH = 36
HEIGHT = 20

# Each cell contains a color number from 0 to 7.
canvas = bytearray(WIDTH * HEIGHT)

transport = Transport()
transport.bind(PORT)

print("Shared Drawing Canvas host started.")
print("Listening on UDP port", PORT)

try:
    while True:
        message = transport.recv(timeout=0.05)

        if message is None:
            continue

        peer, data = message

        if not data:
            continue

        message_type = data[0]

        # A client has joined.
        if message_type == 1:
            print("Client", peer, "joined.")

            # Send the complete canvas.
            transport.send(peer, bytes([2]) + bytes(canvas))

        # A client painted a cell.
        elif message_type == 3 and len(data) == 4:
            x = data[1]
            y = data[2]
            color = data[3]

            # Ignore invalid coordinates or colors.
            if x >= WIDTH or y >= HEIGHT or color > 7:
                continue

            index = y * WIDTH + x
            canvas[index] = color

            # Relay the changed cell to every connected client.
            update = bytes([3, x, y, color])

            for other_peer in transport.peers():
                transport.send(other_peer, update)

        # A client is leaving.
        elif message_type == 4:
            print("Client", peer, "left.")
            transport.close(peer)

except KeyboardInterrupt:
    print("\nShutting down host.")

finally:
    transport.close()
