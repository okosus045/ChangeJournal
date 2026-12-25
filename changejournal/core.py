"""Snapshot creation and comparison, independent of OS for testing."""
from __future__ import annotations

import base64
import json
import os
import platform
import threading
import time
import shutil
import subprocess
import datetime as dt
from pathlib import Path
from typing import Any

SCHEMA = 1
SECTIONS: dict[str, set[str]] = {
    "os": {"id", "name", "version", "build"},
    "software": {"id", "name", "version", "publisher", "installed", "scope"},
    "drivers": {"id", "name", "version", "provider", "signed", "date"},
    "updates": {"id", "name", "category", "installed"},
    "startup": {"id", "name", "scope", "modified_utc"},
    "settings": {"id", "name", "value"},
}
MAX_ROWS = 100_000
MAX_TEXT = 512
MAX_FILE = 64 * 1024 * 1024

def stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def clean_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return "".join(ch for ch in value[:MAX_TEXT] if ch.isprintable())
    raise ValueError("Invalid snapshot field")

def normalize(raw: dict[str, Any], *, collected_at: str | None = None,
              source: str = "windows") -> dict[str, Any]:
    """Keep strictly allowed scalar fields; unknown sections/fields are discarded."""
    sections = {}
    for category, allowed in SECTIONS.items():
        section = raw.get(category, {})
        if not isinstance(section, dict):
            raise ValueError(f"{category}: invalid section")
        status = section.get("status", "unavailable")
        if status != "ok":
            reason = section.get("reason", "not collected")
            sections[category] = {"status": "unavailable", "reason": clean_scalar(str(reason)), "rows": []}
            continue
        rows = section.get("rows", [])
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError(f"{category}: invalid rows")
        seen: dict[str, dict[str, Any]] = {}
        for record in rows:
            if not isinstance(record, dict):
                raise ValueError(f"{category}: expected object")
            item = {key: clean_scalar(record[key]) for key in sorted(allowed & record.keys())}
            if not isinstance(item.get("id"), str) or not item["id"]:
                raise ValueError(f"{category}: missing id")
            if item["id"] in seen and item != seen[item["id"]]:
                # Ambiguous identifiers must not masquerade as disappeared software.
                raise ValueError(f"{category}: conflicting duplicate identifier")
            seen[item["id"]] = item
        sections[category] = {"status": "ok", "rows": sorted(seen.values(), key=lambda row: row["id"])}
    return {"schema": SCHEMA, "source": source, "collected_at": collected_at or stamp(), "sections": sections}

