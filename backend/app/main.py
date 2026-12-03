"""HTTP-Server: liefert die Oberfläche aus prototyp/ aus, stellt die API bereit und startet die Hintergrundaufgaben."""
import json
import logging
import os
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from . import mailer, matrix, org, store, worker
from .config import settings
from .db import get_db

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("meldesystem")
_stop = threading.Event()


def _hintergrund() -> list[threading.Thread]:
    aufgaben = [("organisation", org.schleife, bool(settings.org_api_url)), ("versand", worker.schleife, True),
                ("imap", mailer.imap_schleife, settings.imap_enabled), ("matrix", matrix.starte, settings.matrix_enabled)]
    threads = []
    for name, ziel, an in aufgaben:
        if an:
            t = threading.Thread(target=ziel, args=(_stop,), name=name, daemon=True)
            t.start()
            threads.append(t)
    log.info("Hintergrund: %s", ", ".join(t.name for t in threads))
    return threads


@asynccontextmanager
async def lebenszyklus(app: FastAPI):
    get_db()
    if os.environ.get("BACKGROUND", "1") != "0":
        _hintergrund()
    yield
    _stop.set()


app = FastAPI(title="Meldesystem Treibhaus Donaufeld", lifespan=lebenszyklus, docs_url="/api/docs", openapi_url="/api/openapi.json")
if not settings.session_secret:
    log.warning("SESSION_SECRET fehlt: Anmeldungen gelten nur bis zum Neustart")
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret or secrets.token_hex(32), session_cookie="meldesystem",
                   max_age=30 * 24 * 3600, same_site="lax", https_only=settings.public_url.startswith("https://"))

# ---------- Anmeldung über authentik ----------
oauth = None
if settings.auth_enabled:
    from authlib.integrations.starlette_client import OAuth

    if not (settings.oidc_client_id and settings.oidc_client_secret):
        raise RuntimeError("AUTH_ENABLED=true braucht OIDC_CLIENT_ID und OIDC_CLIENT_SECRET")
    oauth = OAuth()
    oauth.register("authentik", client_id=settings.oidc_client_id, client_secret=settings.oidc_client_secret,
                   server_metadata_url=settings.oidc_issuer + ".well-known/openid-configuration",
                   client_kwargs={"scope": settings.oidc_scopes})


def person_zur_anmeldung(info: dict) -> dict:
    """Ordnet die angemeldete Person einem Mitglied aus den Organisationsdaten zu (authentik-Name, Benutzername oder Email)."""
    db = get_db()
    name = info.get("preferred_username") or info.get("nickname") or info.get("sub")
    mail = (info.get("email") or "").lower()
    p = next((x for x in store.personen() if name and (x.get("authentik") == name or x["id"] == name)), None) or (mail and store.person_nach_email(mail))
    hm_claim = bool(set(info.get("groups") or []) & set(settings.hausmeisterei_groups))
    if not p:
        p = {"id": name, "name": info.get("name") or name, "tuer": "", "email": mail, "tel": "", "matrix": "", "hausmeisterei": hm_claim, "quelle": "anmeldung"}
    if mail and not p.get("email"):
        p["email"] = mail
    p["hmClaim"] = hm_claim
    p["hausmeisterei"] = bool(p.get("hausmeisterei")) or hm_claim
    p["letzteAnmeldung"] = store.now_ms()
    db.put("persons", p)
    return p


@app.get("/auth/login")
async def anmelden(request: Request):
    if not oauth:
        return RedirectResponse("./")
    return await oauth.authentik.authorize_redirect(request, settings.public_url + "/auth/callback")


@app.get("/auth/callback")
async def anmelden_zurueck(request: Request):
    if not oauth:
        return RedirectResponse("./")
    token = await oauth.authentik.authorize_access_token(request)
    info = token.get("userinfo") or await oauth.authentik.userinfo(token=token)
    p = person_zur_anmeldung(dict(info))
    request.session.clear()
    request.session.update(uid=p["id"], id_token=token.get("id_token", ""))
    store.bump_version()
    return RedirectResponse(settings.public_url + "/")


@app.get("/auth/logout")
async def abmelden(request: Request):
    id_token = request.session.get("id_token", "")
    request.session.clear()
    if oauth:
        meta = await oauth.authentik.load_server_metadata()
        ende = meta.get("end_session_endpoint")
        if ende:
            return RedirectResponse(f"{ende}?{urlencode({'id_token_hint': id_token, 'post_logout_redirect_uri': settings.public_url + '/'})}")
    return RedirectResponse(settings.public_url + "/")


def aktuelle_person(request: Request) -> dict:
    if settings.auth_enabled:
        p = store.person(request.session.get("uid"))
        if not p or p.get("aktiv") is False:
            raise HTTPException(401, "Bitte anmelden")
        return p
    # Ohne Anmeldung (nur zum Ausprobieren): Person per Cookie wählbar, sonst die erste aus der Hausmeisterei
    p = store.person(request.cookies.get("dev_person"))
    if p:
        return p
    alle = store.personen()
    p = next((x for x in alle if x.get("hausmeisterei")), None) or (alle[0] if alle else None)
    if not p:
        p = {"id": "admin", "name": "Hausmeisterei (ohne Anmeldung)", "tuer": "", "email": "", "tel": "", "matrix": "", "hausmeisterei": True}
    return p


