import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).parent
MANIFEST_FILE = BASE_DIR / "rename_manifest.json"


class BatchFileRenamer:
    def __init__(self, manifest_path: Path = MANIFEST_FILE):
        self.manifest_path = manifest_path

    @staticmethod
    def _sanitize_name(name: str) -> str:
        cleaned = re.sub(r'[<>:"/\\|?*]', "_", name).strip()
        return cleaned or "unnamed"

    def plan_renames(
        self,
        folder: Path,
        extension_filter: str = "",
        prefix: str = "",
        replace_old: str = "",
        replace_new: str = "",
        enumerate_items: bool = False,
    ) -> list[dict[str, str]]:
        root = folder.resolve()
        if not root.exists() or not root.is_dir():
            raise FileNotFoundError(f"Folder not found: {root}")

        ext_clean = extension_filter.strip().lower()
        if ext_clean and not ext_clean.startswith("."):
            ext_clean = f".{ext_clean}"

        files = sorted(
            [p for p in root.iterdir() if p.is_file()],
            key=lambda p: p.name.lower(),
        )
        if ext_clean:
            files = [p for p in files if p.suffix.lower() == ext_clean]

        plans: list[dict[str, str]] = []
        seq = 1

        for path in files:
            stem = path.stem
            suffix = path.suffix

            if replace_old:
                stem = stem.replace(replace_old, replace_new)

            parts: list[str] = []
            if prefix.strip():
                parts.append(self._sanitize_name(prefix.strip()))
            parts.append(stem)
            if enumerate_items:
                parts.append(f"{seq:03d}")
                seq += 1

            new_stem = self._sanitize_name("_".join(p for p in parts if p))
            new_name = f"{new_stem}{suffix}"
            target_path = path.with_name(new_name)

            if target_path != path:
                plans.append({
                    "old_path": str(path),
                    "new_path": str(target_path),
                    "old_name": path.name,
                    "new_name": new_name,
                })

        return plans

    def apply_plan(self, plans: list[dict[str, str]]) -> dict[str, Any]:
        applied: list[dict[str, str]] = []
        skipped: list[dict[str, str]] = []

        for item in plans:
            src = Path(item["old_path"])
            dst = Path(item["new_path"])
            if not src.exists():
                skipped.append({**item, "reason": "Source missing"})
                continue
            if dst.exists():
                skipped.append({**item, "reason": "Destination already exists"})
                continue
            src.rename(dst)
            applied.append(item)

        record = {
            "applied_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "applied_count": len(applied),
            "skipped_count": len(skipped),
            "applied": applied,
            "skipped": skipped,
        }
        self.manifest_path.write_text(
            json.dumps(record, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return record

    def undo_last(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        applied = data.get("applied") or []
        reverted = 0

        for item in reversed(applied):
            current_dst = Path(item["new_path"])
            original_src = Path(item["old_path"])
            if current_dst.exists() and not original_src.exists():
                current_dst.rename(original_src)
                reverted += 1

        return {"reverted_count": reverted, "total_in_manifest": len(applied)}


def main() -> None:
    renamer = BatchFileRenamer()
    current_plan: list[dict[str, str]] = []

    while True:
        print("\n=== BATCH FILE RENAMER ===")
        print("[1] Preview Rename Plan (Dry-Run)")
        print("[2] Apply Planned Renames")
        print("[3] Undo Last Rename Batch")
        print("[4] Exit")

        choice = input("\nSelect an option: ").strip()

        if choice == "1":
            raw_dir = input("Target folder path: ").strip().strip('"')
            ext = input("Extension filter (e.g. .txt, .png or Enter for all): ").strip()
            prefix = input("Prefix (optional): ").strip()
            old_str = input("Replace substring (optional): ").strip()
            new_str = input("Replacement substring (optional): ").strip() if old_str else ""
            num_opt = input("Add sequence number? (y/n): ").strip().lower() == "y"

            try:
                current_plan = renamer.plan_renames(
                    Path(raw_dir),
                    extension_filter=ext,
                    prefix=prefix,
                    replace_old=old_str,
                    replace_new=new_str,
                    enumerate_items=num_opt,
                )
                print(f"\nPlanned {len(current_plan)} rename(s):")
                for p in current_plan[:20]:
                    print(f"  {p['old_name']}  ->  {p['new_name']}")
            except (FileNotFoundError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "2":
            if not current_plan:
                print("No planned renames in memory. Run option [1] first.")
                continue
            res = renamer.apply_plan(current_plan)
            print(f"Applied: {res['applied_count']} | Skipped: {res['skipped_count']}")
            current_plan = []

        elif choice == "3":
            try:
                res = renamer.undo_last()
                print(f"Reverted {res['reverted_count']} / {res['total_in_manifest']} file(s).")
            except (FileNotFoundError, json.JSONDecodeError, OSError) as err:
                print(f"Error: {err}")

        elif choice == "4":
            print("Exiting Batch File Renamer.")
            break

        else:
            print("Invalid selection.")


if __name__ == "__main__":
    main()