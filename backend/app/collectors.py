import httpx
from .tracker import posting_date

# Public job-board JSON API; no login-wall scraping.
async def remotive():
    async with httpx.AsyncClient(timeout=25,follow_redirects=True) as client:
        r=await client.get('https://remotive.com/api/remote-jobs',params={})
        r.raise_for_status()
        data=r.json()
    jobs=[]
    for item in data.get('jobs',[]):
        if not item.get('title') or not item.get('url'):continue
        jobs.append({'title':item['title'],'company':item.get('company_name'),'location':item.get('candidate_required_location'),'description':item.get('description') or '', 'url':item['url'],'source':'Remotive','remote':True,'posted_at':posting_date(item.get('publication_date'))})
    return jobs

# Another public JSON API, subject to the provider's usage terms.
async def arbeitnow():
    async with httpx.AsyncClient(timeout=25,follow_redirects=True) as client:
        r=await client.get('https://www.arbeitnow.com/api/job-board-api')
        r.raise_for_status()
        data=r.json()
    jobs=[]
    for item in data.get('data',[]):
        if not item.get('title') or not item.get('url'):continue
        jobs.append({'title':item['title'],'company':item.get('company_name'),'location':item.get('location'),'description':item.get('description') or '', 'url':item['url'],'source':'Arbeitnow','remote':bool(item.get('remote')),'posted_at':posting_date(item.get('created_at'))})
    return jobs


async def jooble_morocco(keywords, remote_only=False):
    import os
    key=os.getenv('JOOBLE_API_KEY','').strip()
    if not key:return []
    jobs=[]
    async with httpx.AsyncClient(timeout=20,follow_redirects=False) as client:
        # One request per saved phrase, bounded by API preference validation.
        for term in (keywords or [''])[:30]:
            r=await client.post('https://ma.jooble.org/api/'+key,json={'keywords':term,'location':'Maroc','page':'1'})
            r.raise_for_status()
            for item in r.json().get('jobs',[]):
                if not item.get('title') or not item.get('link'):continue
                import re
                remote=bool(re.search(r'\b(remote|télétravail|teletravail|à distance)\b',item['title']+' '+str(item.get('type') or ''),re.I))
                jobs.append(dict(title=item['title'],company=item.get('company'),location=item.get('location'),description=item.get('snippet') or '',url=item['link'],source='Jooble Morocco',remote=remote))
    return jobs
