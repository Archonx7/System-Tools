import json
import os
import platform
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).parent
ENV_SNAPSHOT = BASE_DIR / "env_snapshot.json"

HIGHLIGHT_VARS = [
    "OS",
    "COMPUTERNAME",
    "USERNAME",
    "USERPROFILE",
    "HOME",
    "TEMP",
    "TMP",
    "PYTHONPATH",
    "VIRTUAL_ENV",
]


class EnvironmentInspector:
    def __init__(self, snapshot_path: Path = ENV_SNAPSHOT):
        self.snapshot_path = snapshot_path

    def inspect_path_entries(self) -> dict[str, Any]:
        raw_path = os.environ.get("PATH", "")
        separator = os.pathsep
        entries = [p.strip() for p in raw_path.split(separator) if p.strip()]

        valid_entries: list[str] = []
        missing_entries: list[str] = []
        duplicate_entries: list[str] = []
        seen: set[str] = set()

        for entry in entries:
            norm = entry.lower()
            if norm in seen:
                duplicate_entries.append(entry)
                continue
            seen.add(norm)

            if Path(entry).exists():
                valid_entries.append(entry)
            else:
                missing_entries.append(entry)

        return {
            "total_raw": len(entries),
            "unique_count": len(seen),
            "valid_count": len(valid_entries),
            "missing_count": len(missing_entries),
            "duplicate_count": len(duplicate_entries),
            "missing_paths": missing_entries,
            "duplicate_paths": duplicate_entries,
        }

    def collect_environment_report(self) -> dict[str, Any]:
        selected_vars = {
            k: os.environ.get(k, "<not set>")
            for k in HIGHLIGHT_VARS
            if k in os.environ or k in ("OS", "PYTHONPATH", "VIRTUAL_ENV")
        }
        path_info = self.inspect_path_entries()

        return {
            "collected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "platform": platform.system(),
            "release": platform.release(),
            "architecture": platform.machine(),
            "python_version": platform.python_version(),
            "cwd": str(Path.cwd()),
            "selected_env_vars": selected_vars,
            "path_audit": path_info,
        }

    def save_snapshot(self, report: dict[str, Any]) -> Path:
        self.snapshot_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.snapshot_path


def print_env_report(report: dict[str, Any]) -> None:
    p = report["path_audit"]
    print("\n" + "=" * 66)
    print(f"  SYSTEM & ENV AUDIT ({report['platform']} {report['release']} | Python {report['python_version']})")
    print("=" * 66)
    print(f"  Working Dir : {report['cwd']}")
    for k, v in report["selected_env_vars"].items():
        print(f"  {k:<14}: {v}")
    print("-" * 66)
    print(
        f"  PATH Summary: Total={p['total_raw']} | Valid={p['valid_count']} | "
        f"Missing={p['missing_count']} | Duplicates={p['duplicate_count']}"
    )
    for m in p["missing_paths"][:10]:
        print(f"  [MISSING] {m}")
    for d in p["duplicate_paths"][:10]:
        print(f"  [DUP    ] {d}")
    print("=" * 66)


def main() -> None:
    inspector = EnvironmentInspector()
    last_report: dict[str, Any] | None = None

    while True:
        print("\n=== ENV & PATH INSPECTOR ===")
        print("[1] Inspect System & PATH Variables")
        print("[2] Search Environment Variable by Name")
        print("[3] Save Snapshot to JSON")
        print("[4] Exit")

        choice = input("\nSelect an option: ").strip()

        if choice == "1":
            last_report = inspector.collect_environment_report()
            print_env_report(last_report)

        elif choice == "2":
            needle = input("Variable name or keyword (e.g., PATH, TEMP, PY): ").strip().upper()
            matches = {k: v for k, v in os.environ.items() if needle in k.upper()}
            print(f"\nFound {len(matches)} matching variable(s):")
            for k, v in sorted(matches.items()):
                display_val = v if len(v) <= 120 else f"{v[:117]}..."
                print(f"  {k} = {display_val}")

        elif choice == "3":
            if not last_report:
                last_report = inspector.collect_environment_report()
            out = inspector.save_snapshot(last_report)
            print(f"Saved environment snapshot to: {out}")

        elif choice == "4":
            print("Exiting Env & PATH Inspector.")
            break

        else:
            print("Invalid selection.")


if __name__ == "__main__":
    main()