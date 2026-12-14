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

def test_sort_before_pagination(client):
    for title,location,remote in [('Django Developer','Casablanca',False),('Junior AI Engineer','Worldwide',True),('AI Engineer','Rabat',False)]:
        assert client.post('/api/jobs',headers=H,json={**JOB,'title':title,'url':'https://example.com/'+title.replace(' ','-'),'location':location,'remote':remote,'description':'Python'}).status_code==200
    client.put('/api/preferences',headers=H,json={'keywords':'Python','remote_only':False,'min_score':0})
    for preferred in ('true','false'):
        base='/api/jobs?preferred_only='+preferred
        descending=client.get(base+'&sort=match_desc',headers=H).json()['items']
        scores=[j['score'] for j in descending]
        assert scores==sorted(scores,reverse=True)
        assert len(set(scores))>1
        ascending=client.get(base+'&sort=match_asc',headers=H).json()['items']
        assert [j['score'] for j in ascending]==sorted(scores)
        for i,job in enumerate(descending,1):
            result=client.get(base+f'&sort=match_desc&limit=1&page={i}',headers=H).json()
            assert result['total']==3 and result['items'][0]['id']==job['id']
        assert client.get(base+'&sort=morocco',headers=H).json()['items'][-1]['location']=='Worldwide'
        assert client.get(base+'&sort=newest',headers=H).json()['items'][0]['location']=='Rabat'
        assert client.get(base+'&sort=oldest',headers=H).json()['items'][0]['location']=='Casablanca'
    for job in descending:
        client.post(f"/api/jobs/{job['id']}/save",headers=H)
    assert [j['score'] for j in client.get('/api/jobs?saved_only=true&sort=match_desc',headers=H).json()['items']]==scores
    assert client.get('/api/jobs?sort=invalid',headers=H).status_code==422

def test_personal_match_and_application(client,monkeypatch):
    monkeypatch.delenv("PORTFOLIO_URL", raising=False)
    from email import policy
    from email.parser import BytesParser
    job={**JOB,'title':'Junior NLP Engineer','company':'Example AI','description':'Python NLP PyTorch Kubernetes','location':'Casablanca','remote':False}
    assert client.post('/api/jobs',headers=H,json=job).status_code==200
    j=client.get('/api/jobs',headers=H).json()['items'][0]; jid=j['id']; base=f'/api/jobs/{jid}/application'
    assert 'Python' in j['match']['matched_skills'] and 'Kubernetes' in j['match']['unconfirmed_skills']
    client.put('/api/preferences',headers=H,json={'keywords':'NLP','remote_only':False,'min_score':0})
    first=client.get('/api/jobs',headers=H).json()['items'][0]['score']
    client.put('/api/preferences',headers=H,json={'keywords':'PHP','remote_only':False,'min_score':0})
    assert client.get('/api/jobs',headers=H).json()['items'][0]['score']<first
    assert client.get('/api/profile').status_code==401
    d=client.get(base+'?language=en',headers=H).json();assert d['cv']=='ai' and d['recipient']=='' and 'Example AI' in d['body'] and 'Python' in d['body'] and 'github.com/aymen-alarcon/' in d['body']
    payload={k:d[k] for k in ('recipient','subject','body','cv')};payload['recipient']='recruitment@example.com'
    r=client.post(base+'/download',headers=H,json=payload);assert r.status_code==200
    msg=BytesParser(policy=policy.default).parsebytes(r.content);assert len(list(msg.iter_attachments()))==1
    assert "https://aymen-alarcon.github.io/portfolio/" in msg.get_body(preferencelist=("plain",)).get_content()
    assert "My CV is attached" in d["body"]
    assert client.get("/api/profile",headers=H).json()["documents"]==["AI-CV.pdf","ServiceNow-CV.pdf"]
    assert any(a.get_filename().endswith('AI-CV.pdf') for a in msg.iter_attachments())
    assert client.post(base+'/send',headers=H,json=payload).status_code==422
    assert client.post(base+'/confirm',headers=H,json=payload).status_code==422
    payload['confirmed']=True
    with patch.object(main.personal,'deliver') as deliver, patch.object(main.tracker,'sheet_sync',return_value='synced') as sync:
        first=client.post(base+'/confirm',headers=H,json=payload).json()
        second=client.post(base+'/confirm',headers=H,json=payload).json()
        assert first['status']=='manual_sent' and first['sheet_sync']=='synced'
        assert first['applied_at']==second['applied_at']
        assert deliver.call_count==0 and sync.call_count==2
    assert client.get(base,headers=H).json()['status']=='manual_sent'


