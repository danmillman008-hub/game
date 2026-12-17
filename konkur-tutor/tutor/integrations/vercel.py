"""Vercel payload: deploy the rendered RTL dashboard as a tiny static site.

build_dashboard_deploy(svc) → {"project_name", "files": [{file, data}, ...]}.
Pusher: list_projects → create_project(framework=None, no git) →
create_deployment(name=project, files=files). No env vars, no secrets.
"""
from __future__ import annotations

import json

PROJECT_NAME = "konkur-tutor-dashboard"
MAX_STATE_CHARS = 800_000  # keep the inline payload small; state.json is optional


def build_dashboard_deploy(svc) -> dict:
    dash = svc.render_dashboard()
    with open(dash["path"], encoding="utf-8") as f:
        html = f.read()
    files = [{"file": "index.html", "data": html}]
    state = json.dumps(svc.export_state(), ensure_ascii=False, indent=2)
    if len(state) <= MAX_STATE_CHARS:
        files.append({"file": "state.json", "data": state})
    return {"project_name": PROJECT_NAME, "framework": None, "files": files,
            "note": "push via vercel connector: create_project (framework null) then "
                    "create_deployment(name=project_name, files=files)"}
