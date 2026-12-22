"""Construct a minimal child environment for offline PowerShell tests.

This is defense in depth, not process/network isolation. Use a trusted pwsh
installation and a separate disposable account/container with no credentials.
"""
import os
from pathlib import Path, PureWindowsPath


# Evaluated after the fake oc definition and before extracting/executing a lab.
MOCK_COMMAND_GUARD = (
    "if ((Get-Command -Name oc -ErrorAction Stop).CommandType -ne 'Function') "
    "{ throw 'STOP: oc did not resolve to the session mock function' }"
)


def powershell_test_environment(home, pwsh, *, windows=None, parent=None):
    """Allowlist process configuration; never copy the parent environment.

    windows and parent allow a source-side test of Windows assembly-startup
    requirements without needing a Windows or PowerShell runtime.
    """
    home = str(Path(home).resolve())
    pwsh = Path(pwsh).resolve()
    env = {
        # Launch the interpreter by absolute path. The mock is a function,
        # so neither the parent PATH nor a directory with native oc is needed.
        "PATH": home,
        "HOME": home,
        "USERPROFILE": home,
        "TMPDIR": home,
        "TMP": home,
        "TEMP": home,
        "APPDATA": home,
        "LOCALAPPDATA": home,
        "XDG_CONFIG_HOME": home,
        "XDG_DATA_HOME": home,
        "XDG_CACHE_HOME": home,
        "PSModulePath": str(pwsh.parent / "Modules"),
        "POWERSHELL_TELEMETRY_OPTOUT": "1",
        "POWERSHELL_UPDATECHECK": "Off",
    }
    windows = os.name == "nt" if windows is None else windows
    if windows:
        parent = os.environ if parent is None else parent
        # Python's subprocess documentation requires a valid SystemRoot for
        # Windows side-by-side assemblies. Preserve only this OS setting.
        root = next((v for k, v in parent.items()
                     if k.casefold() == "systemroot"), "")
        if not root or not PureWindowsPath(root).is_absolute():
            raise RuntimeError("PowerShell test requires an absolute Windows SystemRoot")
        if os.name == "nt" and not Path(root).is_dir():
            raise RuntimeError("PowerShell test requires an existing Windows SystemRoot")
        env["SystemRoot"] = root
    return env
