"""Operator Settings routes: models, chat, resumes, caps, schedule."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from linkedin_easy_apply.llm import chat_complete, clear_status_cache, list_remote_models
from linkedin_easy_apply.operator_settings import (
    MAX_SNIPPET_CHARS,
    MAX_SUMMARY_CHARS,
    RESUME_MAX_BYTES,
    SETTING_DAY_CAP,
    SETTING_EARLIEST_START,
    SETTING_OLLAMA_MODEL,
    SETTING_RESUME_PATH,
    SETTING_RUN_CAP,
    SETTING_SCHEDULE,
    SETTING_SUMMARY,
    SETTING_WORK_HISTORY,
    is_pdf_bytes,
    normalize_model_name,
    normalize_start_date,
    normalize_windows,
    parse_work_history,
    public_operator_settings,
    redact_secrets,
    resolved_ollama_model,
    resolved_resume_path,
    resume_dir,
    safe_resume_name,
)
from linkedin_easy_apply.store import Store

log = logging.getLogger(__name__)

CHAT_CONTEXT = 12
OUTSIDE_SCHEDULE = "Outside schedule."


def _settings_payload(store: Store) -> dict[str, Any]:
    return public_operator_settings(store)


def _list_resumes(store: Store, data_dir: str) -> list[dict[str, Any]]:
    folder = resume_dir(data_dir)
    active = resolved_resume_path(store=store)
    active_abs = os.path.abspath(active) if active else ""
    items: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.pdf")):
        if not path.is_file():
            continue
        items.append(
            {
                "name": path.name,
                "size": path.stat().st_size,
                "active": os.path.abspath(str(path)) == active_abs,
            }
        )
    return items


def _chat_system_prompt(store: Store, attach_resume: bool) -> str:
    from linkedin_easy_apply.facts import extract_resume_text
    from linkedin_easy_apply.operator_settings import resolved_applicant_summary

    summary = redact_secrets(resolved_applicant_summary(store=store))
    resume_excerpt = ""
    if attach_resume:
        resume_excerpt = redact_secrets(extract_resume_text(resolved_resume_path(store=store), limit=2000))
    parts = [
        "You help the operator test LinkedIn Easy Apply answers and improve instructions.",
        "Stay on this machine. Do not invent employers, degrees, or clearances.",
        "Never request or repeat passwords.",
    ]
    if summary:
        parts.append("Applicant summary:\n" + summary)
    if resume_excerpt:
        parts.append("Resume excerpt:\n" + resume_excerpt)
    return "\n".join(parts)


def register_operator_routes(
    app: FastAPI,
    *,
    store: Store,
    worker: Any,
    ollama: Any,
    data_dir: str,
    on_schedule_saved: Any | None = None,
) -> None:
    @app.get("/api/settings")
    def api_settings() -> dict[str, Any]:
        payload = _settings_payload(store)
        payload["resumes"] = _list_resumes(store, data_dir)
        return payload

    @app.post("/api/settings")
    async def api_settings_save(request: Request) -> dict[str, Any]:
        from linkedin_easy_apply.dashboard.app import mutation_payload, require_same_origin

        require_same_origin(request)
        body = await mutation_payload(request)
        try:
            model_value = body.get("ollama_model") if "ollama_model" in body else body.get("model")
            if str(model_value or "").strip():
                name = normalize_model_name(str(model_value or ""))
                store.set_setting(SETTING_OLLAMA_MODEL, name)
                if hasattr(ollama, "model"):
                    ollama.model = name
                clear_status_cache()
            day_value = (
                body.get("max_applications_per_day")
                if "max_applications_per_day" in body
                else body.get("day_cap", body.get("max_per_day"))
            )
            if day_value is not None and day_value != "":
                day_cap = int(day_value)
                if day_cap < 1:
                    raise ValueError("max_applications_per_day must be at least 1")
                store.set_setting(SETTING_DAY_CAP, str(day_cap))
            run_value = (
                body.get("max_applications_per_run")
                if "max_applications_per_run" in body
                else body.get("run_cap", body.get("max_per_run"))
            )
            if run_value is not None and run_value != "":
                run_cap = int(run_value)
                if run_cap < 1:
                    raise ValueError("max_applications_per_run must be at least 1")
                store.set_setting(SETTING_RUN_CAP, str(run_cap))
            if "applicant_summary" in body:
                store.set_setting(
                    SETTING_SUMMARY,
                    redact_secrets(str(body.get("applicant_summary") or ""))[:MAX_SUMMARY_CHARS],
                )
            if "work_history" in body:
                entries = parse_work_history(body.get("work_history"))
                store.set_setting(SETTING_WORK_HISTORY, json.dumps(entries))
            if "earliest_start_date" in body:
                store.set_setting(
                    SETTING_EARLIEST_START,
                    normalize_start_date(str(body.get("earliest_start_date") or "")),
                )
            if "schedule_windows" in body or "windows" in body:
                windows = normalize_windows(body.get("schedule_windows", body.get("windows")))
                store.set_setting(SETTING_SCHEDULE, json.dumps(windows))
                if on_schedule_saved is not None:
                    on_schedule_saved()
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except sqlite3.OperationalError as extra:
            raise HTTPException(status_code=503, detail="Settings store is busy, retry.") from extra
        return _settings_payload(store)

    @app.get("/api/models")
    async def api_models() -> JSONResponse:
        active = resolved_ollama_model(store=store)
        listed = await asyncio.to_thread(list_remote_models, None, 2.0)
        ollama_status = ollama.status() if hasattr(ollama, "status") else {}
        payload = {
            "ok": bool(listed.get("ok")),
            "active": active,
            "model": active,
            "models": listed.get("models") or [],
            "host": listed.get("host") or "",
            "ollama": ollama_status,
            "pulling": bool(ollama_status.get("pulling")),
            "pull_model": ollama_status.get("pull_model") or "",
            "pull_progress": ollama_status.get("pull_progress") or "",
        }
        if not listed.get("ok"):
            payload["error"] = listed.get("error") or "Ollama not reachable"
            return JSONResponse(payload, status_code=503)
        return JSONResponse(payload)

    @app.post("/api/models/active")
    async def api_models_active(request: Request) -> dict[str, Any]:
        from linkedin_easy_apply.dashboard.app import mutation_payload, require_same_origin

        require_same_origin(request)
        body = await mutation_payload(request)
        try:
            name = normalize_model_name(str(body.get("model") or body.get("ollama_model") or ""))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        store.set_setting(SETTING_OLLAMA_MODEL, name)
        if hasattr(ollama, "model"):
            ollama.model = name
        clear_status_cache()
        return {"ok": True, "active": name, "settings": _settings_payload(store)}

    @app.post("/api/models/pull")
    async def api_models_pull(request: Request) -> JSONResponse:
        from linkedin_easy_apply.dashboard.app import mutation_payload, require_same_origin

        require_same_origin(request)
        body = await mutation_payload(request)
        try:
            name = normalize_model_name(
                str(body.get("model") or body.get("name") or resolved_ollama_model(store=store))
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        pull = getattr(ollama, "pull", None)
        if not callable(pull):
            raise HTTPException(status_code=503, detail="Ollama pull is not available")
        result = await asyncio.to_thread(pull, name)
        if not result.get("ok"):
            return JSONResponse(
                {"ok": False, "error": result.get("detail") or "pull failed", "ollama": result},
                status_code=503,
            )
        return JSONResponse({"ok": True, "pulling": True, "model": name, "ollama": result})

    @app.get("/api/models/pull")
    def api_pull_status() -> dict[str, Any]:
        ollama_status = ollama.status() if hasattr(ollama, "status") else {}
        return {
            "ok": True,
            "pulling": bool(ollama_status.get("pulling")),
            "model": ollama_status.get("pull_model") or resolved_ollama_model(store=store),
            "pull_progress": ollama_status.get("pull_progress") or "",
            "ollama": ollama_status,
        }

    @app.get("/api/models/chat")
    def api_chat_history() -> dict[str, Any]:
        return {
            "messages": store.list_chat_messages(limit=40),
            "model": resolved_ollama_model(store=store),
        }

    @app.post("/api/models/chat")
    async def api_chat(request: Request) -> JSONResponse:
        from linkedin_easy_apply.dashboard.app import mutation_payload, require_same_origin

        require_same_origin(request)
        body = await mutation_payload(request)
        text = redact_secrets(str(body.get("message") or body.get("content") or "")).strip()
        if not text:
            raise HTTPException(status_code=400, detail="message is required")
        if len(text) > 4000:
            raise HTTPException(status_code=400, detail="message is too long")
        attach = bool(body.get("attach_resume"))
        model = resolved_ollama_model(store=store)
        try:
            store.add_chat_message("user", text, model)
        except sqlite3.OperationalError as extra:
            raise HTTPException(status_code=503, detail="Chat store is busy, retry.") from extra
        history = store.list_chat_messages(limit=CHAT_CONTEXT)
        messages = [{"role": "system", "content": _chat_system_prompt(store, attach)}]
        for row in history:
            role = str(row.get("role") or "")
            if role in {"user", "assistant"}:
                messages.append({"role": role, "content": redact_secrets(str(row.get("content") or ""))})
        result = await asyncio.to_thread(chat_complete, messages, model=model, timeout=45.0)
        if not result.get("ok"):
            return JSONResponse(
                {
                    "ok": False,
                    "error": result.get("error") or "Ollama not reachable",
                    "messages": store.list_chat_messages(limit=40),
                },
                status_code=503,
            )
        reply = redact_secrets(str(result.get("message") or "")).strip()
        saved = store.add_chat_message("assistant", reply or "(empty)", model)
        return JSONResponse(
            {
                "ok": True,
                "message": saved,
                "messages": store.list_chat_messages(limit=40),
                "model": model,
            }
        )

    @app.post("/api/models/chat/snippet")
    async def api_chat_snippet(request: Request) -> dict[str, Any]:
        from linkedin_easy_apply.dashboard.app import mutation_payload, require_same_origin

        require_same_origin(request)
        body = await mutation_payload(request)
        snippet = redact_secrets(str(body.get("text") or body.get("snippet") or "")).strip()
        if not snippet:
            raise HTTPException(status_code=400, detail="snippet is required")
        snippet = snippet[:MAX_SNIPPET_CHARS]
        target = str(body.get("target") or "summary").strip().lower()
        if target == "seed":
            row = store.upsert_question(
                raw_question=snippet,
                field_kind="textarea",
                source="seed",
                proposed_value=snippet,
            )
            return {"ok": True, "target": "seed", "question": row}
        store.set_setting(SETTING_SUMMARY, snippet[:MAX_SUMMARY_CHARS])
        return {"ok": True, "target": "summary", "applicant_summary": snippet[:MAX_SUMMARY_CHARS]}

    @app.get("/api/resumes")
    def api_resumes() -> dict[str, Any]:
        return {
            "resumes": _list_resumes(store, data_dir),
            "active": Path(resolved_resume_path(store=store) or "").name,
        }

    @app.post("/api/resumes")
    async def api_resume_upload(
        request: Request,
        file: UploadFile = File(...),  # noqa: B008
    ) -> dict[str, Any]:
        from linkedin_easy_apply.dashboard.app import require_same_origin

        require_same_origin(request)
        filename = safe_resume_name(file.filename or "resume.pdf")
        data = await file.read()
        if len(data) > RESUME_MAX_BYTES:
            raise HTTPException(status_code=400, detail="Resume must be 10MB or smaller")
        if not is_pdf_bytes(data):
            raise HTTPException(status_code=400, detail="Only PDF resumes are accepted")
        folder = resume_dir(data_dir)
        path = folder / filename
        path.write_bytes(data)
        store.set_setting(SETTING_RESUME_PATH, str(path.resolve()))
        return {"ok": True, "name": filename, "resumes": _list_resumes(store, data_dir)}

    @app.post("/api/resumes/active")
    async def api_resume_active(request: Request) -> dict[str, Any]:
        from linkedin_easy_apply.dashboard.app import mutation_payload, require_same_origin

        require_same_origin(request)
        body = await mutation_payload(request)
        name = safe_resume_name(str(body.get("name") or ""))
        path = resume_dir(data_dir) / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Resume not found")
        store.set_setting(SETTING_RESUME_PATH, str(path.resolve()))
        return {"ok": True, "name": name, "resumes": _list_resumes(store, data_dir)}

    @app.delete("/api/resumes/{name}")
    def api_resume_delete(name: str, request: Request) -> dict[str, Any]:
        from linkedin_easy_apply.dashboard.app import require_same_origin

        require_same_origin(request)
        filename = safe_resume_name(name)
        path = resume_dir(data_dir) / filename
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Resume not found")
        active = resolved_resume_path(store=store)
        status_fn = getattr(worker, "status", dict)
        alive = bool(status_fn().get("alive"))
        if alive and active and os.path.abspath(str(path)) == os.path.abspath(active):
            raise HTTPException(
                status_code=409,
                detail="Cannot delete the resume the running apply is using",
            )
        path.unlink()
        if active and os.path.abspath(str(path)) == os.path.abspath(active):
            store.set_setting(SETTING_RESUME_PATH, "")
        return {"ok": True, "resumes": _list_resumes(store, data_dir)}
