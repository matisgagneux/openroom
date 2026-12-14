"""Refusing stand-ins for the commands a reset could reach (spec 2026-12-14 system reset): put first on PATH for every test of the reset,
so that a test that forgot to fake one fails loudly instead of acting on the machine it runs on. The reset's code runs every command
through the helper's runner, which the tests replace; these are the second line."""

import os
import stat

import pytest

REFUSED = ("sudo", "systemctl", "reboot", "shutdown", "poweroff", "halt", "apt", "apt-get", "dpkg", "dpkg-query", "rm", "nmcli",
           "timedatectl", "journalctl", "runuser")
EXIT = 97


@pytest.fixture(autouse=True)
def refusing_path(tmp_path_factory, monkeypatch):
    folder = tmp_path_factory.mktemp("refuse")
    for command in REFUSED:
        script = folder / command
        script.write_text(f'#!/bin/sh\necho "refused during tests: {command} $*" >&2\nexit {EXIT}\n')
        script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ.get('PATH', '')}")
    return folder
