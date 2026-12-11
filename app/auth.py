"""Supabase Auth REST adapter. Access tokens are verified by Auth, never decoded as trust."""
import httpx
from fastapi import HTTPException, Response
from uuid import UUID

ACCESS = 'flame_access'
REFRESH = 'flame_refresh'


class Auth:
    def __init__(self, settings):
        self.settings = settings

    def call(self, method, path, payload=None, token=None, admin=False):
        if not self.settings.ready:
            raise HTTPException(503, 'Application configuration is incomplete.')
        key = self.settings.secret_key if admin else self.settings.publishable_key
        if not key:
            raise HTTPException(503, 'Account administration is not configured.')
        headers = {'apikey': key, 'Accept': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        elif admin and key.startswith('eyJ'):
            headers['Authorization'] = 'Bearer ' + key
        try:
            with httpx.Client(timeout=8, follow_redirects=False) as client:
                r = client.request(method, self.settings.supabase_url + '/auth/v1/' + path,
                                   headers=headers, json=payload)
        except httpx.RequestError:
            raise HTTPException(503, 'Authentication service is temporarily unavailable.') from None
        if r.status_code == 429:
            raise HTTPException(429, 'Too many authentication attempts. Try again later.')
        if r.status_code >= 500:
            raise HTTPException(503, 'Authentication service is temporarily unavailable.')
        if r.status_code >= 400:
            raise HTTPException(401 if token or path.startswith('token') else 400,
                                'Authentication request rejected.')
        return r.json() if r.content else {}

    def user(self, token):
        if not token:
            raise HTTPException(401, 'Please sign in.')
        data = self.call('GET', 'user', token=token)
        try:
            data['id'] = str(UUID(data['id']))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(401, 'Invalid session.') from None
        if not data.get('email_confirmed_at') or data.get('is_anonymous') or not data.get('email'):
            raise HTTPException(403, 'Confirm your email before continuing.')
        return data

    def signup(self, data):
        return self.call('POST', 'signup', {'email': str(data.email), 'password': data.password,
                                           'data': {'flame_profile': data.profile().model_dump(mode='json'),
                                                    'adult_consent': True}})

    def login(self, data):
        return self.call('POST', 'token?grant_type=password', {'email': str(data.email), 'password': data.password})

    def refresh(self, token):
        if not token:
            raise HTTPException(401, 'Please sign in.')
        return self.call('POST', 'token?grant_type=refresh_token', {'refresh_token': token})

    def logout(self, token):
        if token:
            self.call('POST', 'logout?scope=local', token=token)

    def delete(self, user_id):
        return self.call('DELETE', 'admin/users/' + str(UUID(user_id)), admin=True)

    def cookies(self, response: Response, session):
        common = dict(httponly=True, secure=self.settings.secure, samesite='strict', path='/')
        response.set_cookie(ACCESS, session['access_token'], max_age=min(int(session.get('expires_in', 3600)), 3600), **common)
        response.set_cookie(REFRESH, session['refresh_token'], max_age=30 * 86400, **common)

    def clear(self, response):
        for cookie in (ACCESS, REFRESH):
            response.delete_cookie(cookie, path='/', httponly=True, secure=self.settings.secure, samesite='strict')
