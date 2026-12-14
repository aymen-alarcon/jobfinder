"""Manual application tracking; no email delivery. Google Sheets is optional."""
import os, json, re, hashlib
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from html import unescape
import httpx

SHEET_ID='1ASD76iB-mmBynRHKvtRz4wm0W2Zt7_wlwH7C5Qu9IMQ'
TAB='JobFinder Applications'
HEADERS=['Application ID','Company','Recruitment email','Applied at (Africa/Casablanca)','Job title','Original job URL','Posted at','Status']
EMAIL=re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}',re.I)
ROLE=re.compile(r'^(?:hr|rh|recruit(?:ment|ing|er)?|recrutement|careers?|jobs?|talent(?:acquisition)?|candidatures?|emploi)(?:[._-][a-z0-9]+)?$',re.I)

def posting_date(value):
    if value is None or value=='':return None
    try:
        if isinstance(value,(int,float)) and not isinstance(value,bool):
            d=datetime.fromtimestamp(value/1000 if value>10**11 else value,timezone.utc)
        elif isinstance(value,datetime):d=value
        else:d=datetime.fromisoformat(str(value).replace('Z','+00:00'))
        if not d.tzinfo:d=d.replace(tzinfo=timezone.utc)
        if d.year<1990 or d>datetime.now(timezone.utc):return None
        return d.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError,OSError):return None

def contact(job):
    # Only explicitly advertised role inboxes; never infer an address or harvest private contacts.
    text=unescape(job.description or '')
    candidates=[]
    for m in EMAIL.finditer(text):
        email=m.group(); local,domain=email.rsplit('@',1)
        if ROLE.fullmatch(local) and domain.lower() not in {'example.com','example.org','example.net'}:
            context=text[max(0,m.start()-180):m.end()+180]
            if re.search(r'apply|application|candidatur|recrut|recruit|send|envoy|postul|cv|resume',context,re.I):
                if email.lower() not in [x.lower() for x in candidates]:candidates.append(email)
    if len(candidates)==1:return {'recipient':candidates[0],'contact_source':job.url,'contact_note':'Public recruitment inbox mentioned in listing; verify before use.'}
    key=os.getenv('BRAVE_SEARCH_API_KEY','').strip()
    if key and job.company and not candidates:
        from urllib.parse import urlsplit
        company=' '.join(job.company.split())[:160]
        try:
            r=httpx.get('https://api.search.brave.com/res/v1/web/search',headers={'X-Subscription-Token':key,'Accept':'application/json'},params={'q':f'"{company}" recrutement careers email Morocco','count':8,'safesearch':'strict'},timeout=12)
            r.raise_for_status()
            found={}
            for result in r.json().get('web',{}).get('results',[]):
                url=result.get('url',''); host=urlsplit(url).hostname or ''
                snippet=unescape(str(result.get('title',''))+' '+str(result.get('description','')))
                if not url.startswith('https://') or company.casefold() not in snippet.casefold():continue
                for email in EMAIL.findall(snippet):
                    local,domain=email.rsplit('@',1)
                    # Domain must match the page hosting the advertised role inbox.
                    if ROLE.fullmatch(local) and (host==domain.lower() or host.endswith('.'+domain.lower())) and re.search(r'recrut|recruit|career|candidatur|apply|emploi',snippet,re.I):found[email.lower()]=url
            if len(found)==1:
                email,url=next(iter(found.items()))
                return {'recipient':email,'contact_source':url,'contact_note':'Suggested public role inbox from search result; verify company identity and current hiring instructions.'}
        except (httpx.HTTPError,ValueError,TypeError):pass
    return {'recipient':'','contact_source':None,'contact_note':'No unique public recruitment inbox found. Verify company careers page manually.'}

def application_id(job):return hashlib.sha256(job.url.encode()).hexdigest()[:32]

def sheet_sync(job,attempt):
    """Single-writer sync; check ID before append, use RAW values to prevent formulas."""
    import base64
    encoded=os.getenv('GOOGLE_SERVICE_ACCOUNT_B64','').strip()
    config=base64.b64decode(encoded).decode() if encoded else os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON','').strip()
    if not config:return 'not_configured'
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import Request
    from urllib.parse import quote
    credentials=Credentials.from_service_account_info(json.loads(config),scopes=['https://www.googleapis.com/auth/spreadsheets'])
    credentials.refresh(Request())
    sid=os.getenv('GOOGLE_SPREADSHEET_ID',SHEET_ID)
    base='https://sheets.googleapis.com/v4/spreadsheets/'+quote(sid,safe='')
    rng=quote("'"+TAB+"'!A:H",safe='')
    with httpx.Client(timeout=20,headers={'Authorization':'Bearer '+credentials.token}) as client:
        def checked(r):r.raise_for_status();return r.json()
        meta=checked(client.get(base,params={"fields":"sheets(properties(title))"}))
        if TAB not in [s['properties']['title'] for s in meta.get('sheets',[])]:
            checked(client.post(base+':batchUpdate',json={'requests':[{'addSheet':{'properties':{'title':TAB,'gridProperties':{'frozenRowCount':1}}}}]}))
        rows=checked(client.get(base+'/values/'+rng)).get('values',[])
        if not rows:
            checked(client.put(base+'/values/'+quote("'"+TAB+"'!A1:H1",safe=''),params={'valueInputOption':'RAW'},json={'values':[HEADERS]}))
        elif rows[0]!=HEADERS:raise ValueError('Unexpected tracker headers')
        aid=application_id(job)
        if any(r and r[0]==aid for r in rows[1:]):return 'synced'
        created=attempt.created
        if not created.tzinfo:created=created.replace(tzinfo=timezone.utc)
        posted=job.posted_at.isoformat() if job.posted_at else ''
        row=[aid,job.company or '',attempt.recipient,created.astimezone(ZoneInfo('Africa/Casablanca')).isoformat(timespec='seconds'),job.title,job.url,posted,'Applied (SMTP accepted)' if attempt.status=='sent' else 'Applied (manual confirmation)']
        checked(client.post(base+'/values/'+rng+':append',params={'valueInputOption':'RAW','insertDataOption':'INSERT_ROWS'},json={'values':[row]}))
    return 'synced'
