"""Claude Code kancası: olayı yerel 3D ofis sunucusuna iletir.

Ofis kapalıysa sessizce çıkar; Claude Code'un çalışmasını asla durdurmaz ve ekrana bir şey yazmaz.
Adres değiştirmek için: OFIS_URL=http://127.0.0.1:8000
"""
import os
import sys
import urllib.request


def main() -> None:
    try:
        data = sys.stdin.buffer.read()
        url = os.environ.get("OFIS_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/hook"
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=1.5).read()
    except Exception:
        pass


main()
sys.exit(0)