def test_servicenow_draft(client,monkeypatch):
    monkeypatch.delenv("PORTFOLIO_URL", raising=False)
    client.post('/api/jobs',headers=H,json={**JOB,'title':'Développeur ServiceNow','company':'Example IT','description':'CSA, CMDB, Flow Designer','location':'Rabat','remote':False})
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id']
    d=client.get(f'/api/jobs/{jid}/application',headers=H).json()
    assert d['cv']=='servicenow' and d['language']=='fr' and 'CSA' in d['body']
    assert 'https://aymen-alarcon.github.io/portfolio/' in d['body']
    assert 'CV en pièce jointe' in d['body']
    assert client.post(f'/api/jobs/{jid}/application/download',headers=H,json={'recipient':'bad\n@example.com','subject':'Test','body':'Test','cv':'ai'}).status_code==422


def test_posted_and_contact(client):
    for i,posted in enumerate(['2025-02-01T12:00:00Z',None,'2025-01-01T00:00:00Z']):
        payload={**JOB,'url':f'https://sample.org/job/{i}','posted_at':posted,'description':'Apply by sending your CV to recrutement@sample.org'}
        assert client.post('/api/jobs',headers=H,json=payload).status_code==200
    jobs=client.get('/api/jobs?sort=newest',headers=H).json()['items']
    assert jobs[0]['posted_at'].startswith('2025-02-01') and jobs[-1]['posted_at'] is None
    jid=jobs[0]['id']; d=client.get(f'/api/jobs/{jid}/application',headers=H).json()
    assert d['recipient']=='recrutement@sample.org' and d['contact_source']==jobs[0]['url']
    client.post('/api/jobs',headers=H,json={**JOB,'url':jobs[0]['url']})
    assert client.get(f'/api/jobs/{jid}',headers=H).json()['posted_at'].startswith('2025-02-01')


def test_manual_sync_failure(client):
    client.post('/api/jobs',headers=H,json=JOB)
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id']; path=f'/api/jobs/{jid}/application/confirm'
    payload={'recipient':'recruitment@sample.org','confirmed':True}
    with patch.object(main.tracker,'sheet_sync',side_effect=RuntimeError('private')):
        r=client.post(path,headers=H,json=payload).json()
        assert r['sheet_sync']=='failed' and r['status']=='manual_sent'
    with patch.object(main.tracker,'sheet_sync',return_value='synced'):
        r2=client.post(path,headers=H,json=payload).json()
        assert r2['applied_at']==r['applied_at'] and r2['sheet_sync']=='synced'


def test_explicit_send_and_sync(client):
    client.post('/api/jobs',headers=H,json=JOB)
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id'];path=f'/api/jobs/{jid}/application'
    payload={'recipient':'careers@sample.org','subject':'Application','body':'Reviewed draft','cv':'ai','confirmed':True}
    with patch.object(main.personal,'smtp_ready',return_value=True),patch.object(main.personal,'deliver') as deliver,patch.object(main.tracker,'sheet_sync',side_effect=RuntimeError('offline')):
        assert client.post(path+'/send',headers=H,json={**payload,'confirmed':False}).status_code==422
        assert deliver.call_count==0
        result=client.post(path+'/send',headers=H,json=payload).json()
        assert result['status']=='sent' and result['sheet_sync']=='failed'
        assert client.post(path+'/send',headers=H,json=payload).status_code==409
        assert deliver.call_count==1
        with patch.object(main.tracker,'sheet_sync',return_value='synced'):
            retry=client.post(path+'/sync',headers=H).json()
            assert retry['sheet_sync']=='synced' and retry['applied_at']==result['applied_at']
            assert deliver.call_count==1

