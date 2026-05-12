from fastapi import FastAPI, Request, Form
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from typing import Any
import json
import os

app = FastAPI(title="Survival Guide - Programación Móvil")

# Montar archivos estáticos
app.mount("/static", StaticFiles(directory="static"), name="static")

# Plantillas
templates = Jinja2Templates(directory="templates")

# Cargar contenido desde JSON
with open(os.path.join("data", "content.json"), "r", encoding="utf-8") as f:
    data = json.load(f)
sections = data["sections"]

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, completadas: str = "", desbloqueadas: str = ""):
    completed_set = set()
    if completadas:
        for x in completadas.split(","):
            if x.strip().isdigit():
                completed_set.add(int(x.strip()))
    max_unlocked = 0
    if desbloqueadas and desbloqueadas.strip().isdigit():
        max_unlocked = int(desbloqueadas.strip())

    salas = []
    for i, sec in enumerate(sections):
        if i <= max_unlocked:
            estado = "completada" if i in completed_set else "disponible"
        else:
            estado = "bloqueada"
        salas.append({
            "id": sec["id"],
            "title": sec["title"],
            "estado": estado
        })

    todas_completadas = all(i in completed_set for i in range(len(sections)))
    context: dict[str, Any] = {
        "request": request,
        "salas": salas,
        "todas_completadas": todas_completadas,
        "completadas": completadas,
        "desbloqueadas": desbloqueadas
    }
    response = templates.TemplateResponse(request, "index.html", context)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.get("/section/{section_id}", response_class=HTMLResponse)
async def ver_seccion(
    section_id: int,
    request: Request,
    completadas: str = "",
    desbloqueadas: str = "",
    commit_ready: str = "",
    error: str = ""
):
    if section_id >= len(sections):
        return RedirectResponse("/", status_code=303)

    # Calcular máximo desbloqueado
    max_unlocked = 0
    if desbloqueadas and desbloqueadas.strip().isdigit():
        max_unlocked = int(desbloqueadas.strip())

    # Bloquear si no está desbloqueada
    if section_id > max_unlocked:
        return RedirectResponse("/", status_code=303)

    sec = sections[section_id]

    # Determinar si está completada
    completed_set = set()
    if completadas:
        for x in completadas.split(","):
            if x.strip().isdigit():
                completed_set.add(int(x.strip()))
    ya_completada = section_id in completed_set

    # Mostrar compromiso si llega el flag por URL y no está completada aún
    mostrar_compromiso = commit_ready == "1" and not ya_completada

    context: dict[str, Any] = {
        "request": request,
        "section": sec,
        "mostrar_compromiso": mostrar_compromiso,
        "ya_completada": ya_completada,
        "error": error,
        "completadas": completadas,
        "desbloqueadas": desbloqueadas,
        "commit_ready": commit_ready
    }
    response = templates.TemplateResponse(request, "section.html", context)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.post("/submit-answers/{section_id}")
async def submit_answers(
    section_id: int,
    request: Request,
    completadas: str = Form(""),
    desbloqueadas: str = Form("")
):
    sec = sections[section_id]
    form = await request.form()
    answers = []

    for i, q in enumerate(sec["questions"]):
        ans = form.get(f"q{i}")
        if ans is None or not isinstance(ans, str):
            error_msg = "Debes responder todas las preguntas"
            return RedirectResponse(
                f"/section/{section_id}?completadas={completadas}&desbloqueadas={desbloqueadas}&error={error_msg}",
                status_code=303
            )
        answers.append(int(ans))

    correct = all(answers[i] == sec["questions"][i]["answer"] for i in range(len(answers)))
    if not correct:
        error_msg = "Al menos una respuesta es incorrecta. Intenta de nuevo."
        return RedirectResponse(
            f"/section/{section_id}?completadas={completadas}&desbloqueadas={desbloqueadas}&error={error_msg}",
            status_code=303
        )

    # Respuestas correctas → redirigir con commit_ready=1
    return RedirectResponse(
        f"/section/{section_id}?completadas={completadas}&desbloqueadas={desbloqueadas}&commit_ready=1",
        status_code=303
    )

@app.post("/commit/{section_id}")
async def commit(
    section_id: int,
    request: Request,
    completadas: str = Form(""),
    desbloqueadas: str = Form("")
):
    form = await request.form()
    compromiso = form.get("compromiso", "off")
    if compromiso != "on":
        error_msg = "Debes marcar el compromiso para continuar."
        return RedirectResponse(
            f"/section/{section_id}?completadas={completadas}&desbloqueadas={desbloqueadas}&error={error_msg}",
            status_code=303
        )

    # Marcar sección como completada
    completed_set = set()
    if completadas:
        for x in completadas.split(","):
            if x.strip().isdigit():
                completed_set.add(int(x.strip()))
    completed_set.add(section_id)

    # Calcular nuevo máximo desbloqueado
    max_unlocked = 0
    if desbloqueadas and desbloqueadas.strip().isdigit():
        max_unlocked = int(desbloqueadas.strip())
    if section_id + 1 < len(sections):
        max_unlocked = max(max_unlocked, section_id + 1)

    new_completadas = ",".join(str(i) for i in sorted(completed_set))
    new_desbloqueadas = str(max_unlocked)

    return RedirectResponse(f"/?completadas={new_completadas}&desbloqueadas={new_desbloqueadas}", status_code=303)

@app.get("/reset")
async def reset():
    return RedirectResponse("/", status_code=303)