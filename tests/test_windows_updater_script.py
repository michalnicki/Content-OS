from pathlib import Path


def test_windows_silent_updater_is_ascii_safe():
    path = Path(__file__).resolve().parents[1] / "update_windows_silent.ps1"
    data = path.read_bytes()
    assert all(byte < 128 for byte in data), (
        "update_windows_silent.ps1 must remain ASCII-only for Windows PowerShell 5.1 compatibility"
    )
