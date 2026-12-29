"""Ansible runs in a container and acts on the computer that runs Docker.

Every command goes through nsenter, into the first process of the computer. The
container needs --privileged and --pid=host: scripts/ansible.sh starts it.
"""

import subprocess

from ansible.errors import AnsibleConnectionFailure, AnsibleFileNotFound
from ansible.plugins.connection import ConnectionBase

DOCUMENTATION = """
name: this_computer
short_description: act on the computer that runs this container
description: Enters the namespaces of process 1 with nsenter.
options: {}
"""

ENTER = ["nsenter", "-t", "1", "-m", "-u", "-i", "-n", "-p", "--"]


class Connection(ConnectionBase):
    transport = "this_computer"
    has_pipelining = True

    def _connect(self):
        self._connected = True
        return self

    def _enter(self, command, given=None):
        done = subprocess.run([*ENTER, "/bin/sh", "-c", command], input=given or b"", capture_output=True, check=False)
        return done.returncode, done.stdout, done.stderr

    def exec_command(self, cmd, in_data=None, sudoable=True):
        super().exec_command(cmd, in_data=in_data, sudoable=sudoable)
        return self._enter(cmd, in_data)

    def put_file(self, in_path, out_path):
        super().put_file(in_path, out_path)
        try:
            with open(in_path, "rb") as handle:
                content = handle.read()
        except FileNotFoundError as error:
            raise AnsibleFileNotFound(f"no such file: {in_path}") from error
        code, _, said = self._enter(f"cat > {self._shell.quote(out_path)}", content)
        if code:
            raise AnsibleConnectionFailure(f"could not write {out_path}: {said.decode(errors='replace')}")

    def fetch_file(self, in_path, out_path):
        super().fetch_file(in_path, out_path)
        code, content, said = self._enter(f"cat {self._shell.quote(in_path)}")
        if code:
            raise AnsibleConnectionFailure(f"could not read {in_path}: {said.decode(errors='replace')}")
        with open(out_path, "wb") as handle:
            handle.write(content)

    def close(self):
        self._connected = False
