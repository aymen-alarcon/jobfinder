import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

def normalize_url(url):
    parts=urlsplit(url.strip())
    if parts.scheme not in ('http','https') or not parts.netloc:
        raise ValueError('Invalid job URL')
    query=urlencode(sorted((k,v) for k,v in parse_qsl(parts.query) if not k.lower().startswith(('utm_','ref','trk'))))
    return urlunsplit((parts.scheme.lower(),parts.netloc.lower(),parts.path.rstrip('/') or '/',query,''))

def classify(title,description=''):
    s=(title+' '+description).lower()
    patterns={'ServiceNow':['servicenow','itom','itsm'], 'AI':['machine learning','artificial intelligence','data scientist','llm','deep learning','ai engineer','ml engineer','nlp'], 'Web':['full stack','fullstack','frontend','front-end','backend','back-end','react','symfony','laravel','javascript','php developer']}
    for category,terms in patterns.items():
        if any(term in s for term in terms):return category
    return 'Other'

def score_job(title,description,location,remote):
    s=(title+' '+description).lower()
    score=15
    score+=35 if classify(title,description)!='Other' else 0
    score+=20 if remote else 0
    score+=20 if any(x in (location or '').lower() for x in ('morocco','maroc','worldwide','anywhere','global')) else 0
    score+=10 if any(x in s for x in ('junior','intern','stage','entry level')) else 0
    return min(100,score)
