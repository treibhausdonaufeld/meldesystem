"""Anmeldung über authentik (OpenID Connect) und die aktuelle Person.

AUTH_ENABLED=true (Voreinstellung): /auth/login leitet zu authentik, /auth/callback ordnet die Person über den
Benutzernamen einem Mitglied aus den Organisationsdaten zu (authentik-Name oder Nextcloud-Benutzername) und merkt sie
in der Sitzung. Bewusst nicht über die Email: die ist in authentik nicht unbedingt bestätigt und könnte sonst das Konto
eines anderen Mitglieds übernehmen.
Ohne Anmeldung (AUTH_ENABLED=false, nur zum Ausprobieren): Die Person ist in der Seite wählbar."""
import logging
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from nicegui import app

from . import store
from .config import settings
from .domain import anzeigename, jetzt

log = logging.getLogger('meldesystem.auth')
oauth = None


def einrichten() -> None:
    global oauth
    if not settings.auth_enabled:
        return
    from authlib.integrations.starlette_client import OAuth

    if not (settings.oidc_client_id and settings.oidc_client_secret):
        raise RuntimeError('AUTH_ENABLED=true braucht OIDC_CLIENT_ID und OIDC_CLIENT_SECRET')
    oauth = OAuth()
    oauth.register('authentik', client_id=settings.oidc_client_id, client_secret=settings.oidc_client_secret,
                   server_metadata_url=settings.oidc_issuer + '.well-known/openid-configuration', client_kwargs={'scope': settings.oidc_scopes})


def person_zur_anmeldung(info: dict) -> dict:
    """Ordnet die angemeldete Person über den Benutzernamen einem Mitglied zu; unbekannte Personen werden angelegt
    (ohne Rechte der Hausmeisterei). Die Email aus authentik wird nur übernommen, nie zum Zuordnen benutzt."""
    name = info.get('preferred_username') or info.get('nickname') or info.get('sub')
    if not name:
        raise ValueError('authentik liefert keinen Benutzernamen')
    mail = (info.get('email') or '').lower()
    from .db import get_db
    p = get_db().one('SELECT * FROM persons WHERE (authentik=? OR id=?) ORDER BY active DESC', (name, name))
    hm_claim = int(bool(set(info.get('groups') or []) & set(settings.hausmeisterei_groups)))
    if not p:
        p = store.person_anlegen({'id': name, 'name': anzeigename(info.get('name'), name, mail), 'authentik': name, 'email': mail, 'source': 'login'})
    felder = {'hm_claim': hm_claim, 'last_login': jetzt()}
    if mail and not p['email']:
        felder['email'] = mail
    if not p['authentik']:
        felder['authentik'] = name
    store.person_aendern(p['id'], **felder)
    return store.person(p['id'])


@app.get('/auth/login')
async def anmelden(request: Request):
    if not oauth:
        return RedirectResponse('/')
    request.session['nach_login'] = request.query_params.get('weiter', '/')
    return await oauth.authentik.authorize_redirect(request, settings.public_url + '/auth/callback')


@app.get('/auth/callback')
async def anmelden_zurueck(request: Request):
    if not oauth:
        return RedirectResponse('/')
    token = await oauth.authentik.authorize_access_token(request)
    info = token.get('userinfo') or await oauth.authentik.userinfo(token=token)
    p = person_zur_anmeldung(dict(info))
    weiter = request.session.get('nach_login', '/')
    request.session.update(uid=p['id'], id_token=token.get('id_token', ''))
    request.session.pop('nach_login', None)
    log.info('Anmeldung: %s', p['id'])
    return RedirectResponse(settings.public_url + (weiter if weiter.startswith('/') and not weiter.startswith('//') else '/'))


@app.get('/auth/logout')
async def abmelden(request: Request):
    id_token = request.session.get('id_token', '')
    request.session.pop('uid', None)
    request.session.pop('id_token', None)
    if oauth:
        meta = await oauth.authentik.load_server_metadata()
        ende = meta.get('end_session_endpoint')
        if ende:
            return RedirectResponse(f'{ende}?{urlencode({"id_token_hint": id_token, "post_logout_redirect_uri": settings.public_url + "/"})}')
    return RedirectResponse(settings.public_url + '/')


def aktuelle_person(request: Request) -> dict | None:
    if settings.auth_enabled:
        p = store.person(request.session.get('uid'))
        return p if p and p['active'] else None
    p = store.person(app.storage.user.get('dev_uid'))
    if p:
        return p
    alle = store.mitglieder()
    p = next((x for x in alle if store.ist_hm(x)), None) or (alle[0] if alle else None)
    # ganz ohne Mitglieder: eine Person der Hausmeisterei zum Ausprobieren (taucht in keiner Auswahlliste auf)
    return p or store.person('admin') or store.person_anlegen({'id': 'admin', 'name': 'Hausmeisterei (ohne Anmeldung)', 'hm_claim': 1, 'source': 'dev'})
