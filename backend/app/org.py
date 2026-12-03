"""Organisationsstruktur aus der externen API von log.treibhausdonaufeld.at (Nextcloud-Bot).

GET /api/v1/members liefert alle aktuellen Mitglieder mit Gruppen und Rollen (coordination, delegate, member).
Daraus entstehen die Personen des Meldesystems:
  - id = Nextcloud-Benutzername, Name = displayname, authentik-Name für die Anmeldung
  - Hausmeisterei = Mitglied einer Gruppe aus HAUSMEISTEREI_GROUPS (auch Untergruppen)
  - Raumteams: Gruppen laut RAUMTEAM_GROUPS; Rolle coordination = Ansprechperson, delegate = Vertretung
  - Top-Nummer aus einer Gruppe laut TOP_GROUP_REGEX, sonst aus dem Profil (wird bei der ersten Meldung gemerkt)
  - Matrix-ID und (optional) Email aus Vorlagen; die Email kommt sonst bei der Anmeldung aus authentik
Was die Leute selbst eingetragen haben (Top, Telefon, Email), bleibt erhalten."""
import logging
import re

import httpx

from . import store
from .config import settings
from .db import get_db

log = logging.getLogger("meldesystem.org")


def abrufen(client: httpx.Client | None = None) -> tuple[list[dict], list[dict]]:
    headers = {"Accept": "application/json"}
    if settings.org_api_token:
        headers["Authorization"] = f"Bearer {settings.org_api_token}"
    c = client or httpx.Client(base_url=settings.org_api_url, timeout=30, headers=headers)
    mitglieder = c.get("/api/v1/members", headers=headers)
    mitglieder.raise_for_status()
    gruppen = c.get("/api/v1/groups", headers=headers)
    gruppen.raise_for_status()
    return mitglieder.json().get("members", []), gruppen.json().get("groups", [])


def _vorfahren(name: str, eltern: dict[str, str | None]) -> list[str]:
    kette, n = [], name
    while n and n not in kette:
        kette.append(n)
        n = eltern.get(n)
    return kette


def uebernehmen(mitglieder: list[dict], gruppen: list[dict]) -> dict:
    db = get_db()
    eltern = {g["name"]: g.get("parent_group") for g in gruppen}
    for m in mitglieder:
        for g in m.get("groups", []):
            eltern.setdefault(g["name"], g.get("parent_group"))
    hm_gruppen = set(settings.hausmeisterei_groups)
    top_re = re.compile(settings.top_group_regex) if settings.top_group_regex else None
    n_neu = n_alt = 0
    with db.tx():
        gesehen = set()
        for mg in mitglieder:
            uid = mg.get("username")
            if not uid:
                continue
            gesehen.add(uid)
            alt = db.get("persons", uid) or {}
            gr = [{"name": g["name"], "rolle": g.get("role", "member"), "oberGruppe": g.get("parent_group")} for g in mg.get("groups", [])]
            alle_namen = {a for g in gr for a in _vorfahren(g["name"], eltern)}
            top = ""
            if top_re:
                for g in gr:
                    x = top_re.search(g["name"])
                    if x:
                        top = x.group(1) if x.groups() else x.group(0)
                        break
            p = {
                **alt,
                "id": uid,
                "name": mg.get("displayname") or uid,
                "authentik": mg.get("authentik_username") or alt.get("authentik", ""),
                "gruppen": gr,
                "hausmeisterei": bool(alle_namen & hm_gruppen) or bool(alt.get("hmClaim")),
                "tuer": top or alt.get("tuer", ""),
                "email": alt.get("email") or (settings.email_template.format(username=uid) if settings.email_template else ""),
                "tel": alt.get("tel", ""),
                "matrix": alt.get("matrix") or (settings.matrix_user_template.format(username=mg.get("authentik_username") or uid) if settings.matrix_user_template else ""),
                "quelle": "org",
                "aktiv": True,
            }
            n_neu += not alt
            n_alt += bool(alt)
            db.put("persons", p)
        # Wer nicht mehr Mitglied ist, bleibt für alte Meldungen erhalten, verliert aber Rechte
        for p in db.all("persons"):
            if p.get("quelle") == "org" and p["id"] not in gesehen and p.get("aktiv", True):
                p.update(aktiv=False, hausmeisterei=False)
                db.put("persons", p)
        # Raumteams aus Gruppen; was die Hausmeisterei von Hand gesetzt hat, bleibt
        if settings.raumteam_groups:
            stand = store.raumteams_stand()
            for tid, gname in settings.raumteam_groups.items():
                g = next((x for x in gruppen if x["name"] == gname), None)
                if not g or (stand.get(tid) or {}).get("manuell"):
                    continue
                rollen = {r: [x["username"] for x in g.get("members", []) if x.get("role") == r] for r in ("coordination", "delegate", "member")}
                haupt = (rollen["coordination"] or rollen["delegate"] or rollen["member"] or [""])[0]
                ersatz = next((u for u in rollen["delegate"] + rollen["coordination"] + rollen["member"] if u != haupt), "")
                stand[tid] = {"personId": haupt, "ersatzId": ersatz, "ersatzAktiv": (stand.get(tid) or {}).get("ersatzAktiv", False)}
            db.kv_set("raumteams", stand)
        db.kv_set("org_stand", {"mitglieder": len(mitglieder), "gruppen": len(gruppen), "zeit": store.now_ms()})
        store.bump_version()
    log.info("Organisation: %d Mitglieder (%d neu), %d Gruppen", len(mitglieder), n_neu, len(gruppen))
    return {"mitglieder": len(mitglieder), "neu": n_neu, "gruppen": len(gruppen)}


def synchronisieren() -> dict | None:
    if not settings.org_api_url:
        return None
    return uebernehmen(*abrufen())


def schleife(stop) -> None:
    while not stop.is_set():
        try:
            synchronisieren()
        except Exception:
            log.exception("Organisationsdaten nicht abrufbar")
        stop.wait(max(5, settings.org_sync_minutes) * 60)
