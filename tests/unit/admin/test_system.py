"""The system update jobs of the root helper (spec 2026-12-14 automatic system updates) against a fake machine: a temporary folder stands
in for /etc/openroom, /var/lib/openroom, /run/reboot-required and the boot id, and a fake apt for apt-get and dpkg (each command is
answered with the progress lines, the printed lines and the exit code a test gives it). No test here runs apt, dpkg, systemctl or a
reboot; the one real command run is a Python of this test's own, to hold the progress pipe's plumbing."""

import getpass
import grp
import os
import sys

import pytest

from openroom.admin import system
from openroom.admin.jobs import SYSTEM_UNDER_WAY, UPDATE_UNDER_WAY, Host, JobError, Jobs, Paths
from openroom.admin.system import (APT_ENV, LISTS, REPAIR, SIMULATE, STATUS_FD, UPGRADE, needs_reboot, overall, parse_status_line,
                                   simulated, stream_command)

BOOT = "5f0c3f5e-0000-4000-8000-000000000001"


class FakeApt:
    """apt-get and dpkg: `answers` maps a step (repair, lists, simulate, upgrade) to (status lines, printed lines, exit code)."""

    def __init__(self):
        self.calls = []
        self.answers = {"repair": ([], [], 0), "lists": (["dlstatus:1:50:Retrieving file 1 of 2", "dlstatus:2:100:Done"], [], 0),
                        "simulate": ([], ["NOTE: This is only a simulation!", "Inst libc6 [2.41-11] (2.41-12 Debian:13.2/stable [amd64])",
                                          "Inst curl [8.14.1-2] (8.14.1-3 Debian:13.2/stable [amd64])",
                                          "Conf libc6 (2.41-12 Debian:13.2/stable [amd64])"], 0),
                        "upgrade": (["dlstatus:1:0:Retrieving file 1 of 2", "dlstatus:2:100:Retrieving file 2 of 2",
                                     "pmstatus:libc6:amd64:20:Preparing libc6 (amd64)", "pmstatus:dpkg-exec:50:Running dpkg",
                                     "pmstatus:curl:amd64:80:Unpacking curl (amd64)", "pmstatus:curl:amd64:100:Installed curl (amd64)"],
                                    ["Setting up curl (8.14.1-3) ..."], 0)}
        self.during = None       # called in the middle of the upgrade: a test looks at the status there

    @staticmethod
    def step(args):
        if args == REPAIR:
            return "repair"
        if args == LISTS:
            return "lists"
        if args == SIMULATE:
            return "simulate"
        if args == UPGRADE:
            return "upgrade"
        raise AssertionError(f"an unexpected command: {args}")

    def __call__(self, args, on_status, on_output, timeout):
        step = self.step(args)
        self.calls.append(step)
        statuses, printed, code = self.answers[step]
        for n, line in enumerate(statuses):
            on_status(line)
            if step == "upgrade" and n == 3 and self.during is not None:
                self.during()
        for line in printed:
            on_output(line)
        return code, "\n".join(printed)


@pytest.fixture
def paths(tmp_path):
    p = Paths(config_dir=tmp_path / "etc", data_dir=tmp_path / "var", media_root=tmp_path / "media", install_dir=tmp_path / "opt",
              reboot_flag=tmp_path / "run" / "reboot-required", boot_id=tmp_path / "boot_id")
    for folder in (p.config_dir, p.data_dir, p.media_root, p.install_dir, p.reboot_flag.parent):
        folder.mkdir()
    p.boot_id.write_text(BOOT + "\n")
    return p


def machine(paths, background=None):
    apt, ran = FakeApt(), []
    host = Host(paths=paths, run=lambda args: ran.append(args) or (0, ""), owner=getpass.getuser(),
                group=grp.getgrgid(os.getgid()).gr_name, background=background or (lambda work: work()), stream=apt, sleep=lambda s: None)
    return Jobs(host), apt, ran


# --- apt's progress lines


