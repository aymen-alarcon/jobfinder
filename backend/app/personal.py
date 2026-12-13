"""Local candidate profile, deterministic matching and reviewed application emails."""
import os, re, smtplib, ssl
from pathlib import Path
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from html import unescape
from .processing import folded, geography, search_terms

PRIVATE=Path(__file__).parent/'private'
NAME='Aymen Oumaalla'
LINKEDIN='https://www.linkedin.com/in/aymen-oumaalla-676b46268/'
GITHUB='https://github.com/aymen-alarcon/'
PORTFOLIO='https://aymen-alarcon.github.io/portfolio/'

def portfolio_url():
    return os.getenv('PORTFOLIO_URL','').strip() or PORTFOLIO
GROUPS={
 'AI / Data': 'Python,NumPy,Pandas,Matplotlib,Seaborn,Scikit-learn,Machine Learning,Classification,Regression,Feature Engineering,TensorFlow,Keras,PyTorch,CNN,MobileNetV2,Transfer Learning,YOLO,OpenCV,Object Detection,Computer Vision,Deep Learning,NLP,Generative AI,Tokenization,TF-IDF,Word2Vec,RNN,LSTM,GRU,Hugging Face,LangChain,LangGraph,RAG,Fine-tuning,MCP,OpenAI API,Azure AI Foundry,MLflow,MLOps,Streamlit,Joblib,Azure Machine Learning,Azure Data Factory,Data Lake Gen2,Apache Airflow,Data pipelines,Random Forest,Logistic Regression,Time series',
 'Web / DevOps': 'JavaScript,PHP,HTML5,CSS3,React,Laravel,Django,Tailwind CSS,Bootstrap,REST API,JWT,WordPress,PostgreSQL,MySQL,SQLite,MongoDB,Git,GitHub,GitHub Actions,Docker,Docker Compose,CI/CD,DVC,Azure Cloud,Figma,Jira,Scrum,Agile,Kanban,Database design,MVC,PDO',
 'ServiceNow': 'ServiceNow,CSA,ITSM,ITOM,CMDB,CSDM,Business Rules,Client Scripts,UI Policies,Flow Designer,Workflows,Subflows,Spokes,IRE,CMDB Health',
 'Creative': 'Photoshop,After Effects,Premiere Pro,CapCut,Motion graphics,Video editing,Canva,Wireframing,Design systems,Trello',
}
KNOWN={s for group in GROUPS.values() for s in group.split(',')}
ALIASES={'Scikit-learn':('sklearn','scikit learn'),'React':('react.js','reactjs'),'NLP':('natural language processing','traitement automatique du langage'),'REST API':('api rest','restful','rest fundamentals'),'Azure Machine Learning':('azure ml','azure ml designer','azure ml sdk'),'Apache Airflow':('airflow',),'Generative AI':('genai','ia generative','generative artificial intelligence'),'Machine Learning':('apprentissage automatique',),'Deep Learning':('apprentissage profond',),'YOLO':('yolov9','yolov9-c'),'CSA':('certified system administrator',),'Data Lake Gen2':('adls gen2','azure data lake gen2')}
# Recognized gaps are not a complete extraction of every possible requirement.
GAPS={'FastAPI','Symfony','Kubernetes','AWS','GCP','Java','Spring Boot','C++','C#','.NET','Go','Rust','TypeScript','Angular','Vue','Redis','Kafka','Spark','Databricks','Terraform','Ansible','Snowflake','Salesforce','SAP','CIS','CIS-ITSM','CAD','LLM'}

def clean(s):return folded(re.sub(r'<[^>]*>',' ',unescape(s or '')))
def has(text, phrase):return bool(re.search(r'(?<![\w])'+re.escape(folded(phrase))+r'(?![\w])',text))
def terms_present(text, catalog):
    return sorted(s for s in catalog if any(has(text,a) for a in (s,*ALIASES.get(s,()))))

def match(title,description,location,remote,keywords='',remote_only=False):
    t=clean(title); d=clean(description); text=t+' '+d
    matched=terms_present(text,KNOWN); gaps=terms_present(text,GAPS)
    count=len(matched)+len(gaps)
    skill=round(50*len(matched)/count) if count else 0
    terms=search_terms(keywords); hits=[k for k in terms if has(text,k)]
    keyword=25 if any(has(t,k) for k in terms) else 15 if hits else 0
    geo=geography(location,remote); loc=15 if geo==2 else 8 if geo==1 else 0
    senior=bool(re.search(r'\b(senior|lead|principal|staff engineer|expert|[5-9]\+?\s*(?:years|ans))\b',text))
    entry=bool(re.search(r'\b(junior|internship|intern|stagiaire|stage|pfe|entry.level|graduate|debutant)\b',text))
    level=0 if senior else 10 if entry else 5
    if remote_only and not remote:loc=0
    return {'score':skill+keyword+loc+level,'matched_skills':matched,'unconfirmed_skills':gaps,'keyword_hits':hits,'breakdown':{'skills':skill,'keywords':keyword,'location':loc,'experience':level},'recognized_skill_count':count,'experience':'senior signal' if senior else 'entry-level signal' if entry else 'unknown','note':'Heuristic match, not a hiring probability. Recognized mentions may be optional; unrecognized requirements are not assessed.'}

