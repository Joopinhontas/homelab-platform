"""Creates your account in Grafana, from the terminal: ./install.sh --monitoring

Your login and password come through a pipe, one per line: they never show up in
the list of running programs, and nothing is written down. The dashboard does
the same thing when you use its button.
"""

import sys
import time

import links
import monitoring
import store
from dashboard import Door


def main():
    username, password = sys.stdin.readline().rstrip("\n"), sys.stdin.readline().rstrip("\n")
    if sys.argv[1:] == ["check"]:
        answer = Door().check(username, password)
        print(answer)
        return 0 if answer == "ok" else 1
    if not monitoring.opening():
        return 1
    try:
        links.connect("grafana", username, password, None, None)
        good, why = True, ""
    except Exception as error:  # the job says what to do next
        good, why = False, str(getattr(error, "fr", "") or type(error).__name__).replace(password, "***")[:300]
    done = store.load("shown/linked.json", {})
    done["grafana"] = {"ok": good, "why": why, "when": int(time.time())}
    store.save("shown/linked.json", done)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
