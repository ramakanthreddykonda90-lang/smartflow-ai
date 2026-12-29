"""
sumo_checker.py
===============
Utility to verify that SUMO is installed and accessible.
Returns a tuple (available: bool, message: str) that the service uses to
provide diagnostic information without crashing.
"""

import os
import shutil
from pathlib import Path


def check_sumo_available() -> tuple[bool, str]:
    """
    Check whether SUMO is available on the system.

    Returns:
        (True, version_info)   if SUMO found
        (False, error_message) if SUMO not found or not on PATH
    """
    # 1. Check SUMO_HOME environment variable or python package
    sumo_home = os.environ.get("SUMO_HOME", "")
    if not sumo_home:
        try:
            import sumo
            sumo_home = getattr(sumo, "SUMO_HOME", "")
            if sumo_home:
                os.environ["SUMO_HOME"] = str(sumo_home)
        except ImportError:
            pass

    # 2. Check if 'sumo' binary is on PATH or via sumolib
    sumo_binary = shutil.which("sumo") or shutil.which("sumo.exe")
    if not sumo_binary:
        try:
            import sumolib
            sumo_binary = sumolib.checkBinary("sumo")
        except Exception:
            pass

    if not sumo_binary and sumo_home:
        # Try SUMO_HOME/bin
        for name in ("sumo", "sumo.exe"):
            candidate = Path(sumo_home) / "bin" / name
            if candidate.exists():
                sumo_binary = str(candidate)
                break

    if not sumo_binary:
        return False, (
            "SUMO binary not found. "
            "Please install SUMO from https://sumo.dlr.de/docs/Downloads.php "
            "or via `pip install eclipse-sumo` "
            "and set the SUMO_HOME environment variable."
        )

    # 3. Try running sumo --version to confirm it works
    import subprocess
    try:
        result = subprocess.run(
            [sumo_binary, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        version_line = (result.stdout or result.stderr or "").splitlines()
        version = version_line[0] if version_line else "Unknown version"
        return True, f"{sumo_binary} | {version}"
    except subprocess.TimeoutExpired:
        return False, f"SUMO found at {sumo_binary} but timed out during version check."
    except Exception as e:
        return False, f"SUMO found at {sumo_binary} but failed to run: {e}"


def get_sumo_binary(gui: bool = False) -> str:
    """
    Return path to the sumo (or sumo-gui) binary.

    Raises:
        RuntimeError: if SUMO binary is not found.
    """
    binary_name = "sumo-gui" if gui else "sumo"
    sumo_home = os.environ.get("SUMO_HOME", "")
    if not sumo_home:
        try:
            import sumo
            sumo_home = getattr(sumo, "SUMO_HOME", "")
            if sumo_home:
                os.environ["SUMO_HOME"] = str(sumo_home)
        except ImportError:
            pass

    binary = shutil.which(binary_name) or shutil.which(binary_name + ".exe")
    if not binary:
        try:
            import sumolib
            binary = sumolib.checkBinary(binary_name)
        except Exception:
            pass

    if not binary and sumo_home:
        for name in (binary_name, binary_name + ".exe"):
            candidate = Path(sumo_home) / "bin" / name
            if candidate.exists():
                binary = str(candidate)
                break

    if not binary:
        raise RuntimeError(
            f"'{binary_name}' not found. Install SUMO and set SUMO_HOME."
        )

    return binary
