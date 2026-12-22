"""Atomic CSV output helpers (prevent partial writes and duplicate scales)."""
import csv
from pathlib import Path
import tempfile


def _write_csv_atomic(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            writer = csv.DictWriter(tmp, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        tmp_path.replace(path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _upsert_scale_csv(
    path: Path,
    fieldnames: list[str],
    rows: list[dict],
    scale_label: str,
) -> None:
    """Replace any existing rows for scale_label while preserving other scales."""
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    preserved = []
    if path.exists():
        with open(path, "r", newline="", encoding="utf-8") as existing:
            reader = csv.reader(existing)
            existing_header = next(reader, None)
            if existing_header is not None:
                if existing_header != fieldnames:
                    raise ValueError(
                        f"Existing {path} has incompatible columns {existing_header}; "
                        f"expected {fieldnames}. Move or remove the old file before re-running."
                    )
                for raw_row in reader:
                    if not raw_row:
                        continue
                    if len(raw_row) != len(existing_header):
                        raise ValueError(
                            f"Malformed row in {path}: expected {len(existing_header)} "
                            f"columns, got {len(raw_row)}"
                        )
                    row_dict = dict(zip(existing_header, raw_row))
                    if row_dict.get("scale_label") != scale_label:
                        preserved.append(row_dict)
    _write_csv_atomic(path, fieldnames, preserved + rows)