"""OIDC login using Authlib. Sessions contain identity only, never source code."""
import os
from fastapi import Request
from authlib.integrations.starlette_client import OAuth
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import RedirectResponse, JSONResponse

def install(app):
    secret = os.getenv('REPAIRFLOW_SESSION_SECRET', '')
    origin = os.getenv('REPAIRFLOW_ORIGIN', 'https://repairflow-workbench.vercel.app').rstrip('/')
    oauth = OAuth()
    providers = []
    for name, metadata in (
        ('google', 'https://accounts.google.com/.well-known/openid-configuration'),
        ('microsoft', 'https://login.microsoftonline.com/' + os.getenv('MICROSOFT_TENANT_ID', 'consumers') + '/v2.0/.well-known/openid-configuration'),
    ):
        prefix = name.upper()
        if len(secret) >= 32 and os.getenv(prefix+'_CLIENT_ID') and os.getenv(prefix+'_CLIENT_SECRET'):
            oauth.register(name, client_id=os.environ[prefix+'_CLIENT_ID'], client_secret=os.environ[prefix+'_CLIENT_SECRET'], server_metadata_url=metadata, client_kwargs={'scope':'openid profile email', 'code_challenge_method':'S256'})
            providers.append(name)

    app.state.providers=providers

    @app.middleware('http')
    async def access(request, call_next):
        public = request.url.path in ('/', '/health', '/auth/session') or request.url.path.startswith('/auth/login/') or request.url.path.startswith('/auth/callback/')
        if not public:
            if not providers:
                return JSONResponse({'error':'Account provider setup is pending.'},503)
            if not request.session.get('identity'):
                return JSONResponse({'error':'Sign in with Google or Microsoft.'},401)
            if request.method not in ('GET','HEAD') and request.headers.get('origin') != origin:
                return JSONResponse({'error':'Request origin rejected.'},403)
        response = await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        return response

    # Added last so session decoding runs before the access middleware.
    if len(secret) >= 32:
        app.add_middleware(SessionMiddleware, secret_key=secret, session_cookie='repairflow_session', max_age=3600, same_site='lax', https_only=origin.startswith('https://'))

    @app.get('/auth/session')
    async def session(request: Request):
        return {'providers':providers, 'authenticated':bool(providers and request.scope.get('session',{}).get('identity'))}

    @app.get('/auth/login/{provider}')
    async def login(provider: str, request: Request):
        if provider not in providers:
            return JSONResponse({'error':'Provider setup is pending.'},503)
        request.session.clear()
        return await oauth.create_client(provider).authorize_redirect(request, origin+'/auth/callback/'+provider)

    @app.get('/auth/callback/{provider}')
    async def callback(provider: str, request: Request):
        if provider not in providers:
            return JSONResponse({'error':'Provider setup is pending.'},503)
        try:
            token = await oauth.create_client(provider).authorize_access_token(request)
            user = token.get('userinfo',{})
            if not user.get('sub') or not user.get('iss'):
                raise ValueError('Missing identity')
            request.session.clear()
            request.session['identity'] = [user['iss'],user['sub']]
            return RedirectResponse('/')
        except Exception:
            request.session.clear()
            return JSONResponse({'error':'Sign-in failed. Please start again.'},401)

    @app.post('/auth/logout')
    async def logout(request: Request):
        request.session.clear()
        return {'ok':True}
