"""The command line as a terminal or the interface uses it: texts, exit codes, secrets."""

import hashlib
import os
import struct
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
from conftest import APP_SECRET

from darkcad.domain.access import Login
from darkcad.domain.report import Result, RuleResult
from darkcad.services import projects, release
from darkcad.state import access
from darkcad.store import files, layout, protection

REJECTED = 3
USAGE = 2


def darkcad(*arguments: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "darkcad", *arguments],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def ok(*arguments: str, stdin: str = "") -> str:
    done = darkcad(*arguments, stdin=stdin)
    assert done.returncode == 0, done.stderr
    assert done.stderr == ""
    return done.stdout


def refused(code: str, *arguments: str, stdin: str = "") -> str:
    done = darkcad(*arguments, stdin=stdin)
    assert done.returncode == REJECTED, (done.stdout, done.stderr)
    assert done.stdout == ""
    assert done.stderr.startswith(f"Abgelehnt ({code}): ")
    return done.stderr


def version_of(*arguments: str) -> str:
    return ok(*arguments).split("Version: ")[1].split()[0]


def test_projects_rules_and_history_from_a_terminal(ablage: Path) -> None:
    assert ok("projekte") == ""
    created = ok(
        "projekt-anlegen", "--rubrik", "Blech", "--name", " Winkel links ", "--anfrage", "t-000001"
    )
    assert created.splitlines() == [
        "Angelegt: Projects/Blech/1_Winkel-links/Rev1.0/",
        "Ergebnis: Projects/Blech/1_Winkel-links",
    ]
    # The same request once more: the same answer, no second project.
    assert (
        ok(
            "projekt-anlegen",
            "--rubrik",
            "Blech",
            "--name",
            " Winkel links ",
            "--anfrage",
            "t-000001",
        )
        == created
    )
    listed = ok("projekte").splitlines()
    assert listed[0] == "1  Blech  Winkel-links"
    assert listed[1].startswith("    Rev1.0  offen  geändert ")
    assert len(listed) == 2

    seen = version_of("regeln", "--rubrik", "Blech")
    ok(
        "regel-hinzufuegen",
        "--rubrik",
        "Blech",
        "--text",
        "Immer Messing.",
        "--anfrage",
        "t-000002",
        "--erwartet",
        seen,
    )
    late = ["--rubrik", "Blech", "--text", "Zu spät.", "--anfrage", "t-000003", "--erwartet", seen]
    stale = refused("version-conflict", "regel-hinzufuegen", *late)
    assert "Rules/Blech.md" in stale
    seen = version_of("regeln", "--rubrik", "Blech")
    ok(
        "regel-aendern",
        "--rubrik",
        "Blech",
        "--nummer",
        "1",
        "--text",
        "Immer Kupfer.",
        "--anfrage",
        "t-000004",
        "--erwartet",
        seen,
    )
    assert ok("regeln", "--rubrik", "Blech").splitlines()[1:] == ["1. Immer Kupfer."]
    seen = version_of("regeln", "--rubrik", "Blech")
    ok(
        "regel-loeschen",
        "--rubrik",
        "Blech",
        "--nummer",
        "1",
        "--anfrage",
        "t-000005",
        "--erwartet",
        seen,
    )
    assert ok("regeln", "--rubrik", "Blech").splitlines()[1:] == []
    ok("regeln", "--zeichnungen")
    ok("regeln", "--projekt", "1")

    ok("revision-anlegen", "1", "--anfrage", "t-000006")
    assert "Rev2.0" in ok("projekte")
    assert ok("projekt", "1").splitlines()[0] == "1_Winkel-links_Rev2.0"
    state = ok("projekt", "1", "--revision", "1").splitlines()
    assert state[0] == "1_Winkel-links_Rev1.0"
    assert state[2:] == ["Gesperrt: nein", "Prüfbericht: keiner", "Ausgaben: keine"]
    history = ok("historie", "1").splitlines()
    assert history[0].endswith(" · Herkunft · DarkCAD")
    assert ok("historie", "1", "--revision", "1") == ""


def test_what_is_refused_ends_with_its_code_and_a_plain_text(ablage: Path) -> None:
    refused("unknown-project", "projekt", "7")
    refused(
        "unknown-rubrik",
        "projekt-anlegen",
        "--rubrik",
        "Guss",
        "--name",
        "x",
        "--anfrage",
        "t-000001",
    )
    refused(
        "name-missing",
        "projekt-anlegen",
        "--rubrik",
        "Blech",
        "--name",
        " ",
        "--anfrage",
        "t-000002",
    )
    refused(
        "request-id-invalid",
        "projekt-anlegen",
        "--rubrik",
        "Blech",
        "--name",
        "x",
        "--anfrage",
        "kurz",
    )
    ok("projekt-anlegen", "--rubrik", "Blech", "--name", "x", "--anfrage", "t-000003")
    refused(
        "request-reused",
        "projekt-anlegen",
        "--rubrik",
        "Blech",
        "--name",
        "y",
        "--anfrage",
        "t-000003",
    )
    # A command line that cannot be read is no rejection of the core.
    assert darkcad("regel-hinzufuegen", "--rubrik", "Blech").returncode == USAGE
    assert darkcad("sperren", "1", "--geheimnis", APP_SECRET).returncode == USAGE