def capture_windows(cancel: threading.Event | None = None) -> dict[str, Any]:
    if platform.system() != "Windows":
        raise RuntimeError("Live collection requires Windows 10/11; use fixtures to test on other platforms.")
    exe = shutil.which("powershell.exe")
    if not exe:
        raise RuntimeError("Windows PowerShell not found")
    script = Path(__file__).with_name("collect.ps1")
    # EncodedCommand handles the multiline trusted script without interactive prompts.
    encoded = base64.b64encode(script.read_text(encoding="utf-8").encode("utf-16-le")).decode("ascii")
    if cancel is not None and cancel.is_set():
        raise RuntimeError("Inventory cancelled")
    command = [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    deadline = time.monotonic() + 120
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        try:
            while True:
                if cancel is not None and cancel.is_set():
                    raise RuntimeError("Inventory cancelled")
                if time.monotonic() >= deadline:
                    raise RuntimeError("Inventory timed out")
                try:
                    output, _ = proc.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            proc.kill()  # only this collector child, never unrelated applications
            proc.communicate()
            raise
        if proc.returncode:
            raise RuntimeError("Windows inventory failed; check PowerShell/CIM availability")
    if len(output) > MAX_FILE:
        raise ValueError("Inventory output too large")
    return normalize(json.loads(output.decode("utf-8-sig")), source="windows")

def load(path: Path) -> dict[str, Any]:
    if path.stat().st_size > MAX_FILE:
        raise ValueError("Snapshot too large")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("Unsupported snapshot schema")
    timestamp = data.get("collected_at")
    if not isinstance(timestamp, str) or len(timestamp) > 40:
        raise ValueError("Missing or invalid timestamp")
    parsed = dt.datetime.fromisoformat(timestamp)
    if parsed.tzinfo is None:
        raise ValueError("Snapshot timestamp must include time zone")
    source = data.get("source")
    if source not in ("windows", "fixture"):
        raise ValueError("Unknown snapshot source")
    if not isinstance(data.get("sections"), dict):
        raise ValueError("Invalid snapshot")
    return normalize(data["sections"], collected_at=timestamp, source=source)

def save_new(snapshot: dict[str, Any], path: Path) -> None:
    """Exclusive creation; never overwrite a user file."""
    content = json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if len(content.encode("utf-8")) > MAX_FILE:
        raise ValueError("Snapshot too large")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    except Exception:
        path.unlink(missing_ok=True)
        raise

def compare(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    if before["source"] != after["source"]:
        raise ValueError("Cannot compare fixture and live Windows snapshots")
    if dt.datetime.fromisoformat(before["collected_at"]) > dt.datetime.fromisoformat(after["collected_at"]):
        raise ValueError("Baseline is newer than current snapshot")
    changes = []
    skipped = []
    for category in SECTIONS:
        left, right = before["sections"][category], after["sections"][category]
        if left["status"] != "ok" or right["status"] != "ok":
            skipped.append({"category": category, "before": left["status"], "after": right["status"]})
            continue
        old = {x["id"]: x for x in left["rows"]}
        new = {x["id"]: x for x in right["rows"]}
        for ident in sorted(old.keys() | new.keys()):
            prior, current = old.get(ident), new.get(ident)
            if prior == current:
                continue
            fields = {}
            if prior is not None and current is not None:
                fields = {k: {"before": prior.get(k), "after": current.get(k)}
                          for k in sorted(prior.keys() | current.keys()) if prior.get(k) != current.get(k)}
            changes.append({
                "category": category,
                "kind": "added" if prior is None else "removed" if current is None else "changed",
                "name": (current or prior).get("name", ident),
                "before": prior,
                "after": current,
                "fields": fields,
            })
    return {
        "schema": SCHEMA, "before": before["collected_at"], "after": after["collected_at"],
        "source": before["source"], "changes": changes, "skipped": skipped,
        "warning": "Observed differences are evidence, not proof of what caused a malfunction.",
    }

def render(report: dict[str, Any], lang: str = "en") -> str:
    ru = lang == "ru"
    categories = {
        "os": "Windows", "software": "Программы", "drivers": "Драйверы",
        "updates": "Обновления", "startup": "Автозагрузка", "settings": "Настройки",
    }
    kinds = {"added": "добавлено", "removed": "больше не найдено", "changed": "изменено"}
    out = [f"ChangeJournal | {report['before']} → {report['after']}",
           f"{'Изменений' if ru else 'Changes'}: {len(report['changes'])}"]
    for row in report["changes"]:
        label = categories.get(row["category"], row["category"]) if ru else row["category"]
        kind = kinds[row["kind"]] if ru else row["kind"]
        out.append(f"[{label}] {kind}: {row['name']}")
        if row["kind"] == "changed":
            for key, vals in row["fields"].items():
                out.append(f"  {key}: {vals['before']} → {vals['after']}")
        else:
            data = row.get("after") or row.get("before")
            for key in sorted(data.keys() - {"id", "name"}):
                out.append(f"  {key}: {data[key]}")
    for row in report["skipped"]:
        out.append(f"  {'Недоступно' if ru else 'Not compared'}: {row['category']} ({row['before']}/{row['after']})")
    out.append("Изменения — данные наблюдений, а не доказанная причина сбоя." if ru else report["warning"])
    return "\n".join(out) + "\n"
