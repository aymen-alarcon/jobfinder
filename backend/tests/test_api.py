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
