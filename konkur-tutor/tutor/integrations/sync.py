"""Sync orchestrator: build connector payloads from live tutor state into
state/sync/, and record_remote() to log pushed remote ids back to
state/sync/remote.jsonl. The CLI (`sync` / `remote`) and the MCP tools
(prepare_sync / record_remote) both go through here."""
from __future__ import annotations

import json
from pathlib import Path

from ..models import now_iso
from . import calendar as cal
from . import linear as lin
from . import supabase as sup
from . import vercel as ver

TARGETS = ["linear", "supabase", "calendar", "vercel"]


def prepare_sync(svc, targets: list[str] | None = None,
                 time_zone: str = cal.DEFAULT_TZ, start_hour: int = 8) -> dict:
    targets = list(targets) if targets else list(TARGETS)
    unknown = [t for t in targets if t not in TARGETS]
    if unknown:
        raise ValueError(f"unknown sync targets: {unknown}; choose from {TARGETS}")
    out = svc.store.state / "sync"
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"generated_at": now_iso(), "targets": {}}

    if "linear" in targets:
        payload = {"project": lin.build_project(svc.cfg),
                   "milestones": lin.build_milestones(svc.cfg),
                   "issues": lin.build_issues(svc),
                   "project_update": lin.build_project_update(svc)}
        (out / "linear.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["targets"]["linear"] = {
            "file": str(out / "linear.json"), "issues": len(payload["issues"]),
            "milestones": len(payload["milestones"]),
            "push": "get_teams → create_project → create_project_milestone ×N → create_issue ×N "
                    "→ create_project_update; fill team_id/project_id from list results; "
                    "then record_remote('linear', {ids})"}

    if "supabase" in targets:
        (out / "supabase_schema.sql").write_text(sup.schema_sql(), encoding="utf-8")
        ups = sup.upsert_statements(svc)
        (out / "supabase_upserts.json").write_text(json.dumps(ups, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["targets"]["supabase"] = {
            "schema_file": str(out / "supabase_schema.sql"),
            "upsert_file": str(out / "supabase_upserts.json"), "statements": len(ups),
            "push": "list_projects → pick/create project → create_migration(schema_sql) once → "
                    "execute_query per upsert statement; then record_remote('supabase', {project_ref})"}

    if "calendar" in targets:
        plan = svc.get_plan_today()
        payload = {"calendar": cal.build_calendar_meta(time_zone),
                   "events": cal.build_study_events(plan, time_zone, start_hour),
                   "plan_date": plan["date"]}
        (out / "calendar.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["targets"]["calendar"] = {
            "file": str(out / "calendar.json"), "events": len(payload["events"]),
            "push": "get_user_setting('timezone') → list_calendar_list (find «کنکور ۱۴۰۶» or create_calendar) "
                    "→ create_event per event with that calendar_id; record_remote('calendar', {calendar_id})"}

    if "vercel" in targets:
        payload = ver.build_dashboard_deploy(svc)
        (out / "vercel.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["targets"]["vercel"] = {
            "file": str(out / "vercel.json"), "files": len(payload["files"]),
            "push": "list_projects → create_project(name=project_name, framework=null) → "
                    "create_deployment(name=..., files=payload['files']); record_remote('vercel', {url})"}

    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def record_remote(svc, target: str, data: dict) -> dict:
    if target not in TARGETS:
        raise ValueError(f"unknown target {target}; choose from {TARGETS}")
    out = svc.store.state / "sync"
    out.mkdir(parents=True, exist_ok=True)
    rec = {"ts": now_iso(), "target": target, "data": data}
    svc.store.append_jsonl(str(Path("sync") / "remote.jsonl"), rec)
    return rec
