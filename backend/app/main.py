import os, json, hashlib, threading
from typing import Literal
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
from . import personal, tracker
from sqlalchemy import inspect, text
from fastapi.responses import Response
from .core import ApplicationAttempt
from sqlalchemy.exc import IntegrityError
collection_lock=threading.Lock()

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        if "posted_at" not in {c["name"] for c in inspect(conn).get_columns("jobs")}:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN posted_at TIMESTAMP" + (" WITH TIME ZONE" if engine.dialect.name=="postgresql" else "")))
    with Session() as db:
        if not db.get(Preference,1):db.add(Preference(id=1));db.commit()
        rescore(db);db.commit()
    yield
app=FastAPI(title='JobFinder AI',version='1.6.0',lifespan=lifespan)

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
    posted_at: datetime | None=None

def match_details(j,p):
    return personal.match(j.title,j.description,j.location,j.remote,p.keywords,p.remote_only)

def rescore(db):
    p=db.get(Preference,1)
    for j in db.scalars(select(Job)).yield_per(200):j.score=match_details(j,p)["score"]

def job_dict(j,p=None):
    result={k:getattr(j,k) for k in ('id','title','company','location','description','url','source','category','remote','score','saved','first_seen','last_seen','posted_at')}
    if p:result['match']=match_details(j,p)
    return result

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
    if (posted:=tracker.posting_date(raw.get("posted_at"))):job.posted_at=posted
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
    job.score=match_details(job,db.get(Preference,1))["score"]
    job.last_seen=datetime.now(timezone.utc)
    return status

@app.get('/api/health')
def health(db:DBSession=Depends(get_db)):
    db.execute(select(func.count()).select_from(Job)).scalar()
    return {'status':'ok'}

@app.get('/api/jobs',dependencies=[Depends(auth)])
def jobs(q:str='',category:str='',remote_only:bool=False,saved_only:bool=False,applied_only:bool=False,page:int=Query(1,ge=1),limit:int=Query(20,ge=1,le=100),min_score:int=Query(0,ge=0,le=100),location:str='',preferred_only:bool=False,sort:Literal['morocco','match_desc','match_asc','newest','oldest']='morocco',db:DBSession=Depends(get_db)):
    p=db.get(Preference,1)
    applied_ids=select(ApplicationAttempt.job_id).where(ApplicationAttempt.status.in_(['sent','manual_sent']))
    query=select(Job).where(Job.score>=min_score)
    if applied_only:
        query=query.where(Job.id.in_(applied_ids))
    else:
        query=query.where(Job.id.not_in(applied_ids))
    if location:query=query.where(Job.location.ilike(f'%{location}%'))
    if q:query=query.where(or_(Job.title.ilike(f'%{q}%'),Job.company.ilike(f'%{q}%'),Job.description.ilike(f'%{q}%')))
    if category:query=query.where(Job.category==category)
    if remote_only:query=query.where(Job.remote.is_(True))
    if saved_only and not applied_only:query=query.where(Job.saved.is_(True))
    if applied_only:
        query=query.join(ApplicationAttempt,ApplicationAttempt.job_id==Job.id)
        total=db.scalar(select(func.count()).select_from(query.subquery()))
        rows=db.execute(query.add_columns(ApplicationAttempt).order_by(ApplicationAttempt.created.desc(),Job.id.desc()).offset((page-1)*limit).limit(limit)).all()
        return {'total':total,'page':page,'items':[{**job_dict(j,p),'application_status':a.status,'applied_at':a.created,'recipient':a.recipient} for j,a in rows]}
    if (preferred_only and not saved_only) or sort=='morocco':
        records=db.scalars(query).all()
        if preferred_only and not saved_only:
            p=db.get(Preference,1)
            terms=search_terms(p.keywords)
            records=[j for j in records if geography(j.location,j.remote)>0 and (not p.remote_only or j.remote) and j.score>=p.min_score and matches_keywords(j.title,j.description,terms)]
        keys={
            'morocco':lambda j:(-geography(j.location,j.remote),-j.score,-j.id),
            'match_desc':lambda j:(-j.score,-j.id),
            'match_asc':lambda j:(j.score,-j.id),
            'newest':lambda j:(j.posted_at is None,-j.posted_at.timestamp() if j.posted_at else 0,-j.id),
            'oldest':lambda j:(j.posted_at is None,j.posted_at.timestamp() if j.posted_at else 0,j.id),
        }
        records.sort(key=keys[sort])
        return {'total':len(records),'page':page,'items':[job_dict(j,p) for j in records[(page-1)*limit:page*limit]]}
    ordering={
        'match_desc':(Job.score.desc(),Job.id.desc()),
        'match_asc':(Job.score.asc(),Job.id.desc()),
        'newest':(Job.posted_at.desc().nulls_last(),Job.id.desc()),
        'oldest':(Job.posted_at.asc().nulls_last(),Job.id.asc()),
    }
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    results=db.scalars(query.order_by(*ordering[sort]).offset((page-1)*limit).limit(limit)).all()
    return {'total':total,'page':page,'items':[job_dict(j,p) for j in results]}