def test_uncertain_smtp_no_resend(client):
    client.post('/api/jobs',headers=H,json=JOB)
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id'];path=f'/api/jobs/{jid}/application'
    payload={'recipient':'careers@sample.org','subject':'Application','body':'Reviewed draft','cv':'ai','confirmed':True}
    with patch.object(main.personal,'smtp_ready',return_value=True),patch.object(main.personal,'deliver',side_effect=RuntimeError('offline')) as deliver,patch.object(main.tracker,'sheet_sync') as sync:
        assert client.post(path+'/send',headers=H,json=payload).status_code==502
        assert client.get(path,headers=H).json()['status']=='uncertain'
        assert client.post(path+'/send',headers=H,json=payload).status_code==409
        assert client.post(path+'/sync',headers=H).status_code==409
        assert deliver.call_count==1 and sync.call_count==0


def test_applied_section_and_external_application(client):
    assert client.post('/api/jobs',headers=H,json=JOB).status_code==200
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id']
    client.post(f'/api/jobs/{jid}/save',headers=H)
    with patch.object(main.personal,'deliver') as deliver,patch.object(main.tracker,'sheet_sync',return_value='synced') as sync:
        assert client.post(f'/api/jobs/{jid}/application/confirm',headers=H,json={'confirmed':True,'recipient':'careers@sample.org'}).status_code==200
        assert client.get('/api/jobs',headers=H).json()['total']==0
        assert client.get('/api/jobs?saved_only=true',headers=H).json()['total']==0
        a=client.get('/api/jobs?applied_only=true&preferred_only=true',headers=H).json()
        assert a['total']==1 and a['items'][0]['recipient']=='careers@sample.org'
        assert client.get('/api/stats',headers=H).json()['applied']==1
        ext={'company':'External Co','title':'Developer','url':'https://sample.org/external','confirmed':True,'applied_at':'2025-01-01T12:00:00Z'}
        assert client.post('/api/applications/manual',headers=H,json={**ext,'confirmed':False}).status_code==422
        assert client.post('/api/applications/manual',headers=H,json=ext).json()['sheet_sync']=='synced'
        assert client.post('/api/applications/manual',headers=H,json=ext).status_code==409
        a=client.get('/api/jobs?applied_only=true&limit=1&page=2',headers=H).json()
        assert a['total']==2 and a['items'][0]['company']=='External Co'
        assert a['items'][0]['recipient']==''
        assert deliver.call_count==0 and sync.call_count==2
    assert client.get('/api/jobs',headers=H).json()['total']==0


def test_sent_moves_and_uncertain_stays(client):
    client.post('/api/jobs',headers=H,json=JOB)
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id']
    with patch.object(main.personal,'smtp_ready',return_value=True),patch.object(main.personal,'deliver'),patch.object(main.tracker,'sheet_sync',return_value='failed'):
        r=client.post(f'/api/jobs/{jid}/application/send',headers=H,json={'recipient':'careers@sample.org','subject':'Application','body':'Reviewed','cv':'ai','confirmed':True})
        assert r.json()['sheet_sync']=='failed'
        assert client.get('/api/jobs',headers=H).json()['total']==0
        assert client.get('/api/jobs?applied_only=true',headers=H).json()['items'][0]['application_status']=='sent'
    client.post('/api/jobs',headers=H,json={**JOB,'url':'https://sample.org/uncertain'})
    jid=client.get('/api/jobs',headers=H).json()['items'][0]['id']
    with patch.object(main.personal,'smtp_ready',return_value=True),patch.object(main.personal,'deliver',side_effect=RuntimeError()):
        assert client.post(f'/api/jobs/{jid}/application/send',headers=H,json={'recipient':'careers@sample.org','subject':'Application','body':'Reviewed','cv':'ai','confirmed':True}).status_code==502
    assert client.get('/api/jobs',headers=H).json()['total']==1
    assert client.get('/api/jobs?applied_only=true',headers=H).json()['total']==1
