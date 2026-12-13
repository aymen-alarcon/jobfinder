import os, json, hashlib, threading
from datetime import timedelta
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from fastapi import FastAPI, Depends, HTTPException, Query, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select,func,or_
from sqlalchemy.orm import Session as DBSession
from .core import Base,engine,Session,Job,Preference,Run,JobAnalysis,Notification
from .processing import classify,score_job,normalize_url,search_terms,matches_keywords,geography,MOROCCO_WORDS
from .collectors import remotive,arbeitnow,jooble_morocco
from .intelligence import enrich
from .notifications import channels,send
collection_lock=threading.Lock()

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with Session() as db:
        if not db.get(Preference,1):db.add(Preference(id=1));db.commit()
    yield
app=FastAPI(title='JobFinder AI',version='1.0.0',lifespan=lifespan)

def get_db():
    with Session() as db:yield db

def auth(authorization: str | None=Header(default=None)):
    token=os.getenv('APP_TOKEN','')
    if not token or token=='change-this-long-random-token':
        raise HTTPException(503,'Set a secure APP_TOKEN in .env')
    import secrets
    if not authorization or not secrets.compare_digest(authorization,'Bearer '+token):
        raise HTTPException(401,'Invalid token')

class PreferencesIn(BaseModel):
    keywords: str=Field(max_length=1000)
    @field_validator("keywords")
    @classmethod
    def bounded_keywords(cls,value):
        if len(search_terms(value))>30:raise ValueError("Maximum 30 comma-separated search phrases")
        return value
    remote_only: bool=True
    min_score: int=Field(ge=0,le=100,default=0)

class JobIn(BaseModel):
    title: str=Field(min_length=1,max_length=500)
    url: str
    source: str=Field(min_length=1,max_length=100)
    company: str | None=None
    location: str | None=None
    description: str=''
    remote: bool=False

def job_dict(j):
    return {k:getattr(j,k) for k in ('id','title','company','location','description','url','source','category','remote','score','saved','first_seen','last_seen')}

def upsert(db,raw,allow_ai=False):
    try:url=normalize_url(raw['url'])
    except (KeyError,ValueError):return 'skipped'
    if not isinstance(raw.get('title'),str) or not raw['title'].strip():return 'skipped'
    job=db.scalar(select(Job).where(Job.url==url))
    status='updated' if job else 'inserted'
    if not job:
        job=Job(url=url,title=raw['title'],source=raw.get('source','Unknown'))
        db.add(job)
    for key in ('title','company','location','description','source','remote'):
        if key in raw:
            value=raw[key]
            if key in ('title','company','location','source') and isinstance(value,str):value=value.strip()[:{'title':500,'company':250,'location':250,'source':100}[key]]
            setattr(job,key,value)
    db.flush()
    fingerprint=hashlib.sha256((job.title+'\n'+(job.description or '')).encode()).hexdigest()
    analysis=db.get(JobAnalysis,job.id)
    if not analysis or analysis.fingerprint!=fingerprint:
        data=enrich(job.title,job.description or '',allow_ai)
        if not analysis:
            analysis=JobAnalysis(job_id=job.id,fingerprint=fingerprint,data=json.dumps(data));db.add(analysis)
        else:
            analysis.fingerprint=fingerprint;analysis.data=json.dumps(data);analysis.analyzed_at=datetime.now(timezone.utc)
    job.category=json.loads(analysis.data)['category']
    job.score=score_job(job.title,job.description or '',job.location,job.remote)
    job.last_seen=datetime.now(timezone.utc)
    return status

@app.get('/api/health')
def health(db:DBSession=Depends(get_db)):
    db.execute(select(func.count()).select_from(Job)).scalar()
    return {'status':'ok'}

@app.get('/api/jobs',dependencies=[Depends(auth)])
def jobs(q:str='',category:str='',remote_only:bool=False,saved_only:bool=False,page:int=Query(1,ge=1),limit:int=Query(20,ge=1,le=100),min_score:int=Query(0,ge=0,le=100),location:str='',preferred_only:bool=False,db:DBSession=Depends(get_db)):
    query=select(Job).where(Job.score>=min_score)
    if location:query=query.where(Job.location.ilike(f'%{location}%'))
    if q:query=query.where(or_(Job.title.ilike(f'%{q}%'),Job.company.ilike(f'%{q}%'),Job.description.ilike(f'%{q}%')))
    if category:query=query.where(Job.category==category)
    if remote_only:query=query.where(Job.remote.is_(True))
    if saved_only:query=query.where(Job.saved.is_(True))
    if preferred_only and not saved_only:
        p=db.get(Preference,1)
        terms=search_terms(p.keywords)
        records=db.scalars(query).all()
        records=[j for j in records if geography(j.location,j.remote)>0 and (not p.remote_only or j.remote) and j.score>=p.min_score and matches_keywords(j.title,j.description,terms)]
        records.sort(key=lambda j:(geography(j.location,j.remote),j.score,j.id),reverse=True)
        return {'total':len(records),'page':page,'items':[job_dict(j) for j in records[(page-1)*limit:page*limit]]}
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    results=db.scalars(query.order_by(Job.first_seen.desc()).offset((page-1)*limit).limit(limit)).all()
    return {'total':total,'page':page,'items':[job_dict(j) for j in results]}

@app.get('/api/jobs/{job_id}',dependencies=[Depends(auth)])
def job_detail(job_id:int,db:DBSession=Depends(get_db)):
    job=db.get(Job,job_id)
    if not job:raise HTTPException(404,'Job not found')
    return {**job_dict(job),'analysis':json.loads(a.data) if (a:=db.get(JobAnalysis,job.id)) else None}

