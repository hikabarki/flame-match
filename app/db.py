"""Postgres-only data access. All queries are parameterized and transactions are short."""
from contextlib import contextmanager
from fastapi import HTTPException
from .models import Profile, age

PROFILE_COLUMNS = 'p.id,p.name,p.dob,p.gender,p.interested,p.city,p.bio,p.interests,p.min_age,p.max_age,p.active, EXISTS(SELECT 1 FROM flame.photos ph WHERE ph.profile_id=p.id) AS has_photo'


@contextmanager
def connect(settings):
    if not settings.database_url:
        raise HTTPException(503, 'Database is not configured.')
    import psycopg
    from psycopg.rows import dict_row
    try:
        with psycopg.connect(settings.database_url, row_factory=dict_row, prepare_threshold=None, connect_timeout=5) as conn:
            conn.execute('SET LOCAL statement_timeout = 5000')
            conn.execute('SET LOCAL lock_timeout = 3000')
            yield conn
    except psycopg.Error as e:
        # No credentials, SQL parameters or private records in logs or responses.
        if isinstance(e, psycopg.errors.UniqueViolation):
            raise HTTPException(409, 'Conflicting update.') from None
        raise HTTPException(503, 'Database temporarily unavailable.') from None


def one(c, sql, params=()):
    return c.execute(sql, params).fetchone()


def all_rows(c, sql, params=()):
    return c.execute(sql, params).fetchall()


def profile(c, uid):
    return one(c, f'SELECT {PROFILE_COLUMNS} FROM flame.profiles p WHERE p.id=%s', (uid,))


def serialize(row, own=False, email=None):
    d = {k: row[k] for k in ('id', 'name', 'gender', 'city', 'bio', 'interests')}
    d.update(age=age(row['dob']), photo=f"/api/photo/{row['id']}" if row['has_photo'] else None, demo=False)
    if own:
        d.update({k: row[k] for k in ('dob', 'interested', 'min_age', 'max_age', 'active')})
        d['email'] = email
    return d


def ensure_profile(c, user, onboarding=None):
    row = one(c, 'SELECT id FROM flame.profiles WHERE auth_id=%s', (user['id'],))
    if not row:
        # User-editable metadata is ONLY onboarding input, never an authorization claim.
        meta = user.get('user_metadata') or {}
        try:
            if onboarding is not None:
                data = onboarding.profile()
            else:
                if meta.get('adult_consent') is not True:
                    raise ValueError('consent')
                data = Profile.model_validate(meta['flame_profile'])
        except (ValueError, KeyError, TypeError):
            raise HTTPException(409, 'Complete registration before signing in.') from None
        c.execute('''INSERT INTO flame.profiles(auth_id,name,dob,gender,interested,city,bio,interests,min_age,max_age,active)
                     VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(auth_id) DO NOTHING''',
                  (user['id'], data.name, data.dob, data.gender, data.interested, data.city, data.bio,
                   data.interests, data.min_age, data.max_age, data.active))
        row = one(c, 'SELECT id FROM flame.profiles WHERE auth_id=%s', (user['id'],))
    return profile(c, row['id'])


def update_profile(c, uid, data):
    old = profile(c, uid)
    if old['dob'] != data.dob:
        raise HTTPException(400, 'Birth date cannot be changed after registration.')
    c.execute('''UPDATE flame.profiles SET name=%s,gender=%s,interested=%s,city=%s,bio=%s,interests=%s,
                 min_age=%s,max_age=%s,active=%s,updated_at=now() WHERE id=%s''',
              (data.name, data.gender, data.interested, data.city, data.bio, data.interests,
               data.min_age, data.max_age, data.active, uid))
    return profile(c, uid)


def rate(c, uid, action, limit):
    # Durable atomic fixed-window counter across serverless instances.
    row = one(c, '''INSERT INTO flame.rate_limits(profile_id,action,window_start,count)
                   VALUES(%s,%s,date_trunc('minute',now()),1)
                   ON CONFLICT(profile_id,action,window_start) DO UPDATE SET count=flame.rate_limits.count+1
                   RETURNING count''', (uid, action))
    if row['count'] > limit:
        raise HTTPException(429, 'Too many requests. Try again in a minute.')


def pair_lock(c, a, b):
    lo, hi = sorted((a,b))
    c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (f'flame:{lo}:{hi}',))


def blocked(c, a, b):
    return bool(one(c, 'SELECT 1 FROM flame.blocks WHERE (actor=%s AND target=%s) OR (actor=%s AND target=%s)', (a,b,b,a)))


def compatible(a,b):
    return (a['active'] and b['active'] and a['id'] != b['id']
            and (a['interested']=='everyone' or a['interested']==b['gender'])
            and (b['interested']=='everyone' or b['interested']==a['gender'])
            and a['min_age'] <= age(b['dob']) <= a['max_age']
            and b['min_age'] <= age(a['dob']) <= b['max_age'])


def discover(c, me):
    if not me['active']:
        return []
    rows = all_rows(c, f'''SELECT {PROFILE_COLUMNS} FROM flame.profiles p
        WHERE p.id<>%s AND p.active AND (%s='everyone' OR p.gender=%s)
        AND (p.interested='everyone' OR p.interested=%s)
        AND EXTRACT(YEAR FROM age(p.dob)) BETWEEN %s AND %s
        AND %s BETWEEN p.min_age AND p.max_age
        AND NOT EXISTS(SELECT 1 FROM flame.swipes s WHERE s.actor=%s AND s.target=p.id)
        AND NOT EXISTS(SELECT 1 FROM flame.blocks b WHERE (b.actor=%s AND b.target=p.id) OR (b.actor=p.id AND b.target=%s))
        ORDER BY (p.city=%s) DESC,p.id DESC LIMIT 30''',
        (me['id'],me['interested'],me['interested'],me['gender'],me['min_age'],me['max_age'],age(me['dob']),
         me['id'],me['id'],me['id'],me['city']))
    return [serialize(r) for r in rows]