def test_without_the_storage_folder_the_command_says_so(
    ablage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DARKCAD_ABLAGE", str(ablage / "fehlt"))
    assert "fehlt" in refused("storage-unavailable", "projekte")


def test_app_data_of_a_newer_version_is_refused(ablage: Path) -> None:
    ok("projekte")
    files.write(ablage.parent / "app-data" / "format", b"2")
    told = refused("newer-app-data", "projekte")
    assert "neueren Version" in told
    assert "aktualisieren" in told


@pytest.mark.skipif(not protection.SUPPORTED, reason="CAD Lock comes with the Windows version")
def test_cad_lock_and_unlocking_take_their_secrets_from_the_standard_input(
    ablage: Path, running_app: str
) -> None:
    ok("projekt-anlegen", "--rubrik", "Blech", "--name", "Winkel", "--anfrage", "t-000001")
    revision = projects.find(1)
    files.write(layout.model_file(ablage, revision), b"modell")
    seen = release.state(revision).version
    lock = ["sperren", "1", "--anfrage", "t-000002", "--erwartet", seen]
    refused("report-required", *lock, stdin=f"{running_app}\n")
    release.report(revision, "Prüfer", [], datetime.now().astimezone())
    lock[3] = "t-000003"
    refused("app-required", *lock)
    lock[3] = "t-000004"
    refused("app-required", *lock, stdin="geraten\n")
    lock[3] = "t-000005"
    assert "CAD Lock: 1_Winkel_Rev1.0" in ok(*lock, stdin=f"{running_app}\n")
    assert ok("projekt", "1").splitlines()[2:] == [
        "Gesperrt: ja",
        "Prüfbericht: gültig",
        "Ausgaben: aktuell",
    ]
    assert "Rev1.0  gesperrt" in ok("projekte")

    seen = version_of("projekt", "1")
    unlock = ["entsperren", "1", "--anfrage", "t-000006", "--erwartet", seen]
    refused("wrong-credentials", *unlock, stdin=f"{running_app}\nadmin\ngeraten-123\n")
    unlock[3] = "t-000007"
    refused("app-required", *unlock, stdin="geraten\nadmin\nadmin\n")
    unlock[3] = "t-000008"
    assert "Entsperren: 1_Winkel_Rev1.0" in ok(*unlock, stdin=f"{running_app}\nadmin\nadmin\n")
    assert ok("projekt", "1").splitlines()[2] == "Gesperrt: nein"
    kinds = [line.split(" · ")[1] for line in ok("historie", "1").splitlines() if " · " in line]
    assert kinds == ["Prüfbericht", "CAD Lock", "Entsperrt"]


def test_user_and_password_are_changed_over_the_standard_input(ablage: Path) -> None:
    refused("wrong-credentials", "zugang-aendern", stdin="admin\nfalsch\nchef\nneu\n")
    assert "geändert" in ok("zugang-aendern", stdin="admin\nadmin\nchef\nneues Passwort\n")
    assert access.credentials().match(Login("chef", "neues Passwort"))


def test_the_service_makes_the_secret_of_its_app_count_while_it_runs(ablage: Path) -> None:
    fingerprint = hashlib.sha256(APP_SECRET.encode()).hexdigest()
    env = {**os.environ, "DARKCAD_APP_SECRET_SHA256": fingerprint}
    command = [sys.executable, "-m", "darkcad", "dienst"]
    assert not access.is_running_app(APP_SECRET)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as app:
        assert app.stdout is not None
        assert app.stdin is not None
        (length,) = struct.unpack(">I", app.stdout.read(4))
        app.stdout.read(length)
        assert access.is_running_app(APP_SECRET)
        app.stdin.close()
        assert app.wait(timeout=15) == 0
    assert not access.is_running_app(APP_SECRET)


def test_a_result_enum_reads_as_the_report_writes_it() -> None:
    assert [r.value for r in Result] == ["erfüllt", "nicht erfüllt", "nicht prüfbar"]
    assert RuleResult("Projekt", 1, Result.NOT_CHECKABLE, "x").measured == ""
