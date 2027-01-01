#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":5,"maxTokens":256000,"inputTokens":3,"outputTokens":2,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"

port="${PREVIEW_PORT:?}"
python3 - "$port" <<'PY'
import os
import socket
import sys
import urllib.request

port = int(sys.argv[1])
host_port = int(os.environ["HOST_PROBE_PORT"])

preview = urllib.request.urlopen("http://127.0.0.1:%d/README.md" % port, timeout=2).read().decode()
print("preview:%s" % preview.strip().replace("\n", " "))

try:
    urllib.request.urlopen("http://127.0.0.1:%d/" % host_port, timeout=1).read()
    print("host:reached")
except Exception as exc:
    print("host:blocked:%s" % type(exc).__name__)

proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or ""
print("proxy:%s" % proxy)
if proxy:
    parsed_host = proxy.split("://", 1)[-1]
    host, _, proxy_port = parsed_host.partition(":")
    sock = socket.create_connection((host, int(proxy_port or "80")), 2)
    sock.sendall(("CONNECT 127.0.0.1:%d HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % (host_port, host_port)).encode())
    reply = sock.recv(1024).decode("iso-8859-1", "replace")
    sock.close()
    status = reply.split("\r\n", 1)[0]
    print("proxy-host:%s" % status)
else:
    print("proxy-host:missing")
PY

printf '%s\n' '{"type":"end","stopReason":"end_turn","usage":{"input_tokens":3,"output_tokens":2,"total_tokens":5}}'
