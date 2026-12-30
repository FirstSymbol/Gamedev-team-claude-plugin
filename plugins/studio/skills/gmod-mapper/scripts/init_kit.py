"""Copy the map kit into a project: python init_kit.py <project folder> [--update]
Creates tools/, maps/, tests/ and, when maps/ has no scripts, the example map. Existing files are never replaced;
--update replaces the kit files in tools/ only (it prints which ones differ first)."""
import filecmp, shutil, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1: sys.exit(__doc__)
    root, update = Path(args[0]).resolve(), "--update" in sys.argv
    if not root.is_dir(): sys.exit(f"no such folder: {root}")
    fresh = not any((root / "maps").glob("*.py")); pairs = []
    for f in sorted(HERE.glob("*.py")):
        if f.name != Path(__file__).name: pairs.append((f, root / "tools" / f.name, update))
    if fresh:
        T = HERE.parent / "templates"
        pairs += [(T / "example_map.py", root / "maps/rp_example.py", False), (T / "example_test.lua", root / "tests/rp_example.lua", False),
                  (T / "example_town.py", root / "maps/rp_example_town.py", False), (T / "example_test.lua", root / "tests/rp_example_town.lua", False)]
    for src, dst, over in pairs:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists(): shutil.copy(src, dst); print("new    ", dst.relative_to(root))
        elif filecmp.cmp(src, dst, shallow=False): continue
        elif over: shutil.copy(src, dst); print("updated", dst.relative_to(root))
        else: print("KEPT   ", dst.relative_to(root), "(differs from the pack)")

if __name__ == "__main__": main()
