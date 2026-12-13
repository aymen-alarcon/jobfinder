import os
os.environ['DATABASE_URL']='sqlite:///:memory:'
os.environ['APP_TOKEN']='test-only-token'
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app import main,core
from unittest.mock import patch
import pytest

@pytest.fixture
def client():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    with patch.object(main,'engine',engine),patch.object(main,'Session',core.sessionmaker(bind=engine)):
        with TestClient(main.app) as c:yield c
    engine.dispose()

H={'Authorization':'Bearer test-only-token'}
JOB={'title':'AI engineer','url':'https://example.com/job?utm_source=foo','source':'test','remote':True,'description':'Machine learning Python','location':'Worldwide'}

def test_auth_and_crud(client):
    assert client.get('/api/jobs').status_code==401
    assert client.post('/api/jobs',headers=H,json=JOB).json()['status']=='inserted'
    assert client.post('/api/jobs',headers=H,json={**JOB,'url':'https://example.com/job'}).json()['status']=='updated'
    result=client.get('/api/jobs',headers=H).json();assert result['total']==1
    ident=result['items'][0]['id']
    assert client.get(f'/api/jobs/{ident}',headers=H).json()['analysis']['category']=='AI'
    assert client.post(f'/api/jobs/{ident}/save',headers=H).status_code==200
    assert client.get('/api/jobs?saved_only=true',headers=H).json()['total']==1
    assert client.delete(f'/api/jobs/{ident}/save',headers=H).status_code==200
    assert client.post('/api/jobs',headers=H,json={**JOB,'url':'javascript:bad'}).status_code==422

def test_partial_failure_and_digest(client):
    async def good():return [JOB]
    async def bad():raise RuntimeError('secret')
    with patch.object(main,'remotive',good),patch.object(main,'arbeitnow',bad),patch.object(main,'channels',lambda:['telegram']),patch.object(main,'send') as send:
        result=client.post('/api/collect',headers=H).json();assert result['status']=='partial';assert result['inserted']==1
        assert 'secret' not in str(result)
        client.post('/api/collect',headers=H);assert send.call_count==1
        assert client.get('/api/notifications',headers=H).json()[0]['status']=='sent'

def test_morocco_preferences(client):
    local={**JOB,'title':'Django Developer','url':'https://example.com/local','location':'Casablanca','remote':False,'description':'Django'}
    foreign={**local,'url':'https://example.com/foreign','location':'Berlin'}
    remote={**local,'url':'https://example.com/remote','location':'Worldwide','remote':True}
    async def feed():return [foreign,remote,local,JOB]
    async def empty():return []
    client.put('/api/preferences',headers=H,json={'keywords':'Django','remote_only':False,'min_score':0})
    with patch.object(main,'remotive',feed),patch.object(main,'arbeitnow',empty),patch.object(main,'channels',lambda:[]):
        assert client.post('/api/collect',headers=H).json()['inserted']==2
        items=client.get('/api/jobs?preferred_only=true',headers=H).json()['items']
        assert [j['location'] for j in items]==['Casablanca','Worldwide']
        client.put('/api/preferences',headers=H,json={'keywords':'Python','remote_only':False,'min_score':0})
        assert client.post('/api/collect',headers=H).json()['inserted']==1
        assert client.get('/api/jobs?preferred_only=true',headers=H).json()['total']==1

def test_jooble_receives_saved_keywords(client,monkeypatch):
    monkeypatch.setenv('JOOBLE_API_KEY','mock-key')
    seen=[]
    async def local(terms,remote_only):seen.append((terms,remote_only));return []
    async def empty():return []
    with patch.object(main,'jooble_morocco',local),patch.object(main,'remotive',empty),patch.object(main,'arbeitnow',empty),patch.object(main,'channels',lambda:[]):
        for terms in ['Django, NLP','Symfony']:
            client.put('/api/preferences',headers=H,json={'keywords':terms,'remote_only':False,'min_score':0})
            client.post('/api/collect',headers=H)
    assert seen==[(['Django','NLP'],False),(['Symfony'],False)]