def profile():
    return {'name':NAME,'skills':{k:v.split(',') for k,v in GROUPS.items()},'linkedin':LINKEDIN,'github':GITHUB,'portfolio_url':portfolio_url(),'documents':['AI-CV.pdf','ServiceNow-CV.pdf']}

def valid_email(value):
    return bool(re.fullmatch(r'[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',value or ''))

def draft(job, details, language='auto'):
    title=' '.join(job.title.split()); company=' '.join((job.company or 'your team').split())
    text=clean(title+' '+(job.description or ''))
    # Select French when there is explicit French job-description evidence; user may override.
    fr=language=='fr' or (language=='auto' and bool(re.search(r'\b(stage|stagiaire|developpeur|ingenieur|recrutement|vous|missions|profil recherche)\b',text)))
    ai=job.category=='AI' or bool(re.search(r'\b(ai|ia|nlp|machine learning|data scientist|deep learning|llm|genai)\b',clean(title)))
    sn=job.category=='ServiceNow' or has(clean(title),'ServiceNow')
    cv='servicenow' if sn or not ai else 'ai'
    matched=details['matched_skills'][:8]; skills=', '.join(matched)
    if sn:
        en='I hold the ServiceNow CSA certification and have worked on training projects involving an IT request catalog and a mini-CMDB.'
        french='Titulaire de la certification ServiceNow CSA, j’ai réalisé des projets de formation portant sur un catalogue de demandes IT et une mini-CMDB.'
    elif ai:
        en='My AI training includes practical machine learning, NLP and computer vision work, including model evaluation and deployment experiments.'
        french='Ma formation en IA comprend des projets pratiques en machine learning, NLP et vision par ordinateur, avec évaluation de modèles et expérimentations de déploiement.'
    else:
        en='During my web development internship, I contributed to an expense and invoicing application, including features and forms.'
        french='Lors de mon stage en développement web, j’ai contribué à une application de gestion des dépenses et de facturation, notamment aux fonctionnalités et formulaires.'
    portfolio=portfolio_url()
    links=f'LinkedIn: {LINKEDIN}\nGitHub: {GITHUB}'+(f'\nPortfolio: {portfolio}' if portfolio else '')
    if fr:
        subject=f'Candidature – {title} – Aymen Oumaalla'
        body=f'Bonjour,\n\nJe souhaite vous proposer ma candidature au poste de {title}'+(f' chez {company}' if job.company else '')+'. Je suis en formation en développement full-stack et intelligence artificielle à YouCode UM6P.\n\n'+french+(f' Les compétences mentionnées dans votre annonce que je connais incluent : {skills}.' if skills else '')+'\n\nJe serais heureux d’échanger sur vos besoins et sur la manière dont je pourrais contribuer à votre équipe. Vous trouverez mon CV en pièce jointe ainsi que les liens vers mes profils et mon portfolio ci-dessous.\n\n'+links+'\n\nCordialement,\n'+NAME
    else:
        subject=f'Application – {title} – Aymen Oumaalla'
        body=f'Hello,\n\nI would like to apply for the {title} position'+(f' at {company}' if job.company else '')+'. I am currently training in full-stack development and artificial intelligence at YouCode UM6P.\n\n'+en+(f' My background includes the following skills mentioned in your listing: {skills}.' if skills else '')+'\n\nI would welcome the opportunity to discuss your requirements and how I could contribute. My CV is attached, and you can find my portfolio and professional profiles below.\n\n'+links+'\n\nKind regards,\n'+NAME
    return {'recipient':'','subject':subject,'body':body,'cv':cv,'language':'fr' if fr else 'en','source_url':job.url,'smtp_ready':smtp_ready()}

def smtp_ready():return all(os.getenv(k) for k in ('SMTP_HOST','SMTP_FROM','SMTP_USER','SMTP_PASSWORD'))

def message(recipient,subject,body,cv):
    if not valid_email(recipient):raise ValueError('Enter a verified recruitment email address.')
    if not subject.strip() or '\n' in subject or '\r' in subject:raise ValueError('Invalid subject.')
    if cv not in ('ai','servicenow'):raise ValueError('Invalid CV.')
    msg=EmailMessage();msg['To']=recipient;msg['From']=os.getenv('SMTP_FROM') or 'aymenoml2002@gmail.com';msg['Subject']=subject;msg['Date']=formatdate(localtime=True);msg['Message-ID']=make_msgid();msg.set_content(body)
    file=PRIVATE/('AI-CV.pdf' if cv=='ai' else 'ServiceNow-CV.pdf')
    msg.add_attachment(file.read_bytes(),maintype='application',subtype='pdf',filename='Aymen_Oumaalla_'+file.name)
    return msg

def deliver(msg):
    if not smtp_ready():raise RuntimeError('SMTP not configured')
    with smtplib.SMTP(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','587')),timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context());smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD']);smtp.send_message(msg)
