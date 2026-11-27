import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).parent
REPORT_FILE = BASE_DIR / "cleanup_report.json"

DEFAULT_CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
DEFAULT_TEMP_EXTS = {".tmp", ".temp", ".bak", ".old", ".orig", ".pyc", ".pyo"}


class TempCacheCleaner:
    def __init__(
        self,
        cache_dirs: set[str] | None = None,
        temp_exts: set[str] | None = None,
    ):
        self.cache_dirs = cache_dirs or set(DEFAULT_CACHE_DIRS)
        self.temp_exts = {e.lower() for e in (temp_exts or DEFAULT_TEMP_EXTS)}

    def scan_targets(self, root_dir: Path, max_entries: int = 3000) -> dict[str, Any]:
        root = root_dir.resolve()
        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(f"Directory not found: {root}")

        matched_dirs: list[dict[str, Any]] = []
        matched_files: list[dict[str, Any]] = []
        skip_paths: set[Path] = set()
        total_bytes = 0
        checked = 0

        for path in root.rglob("*"):
            checked += 1
            if checked > max_entries:
                raise RuntimeError(f"Scan entry limit ({max_entries}) reached.")

            resolved = path.resolve()
            if any(resolved == sp or sp in resolved.parents for sp in skip_paths):
                continue

            if path.is_dir() and path.name in self.cache_dirs:
                dir_size = sum(
                    f.stat().st_size for f in path.rglob("*") if f.is_file()
                )
                matched_dirs.append({
                    "path": str(path),
                    "relative": str(path.relative_to(root)).replace("\\", "/"),
                    "size_bytes": dir_size,
                })
                total_bytes += dir_size
                skip_paths.add(resolved)

            elif path.is_file() and path.suffix.lower() in self.temp_exts:
                f_size = int(path.stat().st_size)
                matched_files.append({
                    "path": str(path),
                    "relative": str(path.relative_to(root)).replace("\\", "/"),
                    "size_bytes": f_size,
                })
                total_bytes += f_size

        return {
            "root_dir": str(root),
            "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "cache_dir_count": len(matched_dirs),
            "temp_file_count": len(matched_files),
            "reclaimable_bytes": total_bytes,
            "directories": matched_dirs,
            "files": matched_files,
        }

    def execute_cleanup(self, scan_data: dict[str, Any]) -> dict[str, Any]:
        removed_dirs = 0
        removed_files = 0
        freed_bytes = 0
        errors: list[str] = []

        for d in scan_data.get("directories", []):
            target = Path(d["path"])
            if not target.exists():
                continue
            try:
                shutil.rmtree(target)
                removed_dirs += 1
                freed_bytes += int(d.get("size_bytes", 0))
            except OSError as err:
                errors.append(f"{target}: {err}")

        for f in scan_data.get("files", []):
            target = Path(f["path"])
            if not target.exists():
                continue
            try:
                target.unlink()
                removed_files += 1
                freed_bytes += int(f.get("size_bytes", 0))
            except OSError as err:
                errors.append(f"{target}: {err}")

        result = {
            "cleaned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "root_dir": scan_data.get("root_dir", ""),
            "removed_directories": removed_dirs,
            "removed_files": removed_files,
            "freed_bytes": freed_bytes,
            "errors": errors,
        }
        REPORT_FILE.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return result


def print_scan_preview(data: dict[str, Any]) -> None:
    print("\n" + "=" * 66)
    print(f"  CLEANUP PREVIEW: {data['root_dir']}")
    print("=" * 66)
    print(
        f"  Cache Dirs: {data['cache_dir_count']} | Temp Files: {data['temp_file_count']} | "
        f"Reclaimable: {data['reclaimable_bytes']:,} bytes"
    )
    for item in data["directories"][:12]:
        print(f"  [DIR ] {item['relative']} ({item['size_bytes']} B)")
    for item in data["files"][:12]:
        print(f"  [FILE] {item['relative']} ({item['size_bytes']} B)")
    print("=" * 66)


def main() -> None:
    cleaner = TempCacheCleaner()
    default_root = BASE_DIR.parent
    last_scan: dict[str, Any] | None = None

    while True:
        print("\n=== TEMP & CACHE CLEANER ===")
        print("[1] Scan Directory for Cache & Temp Items")
        print("[2] Delete Scanned Items (Saves Report)")
        print("[3] Exit")

        choice = input("\nSelect an option: ").strip()

        if choice == "1":
            raw = input(f"Target folder (Enter for {default_root}): ").strip().strip('"')
            target = Path(raw) if raw else default_root
            try:
                last_scan = cleaner.scan_targets(target)
                print_scan_preview(last_scan)
            except (FileNotFoundError, RuntimeError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "2":
            if not last_scan:
                print("Run option [1] first to scan targets.")
                continue
            confirm = input("Proceed with deletion? (yes/no): ").strip().lower()
            if confirm == "yes":
                res = cleaner.execute_cleanup(last_scan)
                print(
                    f"\nRemoved {res['removed_directories']} dir(s), "
                    f"{res['removed_files']} file(s) | Freed: {res['freed_bytes']:,} bytes"
                )
                print(f"Report saved to: {REPORT_FILE}")
                last_scan = None
            else:
                print("Cleanup cancelled.")

        elif choice == "3":
            print("Exiting Temp & Cache Cleaner.")
            break

        else:
            print("Invalid selection.")


if __name__ == "__main__":
    main()