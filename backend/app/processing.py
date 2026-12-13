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


import unicodedata
from html import unescape

def folded(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',unescape(value or '').casefold()) if not unicodedata.combining(c))

def search_terms(value):
    return list(dict.fromkeys(t.strip() for t in value.split(',') if t.strip()))

def matches_keywords(title, description, keywords):
    text=folded(title+' '+re.sub(r'<[^>]*>', ' ', description or ''))
    return not keywords or any(re.search(r'(?<!\w)'+re.escape(folded(k))+r'(?!\w)',text) for k in keywords)

MOROCCO_WORDS=('morocco','maroc','المغرب','casablanca','rabat','tanger','tangier','marrakech','marrakesh','agadir','fes','fez','meknes','oujda','kenitra','tetouan','el jadida','mohammedia','beni mellal','safi','nador','settat')
def geography(location, remote):
    text=folded(location)
    if any(re.search(r'(?<!\w)'+re.escape(w)+r'(?!\w)',text) for w in MOROCCO_WORDS):return 2
    if remote and any(re.search(r'(?<!\w)'+w+r'(?!\w)',text) for w in ('worldwide','anywhere','global','international','africa','emea')):return 1
    return 0
