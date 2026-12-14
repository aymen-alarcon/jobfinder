from datetime import datetime,timedelta
import pendulum
import os
import httpx
from airflow import DAG
from airflow.operators.python import PythonOperator

def collect_jobs():
    response=httpx.post(os.getenv('API_URL','http://api:8000')+'/api/collect',headers={'Authorization':'Bearer '+os.environ['APP_TOKEN']},timeout=600)
    response.raise_for_status()
    result=response.json()
    if result['status']=='failed':raise RuntimeError(str(result['errors']))
    return result

with DAG('jobfinder_daily',start_date=pendulum.datetime(2026,12,1,tz="Africa/Casablanca"),schedule='0 10,18 * * *',catchup=False,max_active_runs=1,default_args={'retries':1,'retry_delay':timedelta(minutes=5)},tags=['jobfinder']) as dag:
    PythonOperator(task_id='collect_and_process',python_callable=collect_jobs)
