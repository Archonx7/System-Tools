import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).parent
DUP_REPORT = BASE_DIR / "duplicates_report.json"


class DuplicateFileFinder:
    def __init__(self, report_path: Path = DUP_REPORT):
        self.report_path = report_path

    @staticmethod
    def _file_sha256(path: Path, chunk_size: int = 65536) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            while True:
                block = f.read(chunk_size)
                if not block:
                    break
                h.update(block)
        return h.hexdigest()

    def find_duplicates(self, target_dir: Path, min_bytes: int = 1) -> dict[str, Any]:
        root = target_dir.resolve()
        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(f"Directory not found: {root}")

        by_size: dict[int, list[Path]] = defaultdict(list)
        total_files = 0

        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.resolve() == self.report_path.resolve():
                continue
            size = int(path.stat().st_size)
            if size >= min_bytes:
                by_size[size].append(path)
                total_files += 1

        by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for size, paths in by_size.items():
            if len(paths) < 2:
                continue
            for p in paths:
                digest = self._file_sha256(p)
                by_hash[digest].append({
                    "path": str(p.relative_to(root)).replace("\\", "/"),
                    "size_bytes": size,
                })

        duplicate_groups: list[dict[str, Any]] = []
        wasted_bytes = 0

        for digest, group in by_hash.items():
            if len(group) > 1:
                unit_size = int(group[0]["size_bytes"])
                wasted = unit_size * (len(group) - 1)
                wasted_bytes += wasted
                duplicate_groups.append({
                    "sha256": digest,
                    "copies": len(group),
                    "size_bytes": unit_size,
                    "wasted_bytes": wasted,
                    "files": [g["path"] for g in group],
                })

        duplicate_groups.sort(key=lambda g: g["wasted_bytes"], reverse=True)

        return {
            "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "root_dir": str(root),
            "total_files_considered": total_files,
            "duplicate_group_count": len(duplicate_groups),
            "wasted_bytes": wasted_bytes,
            "groups": duplicate_groups,
        }

    def save_report(self, report: dict[str, Any]) -> Path:
        self.report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.report_path


def print_duplicates(report: dict[str, Any]) -> None:
    print("\n" + "=" * 66)
    print(f"  DUPLICATE FILE SCAN: {report['root_dir']}")
    print("=" * 66)
    print(
        f"  Files Scanned: {report['total_files_considered']} | "
        f"Duplicate Groups: {report['duplicate_group_count']} | "
        f"Wasted Space: {report['wasted_bytes']:,} bytes"
    )
    for idx, grp in enumerate(report["groups"][:10], start=1):
        print(f"\n  Group #{idx} | Copies: {grp['copies']} | Size: {grp['size_bytes']} B | SHA-256: {grp['sha256'][:16]}...")
        for rel in grp["files"]:
            print(f"    - {rel}")
    print("=" * 66)


def main() -> None:
    finder = DuplicateFileFinder()
    default_root = BASE_DIR.parent
    last_report: dict[str, Any] | None = None

    while True:
        print("\n=== DUPLICATE FILE FINDER ===")
        print("[1] Scan Folder for Duplicate Files")
        print("[2] Save Duplicate Report to JSON")
        print("[3] Exit")

        choice = input("\nSelect an option: ").strip()

        if choice == "1":
            raw = input(f"Target folder (Enter for {default_root}): ").strip().strip('"')
            target = Path(raw) if raw else default_root
            try:
                last_report = finder.find_duplicates(target)
                print_duplicates(last_report)
            except (FileNotFoundError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "2":
            if not last_report:
                print("Run option [1] first.")
                continue
            saved = finder.save_report(last_report)
            print(f"Saved duplicate report to: {saved}")

        elif choice == "3":
            print("Exiting Duplicate File Finder.")
            break

        else:
            print("Invalid selection.")


if __name__ == "__main__":
    main()