from fastapi import FastAPI, Request, Form
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from typing import Any
import json
import os

app = FastAPI(title="Survival Guide - Programación Móvil")

# Clave secreta para firmar las cookies de sesión
app.add_middleware(SessionMiddleware, secret_key="clave-super-secreta-cambiar-en-produccion")

# Montar archivos estáticos (CSS)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Plantillas
templates = Jinja2Templates(directory="templates")

# Cargar contenido desde JSON
with open(os.path.join("data", "content.json"), "r", encoding="utf-8") as f:
    data = json.load(f)
sections = data["sections"]

# Helper para obtener el estado actual de la sesión
def get_session_state(request: Request):
    session = request.session
    if "max_unlocked" not in session:
        session["max_unlocked"] = 0        # índice de la sección más alta desbloqueada (0..3)
    if "completed" not in session:
        session["completed"] = {}           # diccionario id -> bool
    if "commitment_ready" not in session:
        session["commitment_ready"] = {}    # diccionario id -> bool (aparece el check de compromiso)
    return session

# Endpoint principal: lista de secciones
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    session = get_session_state(request)
    max_unlocked = session["max_unlocked"]
    completed = session["completed"]

    # Construir lista de salas con su estado
    salas = []
    for i, sec in enumerate(sections):
        if i <= max_unlocked:
            estado = "completada" if completed.get(str(i)) else "disponible"
        else:
            estado = "bloqueada"
        salas.append({
            "id": sec["id"],
            "title": sec["title"],
            "estado": estado
        })

    context: dict[str, Any] = {
        "request": request,
        "salas": salas,
        "todas_completadas": all(completed.get(str(i)) for i in range(len(sections)))
    }
    # Corregido: request como primer argumento
    return templates.TemplateResponse(request, "index.html", context)

# Página de cada sección
@app.get("/section/{section_id}", response_class=HTMLResponse)
async def ver_seccion(section_id: int, request: Request):
    if section_id >= len(sections):
        return RedirectResponse("/", status_code=303)

    session = get_session_state(request)
    max_unlocked = session["max_unlocked"]
    completed = session["completed"]
    commitment_ready = session["commitment_ready"]

    # Bloquear si no está desbloqueada
    if section_id > max_unlocked:
        return RedirectResponse("/", status_code=303)

    sec = sections[section_id]

    # Determinar si se debe mostrar el compromiso
    mostrar_compromiso = commitment_ready.get(str(section_id), False) and not completed.get(str(section_id), False)
    ya_completada = completed.get(str(section_id), False)

    context: dict[str, Any] = {
        "request": request,
        "section": sec,
        "mostrar_compromiso": mostrar_compromiso,
        "ya_completada": ya_completada,
        "error": request.query_params.get("error", "")
    }
    # Corregido: request como primer argumento
    return templates.TemplateResponse(request, "section.html", context)

# Procesar respuestas de las preguntas
@app.post("/submit-answers/{section_id}")
async def submit_answers(section_id: int, request: Request):
    session = get_session_state(request)
    if section_id > session["max_unlocked"]:
        return RedirectResponse("/", status_code=303)

    sec = sections[section_id]
    form = await request.form()
    answers = []

    for i, q in enumerate(sec["questions"]):
        ans = form.get(f"q{i}")
        # Validación de tipo para Pylance y lógica: debe ser un string no vacío
        if ans is None or not isinstance(ans, str):
            return RedirectResponse(f"/section/{section_id}?error=Debes responder todas las preguntas", status_code=303)
        answers.append(int(ans))

    # Validar ambas respuestas
    correct = all(answers[i] == sec["questions"][i]["answer"] for i in range(len(answers)))

    if not correct:
        return RedirectResponse(f"/section/{section_id}?error=Al menos una respuesta es incorrecta. Intenta de nuevo.", status_code=303)

    # Ambas correctas → habilitar el compromiso
    session["commitment_ready"][str(section_id)] = True
    return RedirectResponse(f"/section/{section_id}", status_code=303)

# Procesar el check de compromiso
@app.post("/commit/{section_id}")
async def commit(section_id: int, request: Request):
    session = get_session_state(request)
    sec = sections[section_id]

    form = await request.form()
    compromiso = form.get("compromiso", "off")  # valor por defecto off
    if compromiso != "on":
        return RedirectResponse(f"/section/{section_id}?error=Debes marcar el compromiso para continuar.", status_code=303)

    # Solo se permite si el compromiso estaba listo y no completada aún
    if session["commitment_ready"].get(str(section_id), False) and not session["completed"].get(str(section_id), False):
        session["completed"][str(section_id)] = True
        # Desbloquear la siguiente sección si existe
        if section_id + 1 < len(sections):
            session["max_unlocked"] = max(session["max_unlocked"], section_id + 1)
        # Limpiar el flag de compromiso listo
        session["commitment_ready"][str(section_id)] = False
        return RedirectResponse("/", status_code=303)
    else:
        return RedirectResponse(f"/section/{section_id}?error=Acción no permitida.", status_code=303)

# Reiniciar la aventura
@app.get("/reset")
async def reset(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)