"""Same-origin FastAPI application. All dating operations are server-authorized."""
from pathlib import Path
from fastapi import FastAPI, Request, Response, Depends, HTTPException, Path as ApiPath, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse
from typing import Annotated
from uuid import uuid4
from .config import Settings
from .auth import Auth, ACCESS, REFRESH, PKCE
from . import db, models, images

ROOT=Path(__file__).resolve().parent.parent
MAX_BODY=3_000_000
PID=Annotated[int,ApiPath(gt=0,le=9007199254740991)]


def settings():
    try: return Settings.load()
    except RuntimeError: raise HTTPException(503,'Application configuration is incomplete.') from None


def auth(s=Depends(settings)):
    return Auth(s)


def identity(request: Request, a=Depends(auth)):
    return a.user(request.cookies.get(ACCESS))


def connection(s=Depends(settings)):
    with db.connect(s) as c:
        yield c


def current(user=Depends(identity), c=Depends(connection)):
    return db.ensure_profile(c,user)


def write(me,c,action='write',limit=60):
    db.rate(c,me['id'],action,limit)


class Guard:
    """ASGI request-size, CSRF and response header enforcement before routing."""
    def __init__(self, app): self.app=app

    async def __call__(self, scope, receive, send):
        if scope['type']!='http':
            return await self.app(scope,receive,send)
        headers=dict(scope['headers']); method=scope['method']; path=scope['path']; request_id=uuid4().hex
        async def secure_send(message):
            if message['type']=='http.response.start':
                message['headers'] += [(b'x-request-id',request_id.encode()),(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),
                    (b'referrer-policy',b'no-referrer'),(b'permissions-policy',b'geolocation=(), camera=(), microphone=()'),
                    (b'content-security-policy',b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")]
                if path.startswith('/api') or path=='/':
                    message['headers'] += [(b'cache-control',b'no-store')]
                if scope.get('scheme')=='https':
                    message['headers'] += [(b'strict-transport-security',b'max-age=31536000')]
            await send(message)
        async def reject(code,detail):
            await JSONResponse({'error':detail},status_code=code)(scope,receive,secure_send)
        if path.startswith('/api/') and method not in ('GET','HEAD','OPTIONS'):
            try: s=Settings.load()
            except RuntimeError: return await reject(503,'Application configuration is incomplete.')
            if headers.get(b'x-flame-request')!=b'1' or headers.get(b'origin',b'').decode(errors='replace')!=s.origin:
                return await reject(403,'Cross-origin or untrusted request rejected.')
            if not headers.get(b'content-type',b'').startswith(b'application/json'):
                return await reject(415,'JSON required.')
            content=bytearray()
            while True:
                message=await receive()
                if message['type']=='http.disconnect': return
                content.extend(message.get('body',b''))
                if len(content)>MAX_BODY: return await reject(413,'Request too large.')
                if not message.get('more_body'): break
            async def replay(): return {'type':'http.request','body':bytes(content),'more_body':False}
            return await self.app(scope,replay,secure_send)
        return await self.app(scope,receive,secure_send)


app=FastAPI(title='Flame Match API',version='2.0.0',docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(Guard)


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return JSONResponse({'error':exc.detail},status_code=exc.status_code,headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request,exc):
    # Do not echo password, tokens, photo data or validation inputs.
    errors=[{'field':'.'.join(map(str,e['loc'])),'message':e['msg']} for e in exc.errors()]
    return JSONResponse({'error':'Invalid input. '+(errors[0]['message'] if errors else ''),'fields':errors},status_code=422)


@app.get('/api/health')
def health(): return {'status':'ok','version':'2.0.0'}


@app.get('/api/ready')
def ready(s=Depends(settings)):
    if not s.ready: raise HTTPException(503,'Not configured.')
    with db.connect(s) as c: db.one(c,'SELECT 1 FROM flame.profiles LIMIT 1')
    return {'status':'ready'}


@app.post('/api/register',status_code=201)
def register(data: models.Registration, a=Depends(auth)):
    a.signup(data)
    # Email confirmation is mandatory; no session is issued at signup.
    return {'confirmation_required':True,'user':None}


@app.post('/api/login')
def login(data:models.Login,response:Response,a=Depends(auth),c=Depends(connection)):
    session=a.login(data); user=a.user(session.get('access_token'))
    try: me=db.ensure_profile(c,user)
    except HTTPException as exc:
        if exc.status_code!=409: raise
        a.cookies(response,session)
        return {'user':None,'onboarding_required':True}
    a.cookies(response,session)
    return {'user':db.serialize(me,True,user['email'])}


@app.post('/api/auth/google')
def google_start(response:Response,a=Depends(auth)):
    return {'url':a.google_start(response)}


@app.get('/api/auth/google/callback',include_in_schema=False)
def google_callback(request:Request,a=Depends(auth),code:str='',error:str=''):
    response=RedirectResponse('/',status_code=303)
    try:
        if error: raise HTTPException(400,'Google sign-in cancelled.')
        session=a.google_exchange(code,request.cookies.get(PKCE))
        a.user(session.get('access_token'))
        a.cookies(response,session)
    except HTTPException:
        response=RedirectResponse('/#auth-error',status_code=303)
    response.delete_cookie(PKCE,path='/api/auth/google/callback',httponly=True,
                           secure=a.settings.secure,samesite='lax')
    return response


@app.post('/api/auth/recover')
def recover(data:models.Recovery,a=Depends(auth)):
    a.recover(data.email)
    return {'ok':True}


@app.post('/api/auth/reset')
def password_reset(data:models.PasswordReset,response:Response,a=Depends(auth)):
    a.reset_password(data.token_hash,data.password)
    a.clear(response)
    return {'ok':True}


@app.post('/api/onboard',status_code=201)
def onboard(data:models.Onboarding,user=Depends(identity),c=Depends(connection)):
    me=db.ensure_profile(c,user,data)
    return {'user':db.serialize(me,True,user['email'])}


@app.post('/api/refresh')
def refresh(request:Request,response:Response,a=Depends(auth)):
    session=a.refresh(request.cookies.get(REFRESH)); a.user(session.get('access_token')); a.cookies(response,session)
    return {'ok':True}


@app.post('/api/logout')
def logout(request:Request,response:Response,a=Depends(auth)):
    token=request.cookies.get(ACCESS)
    if token:
        try: a.logout(token)
        except HTTPException as exc:
            if exc.status_code not in (400,401,403): raise
    elif request.cookies.get(REFRESH):
        try: a.logout(a.refresh(request.cookies.get(REFRESH)).get('access_token'))
        except HTTPException as exc:
            if exc.status_code not in (400,401,403): raise
    a.clear(response); return {'ok':True}


@app.get('/api/me')
def me(request:Request,a=Depends(auth),s=Depends(settings)):
    token=request.cookies.get(ACCESS)
    if not token:
        if request.cookies.get(REFRESH): raise HTTPException(401,'Refresh required.')
        return {'user':None,'demo_enabled':False}
    user=a.user(token)
    with db.connect(s) as c:
        try: result=db.serialize(db.ensure_profile(c,user),True,user['email'])
        except HTTPException as exc:
            if exc.status_code!=409: raise
            return {'user':None,'onboarding_required':True,'demo_enabled':False}
    return {'user':result,'demo_enabled':False}


@app.patch('/api/profile')
def update(data:models.Profile,me=Depends(current),user=Depends(identity),c=Depends(connection)):
    write(me,c); return {'user':db.serialize(db.update_profile(c,me['id'],data),True,user['email'])}


@app.get('/api/discover')
def discover(me=Depends(current),c=Depends(connection)):
    return {'profiles':db.discover(c,me)}


@app.post('/api/swipe')
def swipe(data:models.Swipe,me=Depends(current),c=Depends(connection)):
    write(me,c,'swipe',60); return db.swipe(c,me['id'],data.target,data.decision)


@app.get('/api/matches')
def matches(me=Depends(current),c=Depends(connection)):
    return {'matches':db.matches(c,me['id'])}


@app.get('/api/matches/{mid}/messages')
def messages(mid:PID,before:Annotated[int,Query(gt=0,le=9223372036854775807)]=9223372036854775807,me=Depends(current),c=Depends(connection)):
    return db.messages(c,me['id'],mid,before)


@app.post('/api/matches/{mid}/messages',status_code=201)
def send(mid:PID,data:models.Message,me=Depends(current),c=Depends(connection)):
    write(me,c,'message',30); return {'message':db.send(c,me['id'],mid,data.body)}


@app.delete('/api/matches/{mid}')
def unmatch(mid:PID,me=Depends(current),c=Depends(connection)):
    write(me,c); db.unmatch(c,me['id'],mid); return {'ok':True}


@app.post('/api/block')
def block(data:models.Block,me=Depends(current),c=Depends(connection)):
    write(me,c,'safety',20); db.block(c,me['id'],data.target); return {'ok':True}


@app.post('/api/report')
def report(data:models.Report,me=Depends(current),c=Depends(connection)):
    write(me,c,'report',10); db.block(c,me['id'],data.target,data.reason); return {'ok':True}


@app.post('/api/photo')
def photo(data:models.Photo,me=Depends(current),c=Depends(connection)):
    write(me,c,'photo',5); content=images.normalize(data.image,data.type)
    c.execute('INSERT INTO flame.photos(profile_id,content) VALUES(%s,%s) ON CONFLICT(profile_id) DO UPDATE SET content=excluded.content',(me['id'],content))
    return {'photo':f"/api/photo/{me['id']}"}


@app.delete('/api/photo')
def remove_photo(me=Depends(current),c=Depends(connection)):
    write(me,c); c.execute('DELETE FROM flame.photos WHERE profile_id=%s',(me['id'],)); return {'ok':True}


@app.get('/api/photo/{target}')
def get_photo(target:PID,me=Depends(current),c=Depends(connection)):
    return Response(db.photo_for(c,me,target),media_type='image/jpeg')


@app.delete('/api/account')
def delete_account(data:models.DeleteAccount,response:Response,user=Depends(identity),a=Depends(auth)):
    # Do not hold a DB transaction while deleting auth.users (FK cascades).
    session=a.login(models.Login(email=user['email'],password=data.password))
    fresh=a.user(session.get('access_token'))
    if fresh['id']!=user['id']: raise HTTPException(403,'Account verification failed.')
    a.delete(user['id']); a.clear(response)
    return {'ok':True}


@app.get('/',include_in_schema=False)
def home(): return FileResponse(ROOT/'static'/'index.html')


@app.get('/app.js',include_in_schema=False)
def javascript(): return FileResponse(ROOT/'static'/'app.js',media_type='application/javascript')


@app.get('/styles.css',include_in_schema=False)
def stylesheet(): return FileResponse(ROOT/'static'/'styles.css',media_type='text/css')


@app.get('/favicon.svg',include_in_schema=False)
def favicon(): return FileResponse(ROOT/'static'/'favicon.svg',media_type='image/svg+xml')