@app.get('/api/jobs/{job_id}',dependencies=[Depends(auth)])
def job_detail(job_id:int,db:DBSession=Depends(get_db)):
    job=db.get(Job,job_id)
    if not job:raise HTTPException(404,'Job not found')
    return {**job_dict(job,db.get(Preference,1)),'analysis':json.loads(a.data) if (a:=db.get(JobAnalysis,job.id)) else None}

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
    db.flush();rescore(db);db.commit();return data

@app.get('/api/runs',dependencies=[Depends(auth)])
def runs(db:DBSession=Depends(get_db)):
    return [{'id':r.id,'started':r.started,'status':r.status,'inserted':r.inserted,'updated':r.updated,'error':r.error} for r in db.scalars(select(Run).order_by(Run.id.desc()).limit(30)).all()]

@app.get('/api/stats',dependencies=[Depends(auth)])
def stats(db:DBSession=Depends(get_db)):
    return {'total':db.scalar(select(func.count()).select_from(Job)), 'saved':db.scalar(select(func.count()).select_from(Job).where(Job.saved.is_(True),Job.id.not_in(select(ApplicationAttempt.job_id).where(ApplicationAttempt.status.in_(['sent','manual_sent']))))), 'applied':db.scalar(select(func.count()).select_from(ApplicationAttempt).where(ApplicationAttempt.status.in_(['sent','manual_sent']))), 'categories':dict(db.execute(select(Job.category,func.count()).group_by(Job.category)).all())}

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
    candidates=db.scalars(select(Job).where(Job.first_seen>=datetime.now(timezone.utc)-timedelta(days=7),Job.score>=p.min_score,Job.id.not_in(select(ApplicationAttempt.job_id).where(ApplicationAttempt.status.in_(['sent','manual_sent'])))).order_by(Job.score.desc())).all()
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


class ApplicationIn(BaseModel):
    recipient:str=Field(max_length=254)
    subject:str=Field(min_length=1,max_length=800)
    body:str=Field(min_length=1,max_length=16000)
    cv:Literal['ai','servicenow']
    confirmed:bool=False

@app.get('/api/profile',dependencies=[Depends(auth)])
def candidate_profile():return personal.profile()

@app.get('/api/jobs/{job_id}/application',dependencies=[Depends(auth)])
def application_draft(job_id:int,language:Literal['auto','fr','en']='auto',db:DBSession=Depends(get_db)):
    job=db.get(Job,job_id)
    if not job:raise HTTPException(404,'Job not found')
    result=personal.draft(job,match_details(job,db.get(Preference,1)),language)
    attempt=db.get(ApplicationAttempt,job_id)
    if attempt:
        result.update({'recipient':attempt.recipient,'contact_source':None,'contact_note':'Recorded application recipient.'})
    else:result.update(tracker.contact(job))
    result['status']=attempt.status if attempt else 'not_sent'
    return result

def build_application(job_id,data,db):
    if not db.get(Job,job_id):raise HTTPException(404,'Job not found')
    try:return personal.message(data.recipient,data.subject,data.body,data.cv)
    except ValueError as exc:raise HTTPException(422,str(exc))
    except OSError:raise HTTPException(503,'Private application documents are missing')

@app.post('/api/jobs/{job_id}/application/download',dependencies=[Depends(auth)])
def download_application(job_id:int,data:ApplicationIn,db:DBSession=Depends(get_db)):
    msg=build_application(job_id,data,db)
    return Response(msg.as_bytes(),media_type='message/rfc822',headers={'Content-Disposition':'attachment; filename="JobFinder-application.eml"','Cache-Control':'no-store'})

# Only an authenticated, explicitly confirmed request can send an application.
@app.post('/api/jobs/{job_id}/application/send',dependencies=[Depends(auth)])
def send_application(job_id:int,data:ApplicationIn,db:DBSession=Depends(get_db)):
    if not data.confirmed:raise HTTPException(422,'Review the application and confirm sending first.')
    with tracking_lock:
        job=db.get(Job,job_id)
        if not job:raise HTTPException(404,'Job not found')
        if db.get(ApplicationAttempt,job_id):raise HTTPException(409,'An application attempt already exists. Check its status; do not resend.')
        if not personal.smtp_ready():raise HTTPException(503,'SMTP is not configured.')
        msg=build_application(job_id,data,db)
        attempt=ApplicationAttempt(job_id=job_id,recipient=data.recipient,status='sending')
        db.add(attempt)
        try:db.commit()
        except IntegrityError:
            db.rollback();raise HTTPException(409,'An application attempt already exists.')
        try:personal.deliver(msg)
        except Exception:
            # SMTP errors can occur after the server accepted the message. Never retry automatically.
            attempt.status='uncertain';db.commit()
            raise HTTPException(502,'SMTP delivery could not be confirmed. Check Gmail Sent before taking any further action.')
        attempt.status='sent';attempt.created=datetime.now(timezone.utc);db.commit()
        try:sync=tracker.sheet_sync(job,attempt)
        except Exception:sync='failed'
        return {'status':attempt.status,'sheet_sync':sync,'applied_at':attempt.created}

