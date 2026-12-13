import httpx

# Public job-board JSON API; no login-wall scraping.
async def remotive():
    async with httpx.AsyncClient(timeout=25,follow_redirects=True) as client:
        r=await client.get('https://remotive.com/api/remote-jobs',params={'limit':100})
        r.raise_for_status()
        data=r.json()
    jobs=[]
    for item in data.get('jobs',[]):
        if not item.get('title') or not item.get('url'):continue
        jobs.append({'title':item['title'],'company':item.get('company_name'),'location':item.get('candidate_required_location'),'description':item.get('description') or '', 'url':item['url'],'source':'Remotive','remote':True})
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
        jobs.append({'title':item['title'],'company':item.get('company_name'),'location':item.get('location'),'description':item.get('description') or '', 'url':item['url'],'source':'Arbeitnow','remote':bool(item.get('remote'))})
    return jobs
