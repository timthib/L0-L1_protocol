"""One 5-token call through the loopback gateway. Prints the HTTP status (200 = the API answers)."""
import json, sys, urllib.error, urllib.request

body = {"model": "deepseek-v4-flash-0731", "messages": [{"role": "user", "content": "Reply OK"}],
        "max_tokens": 5, "enable_thinking": False}
req = urllib.request.Request("http://127.0.0.1:8787/v1/chat/completions", json.dumps(body).encode(),
                             {"Content-Type": "application/json", "X-Run-Id": "billing-check"})
try:
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        print(r.status)
except urllib.error.HTTPError as e:
    print(e.code); print(e.read()[:300], file=sys.stderr)
except Exception as e:
    print("000"); print(repr(e), file=sys.stderr)
