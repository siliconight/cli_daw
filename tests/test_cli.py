import subprocess

from cli_daw import engine
from cli_daw.cli import clean, main


def test_doctor(daw):
    code, out = daw("doctor")
    checks = {c["check"]: c for c in out["result"]["checks"]}
    assert code == 0 and checks["Audio engine"]["state"] == "ok"


def test_doctor_without_engine(daw, monkeypatch, tmp_path):
    monkeypatch.setenv("CLI_DAW_BIN", str(tmp_path))
    code, out = daw("doctor")
    checks = {c["check"]: c for c in out["result"]["checks"]}
    assert (code, out["status"]) == (4, "blocked")
    assert checks["Audio engine"]["state"] == "problem" and checks["Audio engine"]["fix"]


def test_errors_are_plain_and_go_to_stderr(capsys):
    assert main(["plugins", "inspect", "Nope"]) == 4
    captured = capsys.readouterr()
    assert captured.out == "" and "not installed" in captured.err and "Traceback" not in captured.err


def test_terminal_control_characters_are_removed():
    assert clean("a\x1b[31mb\u202e\nc") == "a[31mbc"


def test_engine_rejects_bad_requests():
    for request in (b"", b"{", b"[]", b'{"protocol":1,"command":"nope","params":{}}',
                    b'{"protocol":99,"command":"hello","params":{}}',
                    b'{"protocol":1,"command":"render","params":{"sample_rate":"x"}}'):
        done = subprocess.run([str(engine.engine_path())], input=request, capture_output=True, timeout=20)
        assert done.returncode == 1 and b'"ok":false' in done.stdout
