"""The §10 reference files from a run of the package's OWN offline launcher (R337: CI's results replace the local
capture; the offline-launcher workflow runs this). CI's pytest shards cannot stand in for the launcher: they run with the
MCP extra from a git checkout, so parametrize ids, module skips and skipped nodes differ from a git-less launcher run
(research's seal-4 leg on the 0031 served-date package, 2026-12-06), and a seal check compares like with like.

  offline-results.xml        the launcher's merged JUnit, its bytes unchanged.
  offline-skips.txt          that JUnit's named skip inventory: `classname::name<TAB>reason` per skipped node, the reason
                             the <skipped> message with whitespace folded, in the file's order.
  requirements-resolved.txt  the launcher venv's `pip freeze --all`, the product's own distribution excluded (the product
                             comes from the package's tree/, never from an index).

Usage: offline_ref_files.py <launcher-junit> <venv-python> <out-dir>   (writes all three)
       offline_ref_files.py --skips <junit> <out-file>                (a stage's re-derivation of the inventory)
"""
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def skips(junit: Path) -> str:
    out = []
    for tc in ET.parse(junit).getroot().iter("testcase"):
        s = tc.find("skipped")
        if s is not None:
            reason = " ".join((s.get("message") or s.text or "").split())
            out.append(f"{tc.get('classname')}::{tc.get('name')}\t{reason}\n")
    return "".join(out)


def main(argv):
    if argv[:1] == ["--skips"] and len(argv) == 3:
        Path(argv[2]).write_text(skips(Path(argv[1])), encoding="utf-8")
        return 0
    if len(argv) != 3:
        print(__doc__)
        return 2
    junit, vpy, out = Path(argv[0]), argv[1], Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(junit, out / "offline-results.xml")
    (out / "offline-skips.txt").write_text(skips(junit), encoding="utf-8")
    freeze = subprocess.run([vpy, "-m", "pip", "freeze", "--all"], capture_output=True, text=True, check=True).stdout
    lines = freeze.splitlines()
    product = [l for l in lines if l.lower().startswith(("veracium-memory", "veracium==", "veracium @", "-e "))]
    if len(product) > 1:            # the launcher runs the product from tree/src, so its venv usually has none
        print(f"REFUSED: more than one product line in the launcher venv: {product}")
        return 1
    (out / "requirements-resolved.txt").write_text("".join(l + "\n" for l in lines if l not in product))
    print("skips", skips(junit).count("\n"), "requirements", len(lines) - len(product), "excluded", product)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
