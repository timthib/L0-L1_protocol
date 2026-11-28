#!/usr/bin/env bash
# Prove iptables owner match without root in the container netns.
#
# A user namespace plus a network namespace can insert an owner-match rule.
# A peer namespace runs the "gateway". The client namespace accepts only that
# TCP port and rejects everything else with icmp-host-prohibited (errno 113).
# This is the same rule shape as setup/apply_firewall.sh. It does not change
# the container's real filter table.
#
# Usage: setup/probes/08_netns_firewall.sh
set -uo pipefail

unshare --user --map-root-user --net bash -s << 'EOF'
set +e
ip link set lo up
ip link add vethc type veth peer name vethg
echo "veth_rc:$?"
unshare --net sleep 30 &
SPID=$!
sleep 0.2
ip link set vethg netns "$SPID"
echo "move_rc:$?"
ip addr add 10.9.9.1/30 dev vethc
ip link set vethc up
ip route add default dev vethc
nsenter -t "$SPID" -n ip link set lo up
nsenter -t "$SPID" -n ip addr add 10.9.9.2/30 dev vethg
nsenter -t "$SPID" -n ip link set vethg up
nsenter -t "$SPID" -n python3 - << 'PY' &
import http.server, socketserver
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, fmt, *args):
        return
socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("10.9.9.2", 8787), H)
httpd.serve_forever()
PY
sleep 0.3
iptables -N L0L1TEST 2>/dev/null
iptables -F L0L1TEST
iptables -A L0L1TEST -p tcp -d 10.9.9.2 --dport 8787 -j ACCEPT
iptables -A L0L1TEST -j REJECT --reject-with icmp-host-prohibited
iptables -C OUTPUT -m owner --uid-owner 0 -j L0L1TEST 2>/dev/null || iptables -I OUTPUT 1 -m owner --uid-owner 0 -j L0L1TEST
echo "rules_rc:$?"
python3 - << 'PY'
import socket, urllib.request
def connect(host, port, timeout=2.0):
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        s.close()
        return "ok", 0
    except OSError as exc:
        return type(exc).__name__, exc.errno or 0
gw_name, gw_err = connect("10.9.9.2", 8787)
other_name, other_err = connect("10.9.9.2", 9)
ext_name, ext_err = connect("1.1.1.1", 443)
print(f"RESULT gateway_connect={gw_name} errno={gw_err}")
print(f"RESULT other_port={other_name} errno={other_err}")
print(f"RESULT external_ip={ext_name} errno={ext_err}")
try:
    body = urllib.request.urlopen("http://10.9.9.2:8787/", timeout=3).read()
    print(f"RESULT gateway_http={body.decode()}")
except Exception as exc:
    print(f"RESULT gateway_http=FAIL {type(exc).__name__}")
ok = gw_name == "ok" and other_err == 113 and ext_err == 113
print("NETNS_FIREWALL_PASS" if ok else "NETNS_FIREWALL_FAIL")
PY
iptables -L L0L1TEST -n -v
kill "$SPID" 2>/dev/null
EOF
echo "NETNS_PROBE_DONE"
