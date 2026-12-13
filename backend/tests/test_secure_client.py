import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys

import pytest

from app.http import ssl_context
from app.routers.analyses import _failure


def test_keylog_destination_never_opened(tmp_path):
    # Exercise both an inaccessible directory and a writable destination in
    # isolated children. Neither the test runner nor app changes its environment.
    for destination in (tmp_path, tmp_path / "must-not-exist"):
        subprocess.run([sys.executable, "-B", "-c", """
import os, ssl
from app.http import make_client, ssl_context
import asyncio
original = os.environ["SSLKEYLOGFILE"]
c = ssl_context()
assert c.keylog_filename is None
assert c.verify_mode == ssl.CERT_REQUIRED and c.check_hostname
assert c.cert_store_stats()["x509_ca"] > 0
asyncio.run(make_client().aclose())
assert os.environ["SSLKEYLOGFILE"] == original
"""], env={**os.environ, "SSLKEYLOGFILE": str(destination)}, check=True, timeout=30)
    assert not list(tmp_path.iterdir())


def test_untrusted_certificate_rejected(tmp_path):
    executable = shutil.which("openssl") or Path("C:/Program Files/Git/usr/bin/openssl.exe")
    if not Path(executable).exists():
        pytest.skip("OpenSSL command unavailable for ephemeral self-signed certificate")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run([str(executable), "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", str(key), "-out", str(cert), "-days", "1", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True, timeout=30)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert, key)
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    client = ssl_context().wrap_bio(incoming, outgoing, server_hostname="localhost")
    peer = server.wrap_bio(outgoing, incoming, server_side=True)
    with pytest.raises(ssl.SSLWantReadError):
        client.do_handshake()
    with pytest.raises(ssl.SSLWantReadError):
        peer.do_handshake()
    with pytest.raises(ssl.SSLCertVerificationError):
        client.do_handshake()


def test_stage_messages():
    assert "retrieving sources" in _failure(TimeoutError(), "search")[1]
    assert _failure(ValueError(), "validate")[0] == "report_validation_failed"
    assert _failure(RuntimeError(), "save")[0] == "persistence_failed"
