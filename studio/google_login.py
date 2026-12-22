"""Google Identity Services gate for the hosted workspace."""
import hmac
import os
import secrets

from fastapi import Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from itsdangerous import BadSignature, URLSafeTimedSerializer
from starlette.concurrency import run_in_threadpool


def install_google_login(app):
    client_id = os.environ["GOOGLE_CLIENT_ID"]
    sessions = URLSafeTimedSerializer(secrets.token_urlsafe(48), salt="design_management_library")
    cookie = "__Host-portfolio-account"

    @app.middleware("http")
    async def require_account(request: Request, call_next):
        if request.url.path == "/healthz":
            return PlainTextResponse("OK")
        if request.url.path == "/auth/google" and request.method == "POST":
            form = await request.form()
            csrf = request.cookies.get("g_csrf_token", "")
            if not csrf or not hmac.compare_digest(csrf.encode(), str(form.get("g_csrf_token", "")).encode()):
                return PlainTextResponse("Please sign in again.", status_code=403)
            try:
                claims = await run_in_threadpool(verify_oauth2_token, str(form.get("credential", "")), GoogleRequest(), client_id)
            except ValueError:
                return PlainTextResponse("Google sign-in failed.", status_code=401)
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(cookie, sessions.dumps(claims["sub"]), secure=True, httponly=True, samesite="lax", max_age=28800)
            return response
        try:
            sessions.loads(request.cookies.get(cookie, ""), max_age=28800)
        except BadSignature:
            if request.method != "GET" or "text/html" not in request.headers.get("accept", ""):
                return PlainTextResponse("Sign in required.", status_code=401)
            return HTMLResponse(f"""<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1">
            <title>Sign in | Design Management Library</title><main style="margin:15vh auto;padding:2rem;max-width:30rem;font:1rem system-ui">
            <h1>Design Management Library</h1><p>Browse architectural drawings and search the catalogue.</p>
            <script src="https://accounts.google.com/gsi/client" async defer></script>
            <div id="g_id_onload" data-client_id="{client_id}" data-login_uri="{os.environ['RENDER_EXTERNAL_URL']}/auth/google" data-ux_mode="redirect"></div>
            <div class="g_id_signin" data-type="standard"></div></main></html>""", headers={"Cache-Control": "no-store"})
        if request.url.path == "/library/upload":
            return PlainTextResponse("This shared catalogue is read-only.", status_code=403)
        return await call_next(request)
