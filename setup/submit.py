"""Terminal mode: hands the answers to the assistant.

Reads NAME=value lines on standard input, so that the password never shows up
in the list of running programs.
"""

import json
import sys
import urllib.error
import urllib.request

LANG = "en"


def call(path, data):
    with open("/run/setup/cli_token", encoding="utf-8") as handle:
        token = handle.read().strip()
    request = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(data).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    urllib.request.urlopen(request, timeout=90).read()


answers = dict(line.rstrip("\n").split("=", 1) for line in sys.stdin if "=" in line)
LANG = "fr" if answers.get("lang") == "fr" else "en"
try:
    call("/api/install", answers)
except urllib.error.HTTPError as error:
    problem = json.loads(error.read())
    print(problem.get(LANG) or problem.get("error"), file=sys.stderr)
    sys.exit(2)
