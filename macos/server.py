"""Private loopback service for the macOS WebKit window."""
import os
import sys
import workspaces
import secrets
from socketserver import TCPServer
import threading
import time
import monitor

token = secrets.token_hex(32)


class LocalServer(monitor.ThreadingHTTPServer):
    def server_bind(self):
        # A numeric loopback address needs no reverse DNS lookup.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


class AppHandler(monitor.Handler):
    def authorized(self):
        if self.headers.get("X-Monitor-Window") == token:
            return True
        self.send_error(403)
        return False

    def do_GET(self):
        if self.path in ("/data", "/agents") or self.path.startswith("/activity?"):
            if not self.authorized():
                return
        super().do_GET()

    def do_POST(self):
        if self.authorized():
            super().do_POST()


# A protected project directory can wait for a macOS consent prompt.
# Keep discovery independent from the session and HTTP threads.
discover = monitor.antigravity_definitions
definitions = ()


def refresh_definitions():
    global definitions
    while True:
        try:
            definitions = tuple(discover())
        except (OSError, ValueError):
            pass
        time.sleep(1)


def watch_parent():
    # The app holds the only write end. Also stop after force-quit.
    while os.read(0, 1):
        pass
    active = globals().get('feed') or getattr(monitor.manager, 'feed', None)
    if active:
        active.close()
    os._exit(0)


if __name__ == "__main__":
    threading.Thread(target=watch_parent, daemon=True).start()
    monitor.antigravity_definitions = lambda: [dict(a) for a in definitions]
    threading.Thread(target=refresh_definitions, daemon=True).start()
    if '--collector' in sys.argv:
        # Foreground helper. Closing stdin ends this temporary collection session.
        monitor.scan()
        workspaces.ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        feed = workspaces.Feed(workspaces.ROOT, lambda: (monitor.snapshot,monitor.activity))
        print("READY", flush=True)
        monitor.loop()
    with LocalServer(("127.0.0.1", 0), AppHandler) as server:
        monitor.PORT = server.server_port
        monitor.scan()
        monitor.start_manager()
        os.write(1, f"{monitor.PORT} {token}\n".encode("ascii"))
        threading.Thread(target=monitor.loop, daemon=True).start()
        server.serve_forever()