class ConfirmApplication(BaseModel):
    recipient:str=Field(default='',max_length=254)
    confirmed:bool=False

tracking_lock=threading.Lock()
@app.post('/api/jobs/{job_id}/application/confirm',dependencies=[Depends(auth)])
def confirm_application(job_id:int,data:ConfirmApplication,db:DBSession=Depends(get_db)):
    if not data.confirmed or (data.recipient and not personal.valid_email(data.recipient)):raise HTTPException(422,'Confirm the application and enter a valid recipient if applicable.')
    with tracking_lock:
        job=db.get(Job,job_id)
        if not job:raise HTTPException(404,'Job not found')
        attempt=db.get(ApplicationAttempt,job_id)
        if not attempt:
            attempt=ApplicationAttempt(job_id=job_id,recipient=data.recipient,status='manual_sent');db.add(attempt);db.commit()
        elif attempt.recipient.lower()!=data.recipient.lower():raise HTTPException(409,'Application already recorded with another recipient.')
        elif attempt.status=='sending':raise HTTPException(409,'Delivery in progress or interrupted. Check Gmail Sent before confirming.')
        elif attempt.status!='manual_sent' and attempt.status!='sent':
            attempt.status='manual_sent';attempt.created=datetime.now(timezone.utc);db.commit()
        try:sync=tracker.sheet_sync(job,attempt)
        except Exception:sync='failed'
        return {'status':attempt.status,'sheet_sync':sync,'applied_at':attempt.created}

@app.post('/api/jobs/{job_id}/application/sync',dependencies=[Depends(auth)])
def retry_application_sync(job_id:int,db:DBSession=Depends(get_db)):
    with tracking_lock:
        job=db.get(Job,job_id);attempt=db.get(ApplicationAttempt,job_id)
        if not job or not attempt:raise HTTPException(404,'Application not found')
        if attempt.status not in ('sent','manual_sent'):raise HTTPException(409,'Application delivery is not confirmed.')
        try:sync=tracker.sheet_sync(job,attempt)
        except Exception:sync='failed'
        return {'status':attempt.status,'sheet_sync':sync,'applied_at':attempt.created}


class ExternalApplication(BaseModel):
    title:str=Field(min_length=1,max_length=500)
    company:str=Field(min_length=1,max_length=250)
    url:str=Field(min_length=1,max_length=4000)
    recipient:str=Field(default='',max_length=254)
    location:str=Field(default='',max_length=250)
    posted_at:datetime | None=None
    applied_at:datetime | None=None
    confirmed:bool=False

@app.post('/api/applications/manual',dependencies=[Depends(auth)])
def add_external_application(data:ExternalApplication,db:DBSession=Depends(get_db)):
    if not data.confirmed or not data.title.strip() or not data.company.strip():raise HTTPException(422,'Confirm that you already applied and enter the company and title.')
    if data.recipient and not personal.valid_email(data.recipient):raise HTTPException(422,'Invalid recruitment email.')
    try:url=normalize_url(data.url)
    except ValueError:raise HTTPException(422,'Enter a valid HTTP(S) job URL.')
    applied=tracker.posting_date(data.applied_at) if data.applied_at else datetime.now(timezone.utc)
    if applied is None:raise HTTPException(422,'Invalid or future application date.')
    with tracking_lock:
        job=db.scalar(select(Job).where(Job.url==url))
        if not job:
            upsert(db,{'title':data.title,'company':data.company,'url':url,'source':'Manual','location':data.location,'description':'','remote':False,'posted_at':data.posted_at})
            job=db.scalar(select(Job).where(Job.url==url))
        attempt=db.get(ApplicationAttempt,job.id)
        if attempt:
            raise HTTPException(409,'Application already recorded or delivery uncertain. Open the existing job to review or retry tracker sync.')
        attempt=ApplicationAttempt(job_id=job.id,recipient=data.recipient,status='manual_sent',created=applied)
        db.add(attempt)
        try:db.commit()
        except IntegrityError:
            db.rollback();raise HTTPException(409,'Application already recorded.')
        try:sync=tracker.sheet_sync(job,attempt)
        except Exception:sync='failed'
        return {'job_id':job.id,'status':attempt.status,'sheet_sync':sync,'applied_at':attempt.created}
