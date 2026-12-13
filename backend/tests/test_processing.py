from app.processing import normalize_url,classify,score_job

def test_url_normalization():
    assert normalize_url('https://EXAMPLE.com/jobs/123/?utm_source=x')=='https://example.com/jobs/123'

def test_categories():
    assert classify('Machine Learning Engineer')=='AI'
    assert classify('ServiceNow Developer')=='ServiceNow'
    assert classify('React frontend developer')=='Web'
    assert classify('Unrelated role')=='Other'

def test_score():
    assert score_job('AI Engineer','junior','Morocco',True)>score_job('Other','','Paris',False)
