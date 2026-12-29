"""
generate_network.py
===================
Generates the SUMO network file (intersection.net.xml) from the node and edge
XML source files using SUMO's netconvert tool.

Usage (from project root):
    python simulation/tools/generate_network.py

Requirements:
    - SUMO must be installed and SUMO_HOME environment variable must be set.
    - netconvert must be on the PATH or SUMO_HOME/bin must be on the PATH.

Output:
    simulation/network/intersection.net.xml
"""
import subprocess
import sys
import os
from pathlib import Path


def get_sumo_home() -> Path | None:
    """Return SUMO_HOME path or None if not set."""
    sumo_home = os.environ.get("SUMO_HOME")
    if not sumo_home:
        try:
            import sumo
            sumo_home = getattr(sumo, "SUMO_HOME", None)
            if sumo_home:
                os.environ["SUMO_HOME"] = str(sumo_home)
        except ImportError:
            pass
    if sumo_home:
        return Path(sumo_home)
    return None


def find_netconvert() -> str:
    """Find netconvert binary. Raises RuntimeError if not found."""
    # Try PATH first
    import shutil
    nc = shutil.which("netconvert") or shutil.which("netconvert.exe")
    if nc:
        return nc

    # Try sumolib
    try:
        import sumolib
        nc = sumolib.checkBinary("netconvert")
        if nc:
            return nc
    except Exception:
        pass

    # Try SUMO_HOME/bin
    sumo_home = get_sumo_home()
    if sumo_home:
        candidate = sumo_home / "bin" / "netconvert.exe"
        if candidate.exists():
            return str(candidate)
        candidate = sumo_home / "bin" / "netconvert"
        if candidate.exists():
            return str(candidate)

    raise RuntimeError(
        "netconvert not found. Please install SUMO and set SUMO_HOME, "
        "or install eclipse-sumo via pip.\n"
        "Download SUMO: https://sumo.dlr.de/docs/Downloads.php"
    )


def generate_network():
    """Run netconvert to generate intersection.net.xml."""
    script_dir = Path(__file__).parent
    network_dir = script_dir.parent / "network"

    node_file = network_dir / "intersection.nod.xml"
    edge_file = network_dir / "intersection.edg.xml"
    tll_file = network_dir / "intersection.tll.xml"
    output_file = network_dir / "intersection.net.xml"

    if not node_file.exists():
        print(f"ERROR: Node file not found: {node_file}", file=sys.stderr)
        sys.exit(1)

    if not edge_file.exists():
        print(f"ERROR: Edge file not found: {edge_file}", file=sys.stderr)
        sys.exit(1)

    try:
        netconvert = find_netconvert()
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    cmd = [
        netconvert,
        "--node-files", str(node_file),
        "--edge-files", str(edge_file),
        "--output-file", str(output_file),
        "--no-internal-links", "false",
        "--junctions.join", "false",
        "--tls.default-type", "static",
        "--verbose",
    ]

    if tll_file.exists():
        cmd.extend(["--tllogic-files", str(tll_file)])
    else:
        cmd.extend(["--tls.cycle.time", "90"])

    print("Running netconvert...")
    print(f"Command: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=False)

    if result.returncode == 0:
        print(f"\n[OK] Network generated: {output_file}")
    else:
        print(f"\n[ERROR] netconvert failed with exit code {result.returncode}", file=sys.stderr)
        sys.exit(result.returncode)


if __name__ == "__main__":
    generate_network()
