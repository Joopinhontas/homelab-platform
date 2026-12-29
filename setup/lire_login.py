"""Runs inside the Lire container: gives its administrator your login.

Lire has no way to choose a password from outside. It receives a hash, in its
own format: your password itself never leaves the memory of the assistant.
"""

import re
import sqlite3
import sys

name, hashed = sys.argv[1].lower(), sys.argv[2]
if not re.fullmatch(r"[a-z0-9_.@ -]{1,64}", name) or not re.fullmatch(r"scrypt\$[0-9a-f]{32}\$[0-9a-f]{64}", hashed):
    sys.exit("refused")
base = sqlite3.connect("/state/lire.db", timeout=20)
with base:
    base.execute("UPDATE users SET username = ?, pw_hash = ? WHERE id = (SELECT MIN(id) FROM users WHERE role = 'admin')", (name, hashed))
