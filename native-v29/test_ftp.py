from pathlib import Path
import subprocess, sys, tempfile, threading
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer
size = 24 * 1024 * 1024
with tempfile.TemporaryDirectory() as root:
    (Path(root) / "video.bin").write_bytes((bytes(range(251)) * (size // 251 + 1))[:size])
    auth = DummyAuthorizer()
    auth.add_user("fixture", "fixture", root, perm="elr")
    FTPHandler.authorizer = auth
    server = FTPServer(("127.0.0.1", 0), FTPHandler)
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        subprocess.run([str(Path(sys.argv[1]).resolve()), "--self-test", f"127.0.0.1:{port}", "/video.bin"], check=True, timeout=120)
        print("PASS: 40 alternating forward/backward FTP reads, byte verification, synthetic resume, EOF")
    finally:
        server.close_all()
