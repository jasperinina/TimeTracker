"""Только чтение: доступ к согласованным публичным тестовым доменам."""

import socket
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
print("System proxy schemes:", sorted(urllib.request.getproxies()))
for host in ("example.com", "example.org"):
    print("DOMAIN", host, flush=True)
    try:
        print("DNS", sorted({p[4][0] for p in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}))
    except OSError as exc:
        print("DNS error", type(exc).__name__, str(exc))
    for scheme, mode in (("https", "direct"), ("https", "system"), ("http", "direct")):
        opener = (urllib.request.build_opener(urllib.request.ProxyHandler({}))
                  if mode == "direct" else urllib.request.build_opener())
        try:
            with opener.open(f"{scheme}://{host}/", timeout=6) as response:
                print(scheme, mode, "OK", response.status, flush=True)
        except OSError as exc:
            print(scheme, mode, type(exc).__name__, str(exc), flush=True)
