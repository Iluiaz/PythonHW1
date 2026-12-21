# hw3/main.py
# === ВАРИАНТ ===
# ДЗ3 · вариант для: iliaz
# Логи — в папке hw3/logs/ (их создал hw_variant.py). Файл <сервер>.log пишет сервер <сервер>.
# SERVER_TIMEZONES: сервер -> часовой пояс, где он стоит (имя для zoneinfo.ZoneInfo).
# Время в строке без пояса (без Z и без +03:00) — местное время сервера в этом поясе.
SERVER_TIMEZONES = {
    "auth": "America/New_York",
    "orders": "Europe/London",
    "payments": "Asia/Tokyo",
    "search": "Europe/Lisbon",
}
# === КОНЕЦ ВАРИАНТА ===

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
REPORT_PATH = BASE_DIR / "report.json"

# Строка лога:
# 2026-10-24 07:56:28Z | INFO | Проверка связи: ок
# 2026-10-24T08:09:12Z | INFO | Config reloaded
# 2026-10-24 04:11:41 | DEBUG | Pool size 162
LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}"
    r"(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)"
    r"\s*\|\s*(?P<level>[A-Za-z]+)\s*\|\s*(?P<msg>.*)$"
)

LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def read_log_text(path: Path) -> str:
    """Читает файл, пробуя разные кодировки. Битые байты не должны ронять программу."""
    data = path.read_bytes()

    for enc in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue

    return data.decode("latin-1", errors="replace")


def parse_timestamp(ts: str, server_tz: str) -> datetime:
    """
    Возвращает aware datetime в UTC.
    Если в строке есть Z или смещение — используем его.
    Если пояса нет — считаем время местным временем сервера.
    """
    s = ts.strip().replace(" ", "T")

    if s.endswith("Z"):
        s = s[:-1] + "+00:00"

    dt = datetime.fromisoformat(s)

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(server_tz))

    return dt.astimezone(timezone.utc)


def parse_log(path: Path, server_tz: str) -> list[dict]:
    """Разбирает один лог. Битые строки пропускает."""
    text = read_log_text(path)
    events: list[dict] = []

    for lineno, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip().lstrip("\ufeff")
        if not line:
            continue

        m = LINE_RE.match(line)
        if not m:
            continue

        level = m.group("level").upper()
        if level not in LEVELS:
            continue

        try:
            dt = parse_timestamp(m.group("ts"), server_tz)
        except Exception:
            # Например, 2026-10-24T27:20:31 или 2026-10-24T15:89:20
            continue

        events.append(
            {
                "_dt": dt,
                "time_utc": dt.isoformat(),
                "level": level,
                "message": m.group("msg").strip(),
                "line": lineno,
            }
        )

    events.sort(key=lambda e: e["_dt"])
    return events


def is_outage_start(event: dict) -> bool:
    msg = event["message"].lower()
    return (
        event["level"] == "CRITICAL"
        or "service unavailable" in msg
        or "аварийная остановка" in msg
    )


def is_outage_end(event: dict) -> bool:
    msg = event["message"].lower()
    return "service restarted" in msg or "service available" in msg


def find_incidents(events: list[dict]) -> list[dict]:
    """Ищет интервалы: CRITICAL/аварийная остановка -> Service restarted."""
    incidents: list[dict] = []
    active_start: dict | None = None

    for event in events:
        if active_start is None and is_outage_start(event):
            active_start = event
        elif active_start is not None and is_outage_end(event):
            start_dt = active_start["_dt"]
            end_dt = event["_dt"]
            incidents.append(
                {
                    "start": active_start,
                    "end": event,
                    "duration_seconds": int((end_dt - start_dt).total_seconds()),
                }
            )
            active_start = None

    if active_start is not None:
        incidents.append(
            {
                "start": active_start,
                "end": None,
                "duration_seconds": None,
            }
        )

    return incidents


def event_to_json(event: dict) -> dict:
    return {
        "time_utc": event["time_utc"],
        "level": event["level"],
        "message": event["message"],
        "line": event["line"],
    }


def main() -> None:
    if not LOG_DIR.exists():
        raise SystemExit(f"Нет папки с логами: {LOG_DIR}")

    report = {
        "logs_dir": str(LOG_DIR),
        "servers": {},
        "incidents": [],
        "total_duration_seconds": 0,
    }

    for path in sorted(LOG_DIR.glob("*.log")):
        server = path.stem
        tz_name = SERVER_TIMEZONES.get(server, "UTC")

        events = parse_log(path, tz_name)
        incidents = find_incidents(events)

        server_report = {
            "timezone": tz_name,
            "events_count": len(events),
            "incidents": [],
        }

        for inc in incidents:
            start = inc["start"]
            end = inc["end"]
            duration = inc["duration_seconds"]

            incident_json = {
                "server": server,
                "start_utc": start["time_utc"],
                "end_utc": end["time_utc"] if end else None,
                "duration_seconds": duration,
                "duration_human": (
                    f"{duration // 3600} ч "
                    f"{(duration % 3600) // 60} мин "
                    f"{duration % 60} сек"
                    if duration is not None
                    else None
                ),
                "reason": start["message"],
                "start_event": event_to_json(start),
                "end_event": event_to_json(end) if end else None,
            }

            server_report["incidents"].append(incident_json)
            report["incidents"].append(incident_json)

            if duration is not None:
                report["total_duration_seconds"] += duration

        report["servers"][server] = server_report

    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Отчёт записан: {REPORT_PATH}")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
