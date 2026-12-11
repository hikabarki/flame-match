import base64
from datetime import date
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock
from fastapi.testclient import TestClient
from fastapi import HTTPException
from PIL import Image
import pytest
from app.main import app, auth, identity, connection, current
from app import db, models, images

ORIGIN='http://testserver'
WRITE={'Origin':ORIGIN,'X-Flame-Request':'1'}
USER={'id':'33171292-89c9-4a9d-8de0-e6ff7154d7ce','email':'user@example.com','email_confirmed_at':'2026-01-01'}
ME={'id':1,'name':'Morgan','dob':date(1995,1,1),'gender':'man','interested':'everyone','city':'Busan',
    'bio':'Hello','interests':['Music'],'min_age':18,'max_age':80,'active':True,'has_photo':False}
REG={'name':'Morgan','dob':'1995-01-01','gender':'man','email':'user@example.com','password':'Example-test-password1','adult_consent':True}

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('APP_ORIGIN',ORIGIN)
    # The application permits insecure cookies on localhost only. Use HTTPS test origin instead.
    monkeypatch.setenv('APP_ORIGIN','https://testserver')
    monkeypatch.setenv('COOKIE_SECURE','true')
    yield TestClient(app,base_url='https://testserver')
    app.dependency_overrides.clear()


def write(client,path,body,method='POST',origin='https://testserver'):
    return client.request(method,path,json=body,headers={'Origin':origin,'X-Flame-Request':'1'})


def signed_in(monkeypatch):
    c=Mock(); app.dependency_overrides[identity]=lambda: USER
    app.dependency_overrides[connection]=lambda: c
    app.dependency_overrides[current]=lambda: ME
    monkeypatch.setattr(db,'rate',Mock())
    return c


def test_health_and_headers(client):
    r=client.get('/api/health'); assert r.status_code==200
    assert r.json()['version']=='2.0.0'; assert r.headers['cache-control']=='no-store'
    assert 'frame-ancestors' in r.headers['content-security-policy']
    assert client.get('/').status_code==200


def test_csrf_rejected(client):
    assert write(client,'/api/register',REG,origin='https://evil.example').status_code==403
    assert client.post('/api/register',json=REG).status_code==403


def test_adult_only_and_no_password_echo(client):
    r=write(client,'/api/register',{**REG,'dob':date.today().isoformat()})
    assert r.status_code==422; assert REG['password'] not in r.text


def test_signup_does_not_grant_unconfirmed_session(client):
    a=Mock(); app.dependency_overrides[auth]=lambda:a
    r=write(client,'/api/register',REG)
    assert r.status_code==201 and r.json()['confirmation_required']
    assert 'set-cookie' not in r.headers; a.signup.assert_called_once()


def test_unauthenticated_discovery(client):
    r=client.get('/api/discover'); assert r.status_code==401


def test_login_sets_cookies_via_auth(client,monkeypatch):
    from app.auth import Auth
    from app.config import Settings
    a=Auth(Settings('https://example.supabase.co','public','secret','postgresql://placeholder','https://testserver',True))
    monkeypatch.setattr(a,'login',lambda _: {'access_token':'access','refresh_token':'refresh','expires_in':3600})
    monkeypatch.setattr(a,'user',lambda _:USER)
    app.dependency_overrides[auth]=lambda:a
    app.dependency_overrides[connection]=lambda:Mock()
    monkeypatch.setattr(db,'ensure_profile',lambda c,u:ME)
    r=write(client,'/api/login',{'email':USER['email'],'password':'password'})
    assert r.status_code==200 and r.json()['user']['email']==USER['email']
    cookies=r.headers.get_list('set-cookie'); assert len(cookies)==2
    assert all('HttpOnly' in x and 'Secure' in x and 'SameSite=strict' in x for x in cookies)


def test_swipe_and_validation(client,monkeypatch):
    c=signed_in(monkeypatch); fn=Mock(return_value={'matched':True,'match_id':7}); monkeypatch.setattr(db,'swipe',fn)
    r=write(client,'/api/swipe',{'target':2,'decision':'like'})
    assert r.json()=={'matched':True,'match_id':7}; fn.assert_called_once_with(c,1,2,'like')
    assert write(client,'/api/swipe',{'target':2,'decision':'bad'}).status_code==422


def test_nonparticipant_message_denied(client,monkeypatch):
    signed_in(monkeypatch)
    monkeypatch.setattr(db,'send',Mock(side_effect=HTTPException(404,'Match not found.')))
    r=write(client,'/api/matches/99/messages',{'body':'Hello'}); assert r.status_code==404


def test_photo_decode_and_metadata_removal():
    raw=BytesIO(); img=Image.new('RGB',(200,100),'blue'); exif=img.getexif(); exif[270]='private description'; img.save(raw,'JPEG',exif=exif)
    normalized=images.normalize(base64.b64encode(raw.getvalue()).decode(),'image/jpeg')
    with Image.open(BytesIO(normalized)) as out:
        assert out.format=='JPEG' and not out.getexif()
    with pytest.raises(HTTPException): images.normalize('not base64','image/jpeg')


def test_profile_privacy_and_reciprocal_preferences():
    other={**ME,'id':2,'gender':'woman','interested':'man'}
    assert db.compatible(ME,other)
    assert not db.compatible(ME,{**other,'interested':'woman'})
    assert not db.compatible(ME,{**other,'active':False})
    assert 'dob' not in db.serialize(ME) and 'email' not in db.serialize(ME)
    assert models.age(date(2000,12,12),date(2026,12,11))==25


def test_request_size(client):
    r=write(client,'/api/register',{'x':'x'*3_000_000}); assert r.status_code==413


def test_match_lookup_rejects_nonparticipant():
    c=Mock(); c.execute.return_value.fetchone.return_value=None
    with pytest.raises(HTTPException) as err: db.match_for(c,1,99)
    assert err.value.status_code==404


def test_recovery_and_reset(client):
    a=Mock(); app.dependency_overrides[auth]=lambda:a
    assert write(client,'/api/auth/recover',{'email':'user@example.com'}).status_code==200
    a.recover.assert_called_once()
    assert write(client,'/api/auth/reset',{'token_hash':'x'*32,'password':'short'}).status_code==422
    assert write(client,'/api/auth/reset',{'token_hash':'x'*32,'password':'New-password-123'}).status_code==200
    a.reset_password.assert_called_once_with('x'*32,'New-password-123')


def test_google_start_pkce_cookie(client):
    from app.auth import Auth
    from app.config import Settings
    a=Auth(Settings('https://example.supabase.co','public','secret','postgresql://placeholder','https://testserver',True))
    app.dependency_overrides[auth]=lambda:a
    r=write(client,'/api/auth/google',{})
    assert r.status_code==200 and 'provider=google' in r.json()['url']
    assert 'code_challenge_method=s256' in r.json()['url']
    assert 'HttpOnly' in r.headers['set-cookie'] and 'SameSite=lax' in r.headers['set-cookie']
    assert 'code_verifier' not in r.json()['url']


def test_onboarding_requires_adult_consent(client):
    app.dependency_overrides[identity]=lambda:USER
    app.dependency_overrides[connection]=lambda:Mock()
    payload={'name':'Morgan','dob':'1995-01-01','gender':'man','adult_consent':False}
    assert write(client,'/api/onboard',payload).status_code==422
