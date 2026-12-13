import os, smtplib, ssl
from email.message import EmailMessage
import httpx

def channels():
    return [c for c, enabled in [('telegram',os.getenv('TELEGRAM_BOT_TOKEN') and os.getenv('TELEGRAM_CHAT_ID')),('email',os.getenv('SMTP_HOST') and os.getenv('DIGEST_TO') and os.getenv('SMTP_FROM'))] if enabled]

def send(channel, jobs):
    text='JobFinder AI | New opportunities\n\n'+'\n\n'.join(f'{j.title[:120]} — {(j.company or "Unknown")[:80]} ({j.score:.0f}/100)\n{j.location or "Unknown location"}\n{j.url}' for j in jobs)
    if channel=='telegram':
        with httpx.Client(timeout=20) as client:
            r=client.post('https://api.telegram.org/bot'+os.environ['TELEGRAM_BOT_TOKEN']+'/sendMessage',json={'chat_id':os.environ['TELEGRAM_CHAT_ID'],'text':text[:4000],'link_preview_options':{'is_disabled':True}});r.raise_for_status()
            if not r.json().get('ok'):raise RuntimeError('Telegram rejected digest')
    elif channel=='email':
        msg=EmailMessage();msg['Subject']='JobFinder AI daily digest';msg['From']=os.environ['SMTP_FROM'];msg['To']=os.environ['DIGEST_TO'];msg.set_content(text)
        with smtplib.SMTP(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','587')),timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv('SMTP_USER'):smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
            smtp.send_message(msg)