def nur_hm(p: dict = Depends(aktuelle_person)) -> dict:
    if not store.ist_hm(p):
        raise HTTPException(403, "Nur für die Hausmeisterei")
    return p


# ---------- API ----------
@app.get("/api/health")
def gesund():
    get_db().q("SELECT 1")
    return {"ok": True, "auth": settings.auth_enabled, "smtp": settings.smtp_enabled, "imap": settings.imap_enabled,
            "matrix": settings.matrix_enabled, "org": bool(settings.org_api_url)}


@app.get("/config.js")
def konfiguration(request: Request):
    """Wird vor daten.js geladen und schaltet die Oberfläche auf den Server um."""
    try:
        p = aktuelle_person(request)
    except HTTPException:
        p = None
    cfg = {"server": True, "auth": settings.auth_enabled, "dev": settings.dev_mode, "personId": p and p["id"],
           "logout": "auth/logout" if settings.auth_enabled else "", "publicUrl": settings.public_url}
    return Response(f"window.MELDESYSTEM = {json.dumps(cfg)};\n", media_type="application/javascript", headers={"Cache-Control": "no-store"})


@app.get("/api/me")
def ich(p: dict = Depends(aktuelle_person)):
    return p


@app.get("/api/state")
def zustand(p: dict = Depends(aktuelle_person)):
    return JSONResponse(store.zustand_fuer(p), headers={"Cache-Control": "no-store"})


@app.get("/api/version")
def version(p: dict = Depends(aktuelle_person)):
    return {"version": get_db().kv_get("version", 0)}


@app.post("/api/sync")
async def abgleichen(request: Request, p: dict = Depends(aktuelle_person)):
    daten = await request.json()
    return store.abgleich(p, daten)


@app.post("/api/tickets")
async def meldung_neu(request: Request, p: dict = Depends(aktuelle_person)):
    daten = await request.json()
    f = daten.get("f") or {}
    m = store.meldung_anlegen(p, f, daten.get("anhaenge") or [])
    return {"meldung": m, "dokumente": store.zustand_fuer(p)["dokumente"]}


@app.get("/api/files/{fid}")
def datei(fid: str, p: dict = Depends(aktuelle_person)):
    r = get_db().q("SELECT name, typ FROM files WHERE id=?", (fid,))
    pfad = settings.data_dir / "files" / fid
    if not r or not fid.isalnum() or not pfad.exists():
        raise HTTPException(404)
    return FileResponse(pfad, media_type=r[0]["typ"], filename=r[0]["name"], content_disposition_type="inline",
                        # hochgeladene Dateien (z. B. SVG) dürfen nie Skripte auf unserer Seite ausführen
                        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; sandbox"})


@app.get("/api/outbox")
def warteschlange(p: dict = Depends(nur_hm)):
    return [dict(r) for r in get_db().q("SELECT * FROM outbox ORDER BY id DESC LIMIT 200")]


@app.post("/api/admin/org-sync")
def org_abgleich(p: dict = Depends(nur_hm)):
    if not settings.org_api_url:
        raise HTTPException(400, "ORG_API_URL ist nicht gesetzt")
    return org.synchronisieren()


@app.post("/api/inbound/email")
async def email_eingang(request: Request):
    """Für Mailserver, die Emails per HTTP weiterreichen (statt IMAP). Rohdaten (RFC 822) im Body, Token im Header."""
    token = os.environ.get("INBOUND_TOKEN", "")
    if not token or not secrets.compare_digest(request.headers.get("X-Inbound-Token", ""), token):
        raise HTTPException(403)
    return mailer.verarbeite(await request.body())


# ---------- Nur ohne Anmeldung: Ausprobieren mit Beispieldaten ----------
@app.post("/api/dev/person")
async def dev_person(request: Request):
    if not settings.dev_mode:
        raise HTTPException(404)
    pid = (await request.json()).get("id", "")
    r = JSONResponse({"ok": True})
    r.set_cookie("dev_person", pid, samesite="lax")
    return r


@app.post("/api/dev/seed")
async def dev_beispieldaten(request: Request):
    """Übernimmt die Beispieldaten des Prototyps, solange der Server noch leer ist."""
    if not settings.dev_mode:
        raise HTTPException(404)
    db = get_db()
    if db.q("SELECT 1 FROM tickets LIMIT 1"):
        return {"ok": False, "grund": "schon Daten vorhanden"}
    d = await request.json()
    with db.tx():
        for p in d.get("personen", []):
            db.put("persons", p)
        for m in d.get("meldungen", []):
            m["anhaenge"] = store.anhaenge_auslagern(m.get("anhaenge", []))
            db.put("tickets", m)
        for x in d.get("dokumente", []):
            db.put("documents", {**x, "eingang": True})
        for x in d.get("hvPost", []):
            db.put("inbox", x)
        db.kv_set("raumteams", d.get("raumteams") or {})
        db.kv_set("einstellungen", d.get("einstellungen") or {})
        store.bump_version()
    return {"ok": True}


# ---------- Oberfläche ----------
STATIC = Path(settings.static_dir)


@app.get("/")
def startseite(request: Request):
    if settings.auth_enabled and not store.person(request.session.get("uid")):
        return RedirectResponse(settings.public_url + "/auth/login")
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/altbestand.js")
def kein_altbestand():
    # echte Daten aus der Mängelliste gehören nie auf den Server; die Datei ist im Prototyp optional
    return Response("", media_type="application/javascript")


app.mount("/", StaticFiles(directory=STATIC), name="oberflaeche")
