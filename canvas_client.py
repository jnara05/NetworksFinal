
import sys
import select
import tty
import termios
import shutil

from transport import Transport

WIDTH = 36
HEIGHT = 20

COLORS = [
    "\x1b[40m",  # Black
    "\x1b[41m",  # Red
    "\x1b[42m",  # Green
    "\x1b[43m",  # Yellow
    "\x1b[44m",  # Blue
    "\x1b[45m",  # Magenta
    "\x1b[46m",  # Cyan
    "\x1b[47m"   # White
]

RESET = "\x1b[0m"

def draw_cell(x, y, color):
    sys.stdout.write(
        f"\x1b[{y + 1};{x * 2 + 1}H"
        + COLORS[color]
        + "  "
        + RESET
    )
    sys.stdout.flush()

def draw_status(transport, peer, x, y, color):
    stats = transport.stats(peer)

    sys.stdout.write(
        f"\x1b[{HEIGHT + 1};1H"
        + "\x1b[0m"
        + f"Cursor: ({x},{y})  Color: {color + 1}/8"
        + f"  RTT: {stats['rtt_ms']:.1f} ms"
        + f"  Resent: {stats['resent']}"
        + f"  Dropped: {stats['dropped']}"
        + "   "
    )
    sys.stdout.flush()

def main():
    if shutil.get_terminal_size().columns < 74 or \
       shutil.get_terminal_size().lines < 22:
        print("Terminal must be at least 74 columns by 22 rows.")
        return

    host = input("Enter the host VM's private IP address: ").strip()

    transport = Transport()
    peer = transport.connect(host, 5000)

    canvas = bytearray(WIDTH * HEIGHT)

    x = 0
    y = 0
    color = 1

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)

    try:
        tty.setraw(fd)
        sys.stdout.write("\x1b[2J\x1b[?25l")
        sys.stdout.flush()

        # Wait for the host to send the initial canvas.
        while True:
            message = transport.recv(timeout=0.05)

            if message is not None:
                sender, data = message

                if data and data[0] == 2 and len(data) == 1 + WIDTH * HEIGHT:
                    canvas[:] = data[1:]
                    break

        # Draw the initial canvas once.
        for row in range(HEIGHT):
            for col in range(WIDTH):
                draw_cell(
                    col,
                    row,
                    canvas[row * WIDTH + col]
                )

        draw_status(transport, peer, x, y, color)

        running = True

        while running:
            # Check keyboard input without blocking.
            ready, _, _ = select.select([sys.stdin], [], [], 0)

            if ready:
                key = sys.stdin.read(1)

                if key.lower() == "q":
                    running = False

                elif key.lower() == "w":
                    y = max(0, y - 1)

                elif key.lower() == "s":
                    y = min(HEIGHT - 1, y + 1)

                elif key.lower() == "a":
                    x = max(0, x - 1)

                elif key.lower() == "d":
                    x = min(WIDTH - 1, x + 1)

                elif key in "12345678":
                    color = int(key) - 1

                elif key == " ":
                    transport.send(
                        peer,
                        bytes([3, x, y, color])
                    )

            # Always call recv so the transport can service its timers.
            message = transport.recv(timeout=0.05)

            if message is not None:
                sender, data = message

                if data and data[0] == 3 and len(data) == 4:
                    cell_x = data[1]
                    cell_y = data[2]
                    cell_color = data[3]

                    if (
                        cell_x < WIDTH
                        and cell_y < HEIGHT
                        and cell_color < 8
                    ):
                        index = cell_y * WIDTH + cell_x
                        canvas[index] = cell_color
                        draw_cell(cell_x, cell_y, cell_color)

            draw_status(transport, peer, x, y, color)

    finally:
        try:
            transport.send(peer, bytes([4]))
        except Exception:
            pass

        transport.close()
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        sys.stdout.write("\x1b[0m\x1b[?25h\n")
        sys.stdout.flush()

if __name__ == "__main__":
    main()
