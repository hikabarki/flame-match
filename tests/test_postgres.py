"""Integration tests against disposable PostgreSQL initialized by CI, not a live Supabase project."""
import os
from datetime import date
from uuid import uuid4
import pytest
from fastapi import HTTPException
from app import db

DSN=os.environ.get('TEST_DATABASE_URL')
pytestmark=pytest.mark.skipif(not DSN,reason='TEST_DATABASE_URL not set; requires disposable PostgreSQL')

@pytest.fixture
def conn():
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(DSN,row_factory=dict_row) as c:
        try: yield c
        finally: c.rollback()


def make_profile(c,gender):
    uid=uuid4()
    c.execute('INSERT INTO auth.users(id) VALUES(%s)',(uid,))
    return db.one(c,"INSERT INTO flame.profiles(auth_id,name,dob,gender,interested) VALUES(%s,%s,%s,%s,'everyone') RETURNING id",(uid,'Test profile',date(1995,1,1),gender))['id']


def test_matching_chat_block_and_privacy(conn):
    a,b,c=[make_profile(conn,g) for g in ['man','woman','nonbinary']]
    conn.execute('SET LOCAL ROLE flame_api')
    assert not db.swipe(conn,a,b,'like')['matched']
    m=db.swipe(conn,b,a,'like'); assert m['matched']; mid=m['match_id']
    assert db.swipe(conn,b,a,'like')['match_id']==mid
    assert db.send(conn,a,mid,'Hello')['body']=='Hello'
    assert len(db.messages(conn,b,mid,2**63-1)['messages'])==1
    with pytest.raises(HTTPException): db.messages(conn,c,mid,2**63-1)
    db.block(conn,b,a,'test report')
    assert db.matches(conn,a)==[] and db.matches(conn,b)==[]
    with pytest.raises(HTTPException): db.send(conn,a,mid,'Not allowed')
    conn.execute('RESET ROLE')
    assert db.one(conn,'SELECT count(*) AS n FROM flame.reports WHERE actor=%s',(b,))['n']==1


def test_browser_role_cannot_read(conn):
    conn.execute('SET LOCAL ROLE authenticated')
    import psycopg
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute('SELECT * FROM flame.profiles')