@app.post('/api/jobs',dependencies=[Depends(auth)])
def add_job(payload:JobIn,db:DBSession=Depends(get_db)):
    result=upsert(db,payload.model_dump());
    if result=='skipped':raise HTTPException(422,'Invalid title or URL')
    db.commit()
    return {'status':result}

@app.post('/api/jobs/{job_id}/save',dependencies=[Depends(auth)])
def save_job(job_id:int,db:DBSession=Depends(get_db)):
    job=db.get(Job,job_id)
    if not job:raise HTTPException(404,'Job not found')
    job.saved=True;db.commit();return {'saved':True}

@app.delete('/api/jobs/{job_id}/save',dependencies=[Depends(auth)])
def unsave_job(job_id:int,db:DBSession=Depends(get_db)):
    job=db.get(Job,job_id)
    if not job:raise HTTPException(404,'Job not found')
    job.saved=False;db.commit();return {'saved':False}

@app.get('/api/preferences',dependencies=[Depends(auth)])
def preferences(db:DBSession=Depends(get_db)):
    p=db.get(Preference,1)
    return {'keywords':p.keywords,'remote_only':p.remote_only,'min_score':p.min_score}

@app.put('/api/preferences',dependencies=[Depends(auth)])
def update_preferences(data:PreferencesIn,db:DBSession=Depends(get_db)):
    p=db.get(Preference,1)
    for k,v in data.model_dump().items():setattr(p,k,v)
    db.commit();return data

@app.get('/api/runs',dependencies=[Depends(auth)])
def runs(db:DBSession=Depends(get_db)):
    return [{'id':r.id,'started':r.started,'status':r.status,'inserted':r.inserted,'updated':r.updated,'error':r.error} for r in db.scalars(select(Run).order_by(Run.id.desc()).limit(30)).all()]

@app.get('/api/stats',dependencies=[Depends(auth)])
def stats(db:DBSession=Depends(get_db)):
    return {'total':db.scalar(select(func.count()).select_from(Job)), 'saved':db.scalar(select(func.count()).select_from(Job).where(Job.saved.is_(True))), 'categories':dict(db.execute(select(Job.category,func.count()).group_by(Job.category)).all())}

@app.post('/api/collect',dependencies=[Depends(auth)])
async def collect(db:DBSession=Depends(get_db)):
    if not collection_lock.acquire(blocking=False):raise HTTPException(409,'Collection already running')
    try:return await collect_impl(db)
    finally:collection_lock.release()

async def collect_impl(db):
    run=Run();db.add(run);db.commit();db.refresh(run)
    errors=[];inserted=updated=0
    ai_remaining=max(0,min(50,int(os.getenv("AI_MAX_CALLS_PER_RUN","5"))))
    succeeded=0
    p=db.get(Preference,1)
    keywords=search_terms(p.keywords)
    remote_only=p.remote_only
    sources=[('Remotive',remotive),('Arbeitnow',arbeitnow)]
    if os.getenv('JOOBLE_API_KEY','').strip():
        sources.insert(0,('Jooble Morocco',lambda:jooble_morocco(keywords,remote_only)))
    for name,collector in sources:
        try:
            local_inserted=local_updated=0
            records=await collector()
            records=[r for r in records if geography(r.get('location'),r.get('remote',False))>0 and (not remote_only or r.get('remote')) and matches_keywords(r['title'],r.get('description'),keywords)]
            records.sort(key=lambda r:geography(r.get('location'),r.get('remote',False)),reverse=True)
            for raw in records:
                status=upsert(db,raw,allow_ai=ai_remaining>0)
                ai_remaining=max(0,ai_remaining-1)
                if status=='inserted':local_inserted+=1
                if status=='updated':local_updated+=1
            db.commit();inserted+=local_inserted;updated+=local_updated;succeeded+=1
        except Exception as exc:
            db.rollback()
            errors.append(f'{name}: {type(exc).__name__}')
    run=db.get(Run,run.id)
    run.inserted=inserted;run.updated=updated
    p=db.get(Preference,1)
    candidates=db.scalars(select(Job).where(Job.first_seen>=datetime.now(timezone.utc)-timedelta(days=7),Job.score>=p.min_score).order_by(Job.score.desc())).all()
    candidates=[j for j in candidates if geography(j.location,j.remote)>0 and (not remote_only or j.remote) and matches_keywords(j.title,j.description,keywords)]
    candidates.sort(key=lambda j:(geography(j.location,j.remote),j.score),reverse=True)
    for channel in channels():
        already=set(db.scalars(select(Notification.job_id).where(Notification.channel==channel)).all())
        selected=[j for j in candidates if j.id not in already][:5]
        if not selected:continue
        records=[Notification(job_id=j.id,channel=channel,status='pending') for j in selected]
        db.add_all(records);db.commit()
        try:
            send(channel,selected)
            for record in records:record.status='sent'
        except Exception:
            for record in records:record.status='uncertain'
            errors.append(channel+': delivery failed or uncertain; inspect notification records')
        db.commit()
    run.status='partial' if errors and succeeded else 'failed' if errors else 'success' 
    run.error='; '.join(errors) or None
    db.commit()
    return {'run_id':run.id,'status':run.status,'inserted':inserted,'updated':updated,'errors':errors}

@app.get('/api/notifications',dependencies=[Depends(auth)])
def notification_history(db:DBSession=Depends(get_db)):
    return [{'job_id':n.job_id,'channel':n.channel,'status':n.status} for n in db.scalars(select(Notification).order_by(Notification.id.desc()).limit(100))]