def test_a_progress_line_is_read_with_its_package_its_percent_and_its_words():
    assert parse_status_line("pmstatus:libc6:amd64:42.5:Unpacking libc6 (amd64)") == ("pmstatus", "libc6", 42.5, "Unpacking libc6 (amd64)")
    assert parse_status_line("pmstatus:dpkg-exec:0:Running dpkg") == ("pmstatus", "dpkg-exec", 0.0, "Running dpkg")
    assert parse_status_line("dlstatus:3:12.0000:Retrieving file 3 of 9") == ("dlstatus", "3", 12.0, "Retrieving file 3 of 9")
    assert parse_status_line("pmerror:libfoo:amd64:30:subprocess failed: code 1") == ("pmerror", "libfoo", 30.0, "subprocess failed: code 1")
    assert parse_status_line("media-change: insert the disc") == ("media-change", "", None, "insert the disc")
    assert parse_status_line("pmstatus:curl:150:over the top")[2] == 100.0


@pytest.mark.parametrize("line", ["", "Get:1 http://deb.debian.org trixie InRelease", "dlstatus:1:not a number:x", "pmstatus:x", "E: oops"])
def test_a_line_that_is_not_progress_is_none(line):
    assert parse_status_line(line) is None


def test_the_steps_make_one_bar_from_0_to_100():
    assert overall("upgrade", "lists", 0) == 2 and overall("upgrade", "lists", 100) == 10
    assert overall("upgrade", "download", 50) == 25
    assert overall("upgrade", "install", 0) == 40 and overall("upgrade", "install", 50) == 70 and overall("upgrade", "install", 100) == 100
    assert overall("check", "lists", 50) == 50 and overall("check", "simulate", None) == 95


def test_the_simulation_lists_the_packages_it_would_install():
    assert simulated(FakeApt().answers["simulate"][1]) == ["libc6", "curl"]
    assert simulated(["NOTE: This is only a simulation!", "0 upgraded, 0 newly installed"]) == []


# --- the restart an update needs


def test_a_restart_is_needed_for_the_kernel_the_c_library_and_systemd_and_for_the_systems_mark():
    assert needs_reboot(False, [], ["curl", "vim"]) == []
    assert needs_reboot(False, [], ["curl", "linux-image-6.12.48+deb13-amd64", "libc6", "systemd"]) == [
        "linux-image-6.12.48+deb13-amd64", "libc6", "systemd"]
    assert needs_reboot(False, [], ["raspberrypi-kernel", "linux-image-rpi-v8"]) == ["raspberrypi-kernel", "linux-image-rpi-v8"]
    assert needs_reboot(True, [], ["curl"]) == ["the system"]
    assert needs_reboot(True, ["linux-image-amd64"], ["libc6"]) == ["linux-image-amd64", "libc6"]
    assert needs_reboot(False, [], ["curl"], ["libc6"]) == ["libc6"]      # what an earlier upgrade of this boot needed it for


# --- the commands


def test_the_commands_are_fixed_unattended_and_keep_the_config_files_a_person_changed():
    assert REPAIR == ["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"]
    assert LISTS[0] == "apt-get" and LISTS[-1] == "update" and f"APT::Status-Fd={STATUS_FD}" in LISTS
    assert SIMULATE == ["apt-get", "-q", "--simulate", "--with-new-pkgs", "upgrade"]
    assert UPGRADE[:3] == ["apt-get", "-q", "-y"] and UPGRADE[-2:] == ["--with-new-pkgs", "upgrade"]
    for option in ("Dpkg::Options::=--force-confdef", "Dpkg::Options::=--force-confold", f"APT::Status-Fd={STATUS_FD}"):
        assert option in UPGRADE, option
    assert "dist-upgrade" not in UPGRADE and "full-upgrade" not in UPGRADE and "autoremove" not in UPGRADE   # never removes a package
    assert APT_ENV["DEBIAN_FRONTEND"] == "noninteractive" and APT_ENV["NEEDRESTART_MODE"] == "l"


def test_stream_command_reads_the_progress_pipe_and_the_output_as_they_come():
    """The plumbing, with a Python of the test's own in apt's place: it writes a progress line to the pipe it is named, and prints."""
    program = ("import os, sys\n"
               "os.write(int(sys.argv[1]), b'pmstatus:curl:amd64:50:Unpacking curl\\n')\n"
               "print('Setting up curl'); print(os.environ['DEBIAN_FRONTEND'])\n"
               "os.write(int(sys.argv[1]), b'pmstatus:curl:amd64:100:Installed curl')\n")
    statuses, printed = [], []
    code, tail = stream_command([sys.executable, "-c", program, STATUS_FD], statuses.append, printed.append, timeout=30)
    assert code == 0
    assert statuses == ["pmstatus:curl:amd64:50:Unpacking curl", "pmstatus:curl:amd64:100:Installed curl"]
    assert printed == ["Setting up curl", "noninteractive"] and tail == "Setting up curl\nnoninteractive"


