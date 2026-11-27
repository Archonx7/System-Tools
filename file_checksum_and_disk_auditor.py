import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).parent
SNAPSHOT_FILE = BASE_DIR / "integrity_snapshot.json"


class FileIntegrityAuditor:
    def __init__(self, snapshot_path: Path = SNAPSHOT_FILE):
        self.snapshot_path = snapshot_path

    @staticmethod
    def compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
        digest = hashlib.sha256()
        with file_path.open("rb") as handle:
            while True:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()

    def scan_directory(self, target_dir: Path, max_files: int = 2000) -> dict[str, Any]:
        root = target_dir.resolve()
        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(f"Directory not found: {root}")

        entries: dict[str, dict[str, Any]] = {}
        total_size = 0
        scanned_count = 0

        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.resolve() == self.snapshot_path.resolve():
                continue

            scanned_count += 1
            if scanned_count > max_files:
                raise RuntimeError(f"File limit ({max_files}) exceeded for a single scan.")

            rel_key = str(path.relative_to(root)).replace("\\", "/")
            stat = path.stat()
            size_bytes = int(stat.st_size)
            total_size += size_bytes

            entries[rel_key] = {
                "size_bytes": size_bytes,
                "sha256": self.compute_sha256(path),
                "modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }

        largest = sorted(
            (
                {"path": k, "size_bytes": v["size_bytes"], "sha256": v["sha256"]}
                for k, v in entries.items()
            ),
            key=lambda item: item["size_bytes"],
            reverse=True,
        )[:5]

        return {
            "root_dir": str(root),
            "captured_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "file_count": len(entries),
            "total_size_bytes": total_size,
            "largest_files": largest,
            "files": entries,
        }

    def save_snapshot(self, snapshot: dict[str, Any]) -> Path:
        self.snapshot_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.snapshot_path

    def load_snapshot(self) -> dict[str, Any]:
        if not self.snapshot_path.exists():
            raise FileNotFoundError(f"No snapshot found at: {self.snapshot_path}")
        data = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            raise ValueError("Snapshot file format is invalid.")
        return data

    def compare_with_snapshot(self, target_dir: Path) -> dict[str, Any]:
        baseline = self.load_snapshot()
        current = self.scan_directory(target_dir)

        old_files: dict[str, dict[str, Any]] = baseline["files"]
        new_files: dict[str, dict[str, Any]] = current["files"]

        added = sorted(set(new_files.keys()) - set(old_files.keys()))
        removed = sorted(set(old_files.keys()) - set(new_files.keys()))
        modified: list[str] = []
        unchanged_count = 0

        for rel_path in sorted(set(old_files.keys()) & set(new_files.keys())):
            if old_files[rel_path]["sha256"] != new_files[rel_path]["sha256"]:
                modified.append(rel_path)
            else:
                unchanged_count += 1

        return {
            "compared_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "target_dir": str(target_dir.resolve()),
            "baseline_captured_at": baseline.get("captured_at", "-"),
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged_count": unchanged_count,
        }

    @staticmethod
    def disk_usage_summary(target_dir: Path) -> dict[str, Any]:
        root = target_dir.resolve()
        if not root.exists():
            raise FileNotFoundError(f"Path not found: {root}")
        usage = shutil.disk_usage(root)
        gb = 1024 ** 3
        return {
            "path": str(root),
            "total_gb": round(usage.total / gb, 2),
            "used_gb": round(usage.used / gb, 2),
            "free_gb": round(usage.free / gb, 2),
            "used_pct": round((usage.used / usage.total) * 100, 1) if usage.total else 0.0,
        }


def print_diff(diff: dict[str, Any]) -> None:
    print("\n" + "=" * 66)
    print(f"  INTEGRITY DIFF: {diff['target_dir']}")
    print(f"  Baseline: {diff['baseline_captured_at']} | Compared: {diff['compared_at']}")
    print("=" * 66)
    print(
        f"  Added: {len(diff['added'])} | Modified: {len(diff['modified'])} | "
        f"Removed: {len(diff['removed'])} | Unchanged: {diff['unchanged_count']}"
    )
    for p in diff["added"][:15]:
        print(f"  [+] {p}")
    for p in diff["modified"][:15]:
        print(f"  [~] {p}")
    for p in diff["removed"][:15]:
        print(f"  [-] {p}")
    print("=" * 66)


def main() -> None:
    auditor = FileIntegrityAuditor()
    default_dir = BASE_DIR.parent

    while True:
        print("\n=== FILE CHECKSUM & DISK AUDITOR ===")
        print("[1] Create Baseline SHA-256 Snapshot")
        print("[2] Verify Directory Against Snapshot")
        print("[3] Inspect Largest Files & Disk Usage")
        print("[4] Exit")

        choice = input("\nSelect an option: ").strip()

        if choice == "1":
            raw = input(f"Target folder (Enter for {default_dir}): ").strip().strip('"')
            target = Path(raw) if raw else default_dir
            try:
                snap = auditor.scan_directory(target)
                saved = auditor.save_snapshot(snap)
                print(f"\nSnapshot saved to: {saved}")
                print(f"Files hashed: {snap['file_count']} | Total size: {snap['total_size_bytes']} bytes")
            except (FileNotFoundError, RuntimeError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "2":
            raw = input(f"Target folder (Enter for {default_dir}): ").strip().strip('"')
            target = Path(raw) if raw else default_dir
            try:
                diff = auditor.compare_with_snapshot(target)
                print_diff(diff)
            except (FileNotFoundError, ValueError, RuntimeError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "3":
            raw = input(f"Target folder (Enter for {default_dir}): ").strip().strip('"')
            target = Path(raw) if raw else default_dir
            try:
                snap = auditor.scan_directory(target)
                disk = auditor.disk_usage_summary(target)
                print("\n--- Disk Usage ---")
                print(
                    f"  {disk['path']} -> Total: {disk['total_gb']} GB | "
                    f"Used: {disk['used_gb']} GB ({disk['used_pct']}%) | Free: {disk['free_gb']} GB"
                )
                print("\n--- Top 5 Largest Files ---")
                for item in snap["largest_files"]:
                    print(f"  {item['size_bytes']:>10} B  {item['path']}")
            except (FileNotFoundError, RuntimeError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "4":
            print("Exiting File Checksum & Disk Auditor.")
            break

        else:
            print("Invalid selection.")


if __name__ == "__main__":
    main()