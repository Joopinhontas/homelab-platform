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
    return json.loads(urllib.request.urlopen(request, timeout=90).read())


answers = dict(line.rstrip("\n").split("=", 1) for line in sys.stdin if "=" in line)
LANG = "fr" if answers.get("lang") == "fr" else "en"
try:
    if not call("/api/folders", answers)["hardlinks"]:
        print(
            "Attention : ces dossiers ne peuvent pas partager les mêmes fichiers. Un film terminé"
            " sera copié, et prendra deux fois sa place tant que le partage dure."
            if LANG == "fr"
            else "Warning: these folders cannot share the same files. A finished movie will be"
            " copied, and take twice its space for as long as it is shared."
        )
    call("/api/install", answers)
except urllib.error.HTTPError as error:
    problem = json.loads(error.read())
    print(problem.get(LANG) or problem.get("error"), file=sys.stderr)
    sys.exit(2)