def test_stream_command_gives_up_after_its_time_and_says_a_missing_command():
    code, words = stream_command([sys.executable, "-c", "import time; time.sleep(30)"], print, print, timeout=0.5)
    assert code == 124 and "timed out" in words
    assert stream_command(["/nonexistent/apt-get"], print, print, timeout=5)[0] == 127


# --- the jobs


def test_the_jobs_are_in_the_helpers_table_and_take_no_argument(paths):
    jobs, apt, _ = machine(paths)
    for name in ("system_status", "system_check", "system_upgrade"):
        assert name in jobs.table
        with pytest.raises(JobError, match="does not take"):
            jobs.table[name]({"package": "bash"})
    assert apt.calls == []


def test_before_any_run_the_status_says_none(paths):
    jobs, *_ = machine(paths)
    assert jobs.table["system_status"]({}) == {"state": "none", "reboot_required": False, "reboot_why": []}


def test_a_check_counts_the_updates_and_installs_nothing(paths):
    jobs, apt, ran = machine(paths)
    assert jobs.table["system_check"]({}) == {"checking": True}
    assert apt.calls == ["repair", "lists", "simulate"]
    status = jobs.table["system_status"]({})
    assert status["state"] == "checked" and status["available"] == 2 and status["packages"] == ["libc6", "curl"]
    assert status["reboot_required"] is False and ran == []


def test_an_upgrade_installs_with_its_progress_and_says_a_restart_is_needed(paths):
    jobs, apt, ran = machine(paths)
    seen = []
    apt.during = lambda: seen.append(jobs.table["system_status"]({}))
    assert jobs.table["system_upgrade"]({}) == {"updating": True}
    assert apt.calls == ["repair", "lists", "simulate", "upgrade"]
    # In the middle of the install: the bar between 40 and 100, its words, the state under way
    assert seen[0]["state"] == "updating" and seen[0]["step"] == "install" and 40 < seen[0]["percent"] < 100
    status = jobs.table["system_status"]({})
    assert status["state"] == "done" and status["upgraded"] == 2 and "percent" not in status
    assert status["reboot_required"] is True and status["reboot_why"] == ["libc6"]   # the C library: a restart brings it into use
    assert ran == []   # nothing rebooted: the room asks for that when it is idle


def test_the_restart_needed_is_forgotten_after_a_restart(paths):
    jobs, *_ = machine(paths)
    jobs.table["system_upgrade"]({})
    assert jobs.table["system_status"]({})["reboot_required"] is True
    paths.boot_id.write_text("another-boot\n")
    assert jobs.table["system_status"]({})["reboot_required"] is False


def test_the_systems_own_mark_says_a_restart_is_needed(paths):
    jobs, *_ = machine(paths)
    paths.reboot_flag.write_text("*** System restart required ***\n")
    paths.reboot_flag.with_name("reboot-required.pkgs").write_text("linux-image-6.8.0-90-generic\n")
    status = jobs.table["system_status"]({})
    assert status["reboot_required"] is True and status["reboot_why"] == ["linux-image-6.8.0-90-generic"]


def test_an_upgrade_with_nothing_to_install_is_done_at_once(paths):
    jobs, apt, _ = machine(paths)
    apt.answers["simulate"] = ([], ["0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded."], 0)
    jobs.table["system_upgrade"]({})
    assert apt.calls == ["repair", "lists", "simulate"]
    status = jobs.table["system_status"]({})
    assert status["state"] == "done" and status["upgraded"] == 0 and status["reboot_required"] is False