def swipe(c, uid, target, decision):
    pair_lock(c,uid,target)
    me, other = profile(c,uid), profile(c,target)
    if not me or not other or not compatible(me,other) or blocked(c,uid,target):
        raise HTTPException(404, 'Profile unavailable.')
    prior = one(c,'SELECT decision FROM flame.swipes WHERE actor=%s AND target=%s',(uid,target))
    if prior and prior['decision'] != decision:
        raise HTTPException(409,'Already swiped on this profile.')
    c.execute('INSERT INTO flame.swipes(actor,target,decision) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',(uid,target,decision))
    mutual = decision == 'like' and one(c,"SELECT 1 FROM flame.swipes WHERE actor=%s AND target=%s AND decision='like'",(target,uid))
    match = None
    if mutual:
        a,b = sorted((uid,target))
        c.execute('INSERT INTO flame.matches(a,b) VALUES(%s,%s) ON CONFLICT DO NOTHING',(a,b))
        match = one(c,'SELECT id FROM flame.matches WHERE a=%s AND b=%s',(a,b))['id']
    return {'matched': bool(mutual), 'match_id': match}


def match_for(c, uid, mid, lock=False):
    sql='SELECT id,a,b FROM flame.matches WHERE id=%s AND (a=%s OR b=%s)'
    m=one(c,sql,(mid,uid,uid))
    if m and lock:
        pair_lock(c,m['a'],m['b'])
        m=one(c,sql,(mid,uid,uid))
    if not m or blocked(c,m['a'],m['b']):
        raise HTTPException(404,'Match not found.')
    return m


def matches(c, uid):
    rows=all_rows(c,f'''SELECT {PROFILE_COLUMNS}, m.id AS match_id, EXTRACT(EPOCH FROM m.created_at)::bigint AS created,
        msg.body AS last_body, msg.created AS last_created FROM flame.matches m JOIN flame.profiles p
        ON p.id=CASE WHEN m.a=%s THEN m.b ELSE m.a END
        LEFT JOIN LATERAL (SELECT body,EXTRACT(EPOCH FROM created_at)::bigint AS created FROM flame.messages
                           WHERE match_id=m.id ORDER BY id DESC LIMIT 1) msg ON true
        WHERE (m.a=%s OR m.b=%s) AND NOT EXISTS(SELECT 1 FROM flame.blocks b
          WHERE (b.actor=m.a AND b.target=m.b) OR (b.actor=m.b AND b.target=m.a))
        ORDER BY m.id DESC LIMIT 100''',(uid,uid,uid))
    return [{'id':r['match_id'],'profile':serialize(r),'created':r['created'],
             'last_message':{'body':r['last_body'],'created':r['last_created']} if r['last_body'] is not None else None} for r in rows]


def messages(c,uid,mid,before):
    match_for(c,uid,mid)
    rows=all_rows(c,'''SELECT id,sender,body,EXTRACT(EPOCH FROM created_at)::bigint AS created FROM flame.messages
                      WHERE match_id=%s AND id<%s ORDER BY id DESC LIMIT 101''',(mid,before))
    return {'messages':list(reversed(rows[:100])),'has_more':len(rows)>100}


def send(c,uid,mid,body):
    match_for(c,uid,mid,lock=True)
    return one(c,'''INSERT INTO flame.messages(match_id,sender,body) VALUES(%s,%s,%s)
                    RETURNING id,sender,body,EXTRACT(EPOCH FROM created_at)::bigint AS created''',(mid,uid,body))


def unmatch(c,uid,mid):
    m=match_for(c,uid,mid,lock=True)
    other=m['b'] if m['a']==uid else m['a']
    c.execute("INSERT INTO flame.swipes(actor,target,decision) VALUES(%s,%s,'pass') ON CONFLICT(actor,target) DO UPDATE SET decision='pass'",(uid,other))
    c.execute('DELETE FROM flame.matches WHERE id=%s',(mid,))


def block(c,uid,target,reason=None):
    pair_lock(c,uid,target)
    if uid==target or not profile(c,target):
        raise HTTPException(404,'Profile not found.')
    if reason is not None:
        c.execute('INSERT INTO flame.reports(actor,target,reason) VALUES(%s,%s,%s)',(uid,target,reason))
    c.execute('INSERT INTO flame.blocks(actor,target) VALUES(%s,%s) ON CONFLICT DO NOTHING',(uid,target))
    c.execute('DELETE FROM flame.matches WHERE a=%s AND b=%s',tuple(sorted((uid,target))))


def photo_for(c,me,target):
    other=profile(c,target)
    if not other or blocked(c,me['id'],target):
        raise HTTPException(404,'Photo not found.')
    a,b=sorted((me['id'],target))
    if me['id']!=target and not compatible(me,other) and not one(c,'SELECT 1 FROM flame.matches WHERE a=%s AND b=%s',(a,b)):
        raise HTTPException(404,'Photo not found.')
    row=one(c,'SELECT content FROM flame.photos WHERE profile_id=%s',(target,))
    if not row:
        raise HTTPException(404,'Photo not found.')
    return bytes(row['content'])
