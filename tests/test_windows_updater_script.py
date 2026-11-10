from pathlib import Path


def test_windows_silent_updater_is_ascii_safe():
    path = Path(__file__).resolve().parents[1] / "update_windows_silent.ps1"
    data = path.read_bytes()
    assert all(byte < 128 for byte in data), (
        "update_windows_silent.ps1 must remain ASCII-only for Windows PowerShell 5.1 compatibility"
    )


def test_windows_manual_updater_fetches_and_fast_forwards_dev_explicitly():
    path = Path(__file__).resolve().parents[1] / "update_windows.bat"
    text = path.read_text(encoding="utf-8")
    assert "git fetch origin %BRANCH%" in text
    assert "git merge-base --is-ancestor HEAD origin/%BRANCH%" in text
    assert "git pull --ff-only origin %BRANCH%" in text