def test_a_failed_upgrade_is_finished_by_dpkg_at_once_and_says_why(paths):
    jobs, apt, _ = machine(paths)
    apt.answers["upgrade"] = (["pmstatus:libc6:amd64:20:Preparing libc6", "pmerror:curl:amd64:60:installed curl package post-installation "
                                                                             "script subprocess returned error exit status 1"],
                              ["E: Sub-process /usr/bin/dpkg returned an error code (1)"], 100)
    jobs.table["system_upgrade"]({})
    assert apt.calls == ["repair", "lists", "simulate", "upgrade", "repair"]
    status = jobs.table["system_status"]({})
    assert status["state"] == "failed" and status["interrupted"] is False
    assert status["why"].startswith("The system update did not finish: curl: installed curl package post-installation script")


def test_an_upgrade_dpkg_could_not_finish_is_finished_first_next_time(paths):
    jobs, apt, _ = machine(paths)
    apt.answers["upgrade"] = (FakeApt().answers["upgrade"][0], ["E: Sub-process /usr/bin/dpkg returned an error code (1)"], 100)
    # dpkg answered before the upgrade; after it, it fails too
    apt.during = lambda: apt.answers.update(repair=([], ["dpkg: error processing package curl (--configure):"], 1))
    jobs.table["system_upgrade"]({})
    status = jobs.table["system_status"]({})
    assert status["state"] == "failed" and status["interrupted"] is True
    assert "dpkg --configure -a: dpkg: error processing package curl" in status["why"]
    # Next time dpkg is asked first, and nothing else runs until it has finished
    apt.calls.clear()
    jobs.table["system_check"]({})
    assert apt.calls == ["repair"]
    assert jobs.table["system_status"]({})["why"].startswith("An earlier system update could not be finished (dpkg --configure -a)")
    apt.answers["repair"] = ([], [], 0)
    apt.calls.clear()
    jobs.table["system_check"]({})
    assert apt.calls == ["repair", "lists", "simulate"] and jobs.table["system_status"]({})["state"] == "checked"


def test_lists_that_cannot_be_read_fail_in_apts_words(paths):
    jobs, apt, _ = machine(paths)
    apt.answers["lists"] = ([], ["Err:1 http://deb.debian.org/debian trixie InRelease", "E: Could not get lock /var/lib/apt/lists/lock"],
                            100)
    jobs.table["system_upgrade"]({})
    assert apt.calls == ["repair", "lists"]
    status = jobs.table["system_status"]({})
    assert status["state"] == "failed" and status["why"] == ("The package lists could not be read (apt-get update): E: Could not get "
                                                             "lock /var/lib/apt/lists/lock")


def test_one_run_at_a_time_and_no_reboot_or_software_update_meanwhile(paths):
    queued = []
    jobs, apt, ran = machine(paths, background=queued.append)
    jobs.table["system_upgrade"]({})
    assert jobs.table["system_status"]({})["state"] == "updating"
    for job, args in (("system_upgrade", {}), ("system_check", {}), ("reboot", {}),
                      ("update", {"commit": "b" * 40})):
        with pytest.raises(JobError, match=SYSTEM_UNDER_WAY):
            jobs.table[job](args)
    queued.pop()()
    assert jobs.table["system_status"]({})["state"] == "done"
    assert ran == []


def test_a_system_update_waits_for_a_software_update(paths):
    jobs, apt, _ = machine(paths)
    jobs._updating = True
    with pytest.raises(JobError, match=UPDATE_UNDER_WAY):
        jobs.table["system_upgrade"]({})
    assert apt.calls == []


def test_a_run_cut_short_is_closed_at_the_helpers_start_and_finished_first_next_time(paths):
    queued = []
    jobs, apt, _ = machine(paths, background=queued.append)
    jobs.table["system_upgrade"]({})          # the helper stops before its work runs (a power cut)
    jobs, apt, _ = machine(paths)
    jobs.resume()
    status = jobs.table["system_status"]({})
    assert status["state"] == "failed" and status["interrupted"] is True and "cut short" in status["why"]
    jobs.table["system_upgrade"]({})
    assert apt.calls[0] == "repair" and jobs.table["system_status"]({})["state"] == "done"


def test_the_helper_that_starts_makes_its_system_jobs_without_touching_the_machine():
    """`python -m openroom.admin --check` and the docs make Jobs() with the real paths: nothing is read or run then."""
    jobs = Jobs()
    assert jobs._host.stream is system.stream_command
    assert jobs._host.paths.reboot_flag.as_posix() == "/run/reboot-required"
