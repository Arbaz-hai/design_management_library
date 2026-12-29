"""Google Identity Services account linking for the hosted workspace."""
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
    async def optional_account(request: Request, call_next):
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
        if request.url.path == "/account/logout" and request.method == "POST":
            if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
                return PlainTextResponse("Invalid origin", status_code=403)
            response = RedirectResponse("/", status_code=303)
            response.delete_cookie(cookie, secure=True, httponly=True)
            return response
        if request.url.path == "/account" and request.method == "GET":
            try:
                sessions.loads(request.cookies.get(cookie, ""), max_age=28800)
            except BadSignature:
                pass
            else:
                return HTMLResponse("""<meta name="viewport" content="width=device-width,initial-scale=1">
                <title>Account</title><main style="margin:15vh auto;padding:2rem;max-width:30rem;font:1rem system-ui">
                <h1>Google account connected</h1><p>This sign-in lasts up to eight hours on this device.</p>
                <form method="post" action="/account/logout"><button>Sign out</button></form>
                <a href="/">Return to app</a></main>""", headers={"Cache-Control": "no-store"})
            return HTMLResponse(f"""<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1">
            <title>Sign in | Design Management Library</title><main style="margin:15vh auto;padding:2rem;max-width:30rem;font:1rem system-ui">
            <h1>Design Management Library</h1><p>Explore interior photographs and search the research catalogue.</p>
            <p>Sign in for this session only. You can also use the app as a guest.</p>
            <script src="https://accounts.google.com/gsi/client" async defer></script>
            <div id="g_id_onload" data-client_id="{client_id}" data-login_uri="{os.environ['RENDER_EXTERNAL_URL']}/auth/google" data-auto_prompt="false" data-ux_mode="redirect"></div>
            <div class="g_id_signin" data-type="standard"></div><p><a href="/">Continue as guest</a></p></main></html>""", headers={"Cache-Control": "no-store"})
        if request.url.path == "/library/upload":
            return PlainTextResponse("This shared catalogue is read-only.", status_code=403)
        return await call_next(request)
