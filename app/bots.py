import asyncio,json,logging,os,hashlib,time
from datetime import datetime,timezone
from fastapi import HTTPException
from .db import db
from . import main as m
log=logging.getLogger('codeverio.bots')
STATUS={role:{'state':'not_started','avatar':'not_checked','last_poll':None} for role in ['main','support']}
TEXT={
'open':('Akademiyani ochish','Открыть академию','Open academy'),
'welcome':('CODEVERIO — bilimdan loyihagacha. Darslarga kirish uchun profilni to‘ldiring.','CODEVERIO — от знаний к проекту. Заполните профиль для доступа к урокам.','CODEVERIO — from knowledge to projects. Complete your profile to access lessons.'),
'support':('Men CODEVERIO AI yordamchisiman. Savolingizni yozing. Administratorga yuborish: /ticket matn','Я AI-помощник CODEVERIO. Напишите вопрос. Передать администратору: /ticket текст','I am CODEVERIO’s AI support assistant. Ask a question. To contact the administrator: /ticket message'),
'saved':('Murojaatingiz saqlandi. Javob ilovadagi Support bo‘limida chiqadi.','Обращение сохранено. Ответ появится в разделе поддержки приложения.','Your ticket is saved. The reply will appear in the app’s support section.'),
'error':('AI hozir javob bera olmadi. /ticket orqali administratorga yozishingiz mumkin.','AI сейчас недоступен. Напишите администратору через /ticket.','AI is unavailable right now. Use /ticket to contact the administrator.'),
'paid':('To‘lov qabul qilindi. Doimiy tarif ochildi.','Платёж получен. Постоянный доступ открыт.','Payment received. Lifetime access unlocked.'),
'blocked':('Hisob bloklangan. @mrjvxrv bilan bog‘laning.','Аккаунт заблокирован. Свяжитесь с @mrjvxrv.','Account blocked. Contact @mrjvxrv.'),
'admin_denied':('Bu hisobga admin roli berilmagan. /id orqali Telegram ID raqamingizni oling va @mrjvxrv bilan bog‘laning.','У этого аккаунта нет роли администратора. Узнайте Telegram ID командой /id и обратитесь к @mrjvxrv.','This account has no admin role. Get your Telegram ID with /id and contact @mrjvxrv.'),
'admin_access':('Admin uchun bepul: Plus, AI Mentor va O‘quv markazi imkoniyatlari ochiq. Stars to‘lovi kerak emas. Imtiyoz admin rolingiz davomida amal qiladi.','Администратору бесплатно: доступны Plus, AI Mentor и Центр. Оплата Stars не нужна. Доступ действует, пока назначена роль администратора.','Complimentary admin access: Plus, AI Mentor and Center features are included. No Stars payment is needed. Access lasts while your admin role is active.'),
'plan':('Sizning tarifingiz','Ваш тариф','Your membership'),
'ai_quota':('AI so‘rov / kun (barcha AI yordamchilar uchun umumiy)','AI-запросов в день (общий лимит всех AI-помощников)','AI requests per day (shared across all AI assistants)'),
'terms':('Tariflar bir martalik: Plus 50, AI Mentor 150, Markaz 300 Stars. AI kunlik limit bilan. Xarid — platforma mavjud bo‘lgan davrda shu tarifga kirish. To‘lov yordami: /paysupport.','Разовая оплата: Plus 50, AI Mentor 150, Центр 300 Stars. Дневные лимиты AI. Доступ действует в течение работы платформы. Помощь: /paysupport.','One-time: Plus 50, AI Mentor 150, Center 300 Stars. AI has daily quotas. Access lasts for the operating lifetime of the platform. Payment help: /paysupport.'),
}
def tr(k,lang):return TEXT[k][['uz','ru','en'].index(lang if lang in ['uz','ru','en'] else 'en')]
def plan_summary(u,lang):
    p=m.plan(u)
    return (tr('admin_access',lang) if m.admin_access(u) else tr('plan',lang)+': '+{'free':'Free','plus':'Plus','mentor':'AI Mentor','center':'Center'}[p])+'\n'+str(m.config()['ai_limits'][p])+' '+tr('ai_quota',lang)
def welcome(u,lang,role):
    text=tr('support' if role=='support' else 'welcome',lang)
    return text+('\n\n'+plan_summary(u,lang) if m.admin_access(u) else '')
async def send(token,chat,text,markup=None):
    payload={'chat_id':chat,'text':text[:4000]}
    if markup:payload['reply_markup']=markup
    return await m.telegram(token,'sendMessage',payload)
def keyboard(lang,role):
    if not m.PUBLIC:return None
    return {'inline_keyboard':[[{'text':tr('open',lang),'web_app':{'url':m.PUBLIC+('/support?bot=support' if role=='support' else '/')}}]]}

async def greeting(token,tid,role):
    caption='CODEVERIO'+(' SUPPORT' if role=='support' else '')+'\n\nChoose language\nTilni tanlang · Выберите язык'
    markup={'inline_keyboard':[[{'text':'🇺🇿 O‘zbekcha','callback_data':'lang:uz'}],[{'text':'🇷🇺 Русский','callback_data':'lang:ru'},{'text':'🇬🇧 English','callback_data':'lang:en'}]]}
    with db() as c:cached=c.execute('SELECT value FROM settings WHERE key=?',('greeting_photo:v1:'+role,)).fetchone()
    try:
        payload={'chat_id':tid,'caption':caption,'reply_markup':markup}
        if cached:await m.telegram(token,'sendPhoto',payload|{'photo':cached[0]})
        else:
            result=await m.telegram_file(token,'sendPhoto',{'chat_id':str(tid),'caption':caption,'reply_markup':json.dumps(markup)},m.BASE/'web/brand'/('avatar-'+role+'.jpg'))
            if result.get('photo'):
                with db() as c:c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('greeting_photo:v1:'+role,result['photo'][-1]['file_id']))
    except Exception:
        with db() as c:c.execute('DELETE FROM settings WHERE key=?',('greeting_photo:v1:'+role,))
        await send(token,tid,caption,markup)

async def setup(token,role):
    identity=await m.telegram(token,'getMe',{})
    STATUS[role].update(state='connected',username=identity.get('username'),bot_id=identity['id'])
    webhook=await m.telegram(token,'getWebhookInfo',{})
    if webhook.get('url'):await m.telegram(token,'deleteWebhook',{'drop_pending_updates':False})
    await m.telegram(token,'setMyCommands',{'commands':[{'command':'start','description':'Choose language / Start'},{'command':'language','description':'Change language'},{'command':'id','description':'Your Telegram ID'},{'command':'plan','description':'Your plan / Tarifingiz / Ваш тариф'},{'command':'admin','description':'Admin panel (staff only)'},{'command':'paysupport','description':'Payment support'},{'command':'terms','description':'Purchase terms'},{'command':'ticket','description':'Contact administrator'}]})
    if m.PUBLIC:await m.telegram(token,'setChatMenuButton',{'menu_button':{'type':'web_app','text':'CODEVERIO','web_app':{'url':m.PUBLIC+('/support?bot=support' if role=='support' else '/')}}})
    path=m.BASE/'web/brand'/('avatar-'+role+'.jpg')
    version='v1.1:'+str(identity['id'])+':'+hashlib.sha256(path.read_bytes()).hexdigest()
    with db() as c:installed=c.execute('SELECT value FROM settings WHERE key=?',('branding:'+role,)).fetchone()
    if not installed or installed[0]!=version:
        await m.telegram(token,'setMyName',{'name':'CODEVERIO'+(' Support' if role=='support' else '')})
        for lang in ['', 'uz','ru']:
            idx={'':2,'uz':0,'ru':1}[lang]
            short=(['IT ta’limi: 20 yo‘nalish, amaliy darslar va AI ustoz. UZ · RU · EN.','IT-обучение: 20 направлений, практика и AI-наставник. UZ · RU · EN.','Learn IT: 20 paths, hands-on lessons and an AI tutor. UZ · RU · EN.'] if role=='main' else ['CODEVERIO AI yordamchisi. Savollar, hisob va to‘lov bo‘yicha yordam.','AI-помощник CODEVERIO. Вопросы, аккаунт и помощь с оплатой.','CODEVERIO AI support. Learning, account and payment help.'])[idx]
            description=(['CODEVERIO — bilimdan loyihagacha.\n\n20 IT yo‘nalishi, 60 bepul boshlang‘ich dars, mashqlar va AI ustoz. Tilni tanlang, profil yarating va o‘rganishni boshlang.\n\nDirektor: Feruzbek Mirazizovich\nYordam: @mrjvxrv','CODEVERIO — от знаний к проекту.\n\n20 IT-направлений, 60 бесплатных вводных уроков, практика и AI-наставник. Выберите язык и заполните профиль.\n\nДиректор: Feruzbek Mirazizovich\nПоддержка: @mrjvxrv','CODEVERIO — from knowledge to projects.\n\n20 IT paths, 60 free introductory lessons, practice and AI tutoring. Choose your language and complete your profile to start.\n\nDirector: Feruzbek Mirazizovich\nSupport: @mrjvxrv'][idx] if role=='main' else tr('support',lang or 'en')+'\n\n/start · /ticket · /paysupport')
            await m.telegram(token,'setMyShortDescription',{'short_description':short,'language_code':lang})
            await m.telegram(token,'setMyDescription',{'description':description,'language_code':lang})
        await m.telegram_file(token,'setMyProfilePhoto',{'photo':json.dumps({'type':'static','photo':'attach://avatar'})},path,field='avatar')
        with db() as c:c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('branding:'+role,version))
    STATUS[role]['avatar']='installed'
    log.warning('Bot ready: %s @%s; avatar installed',role,identity.get('username',''))
def validate_order(oid,tid,amount,currency):
    with db() as c:
        r=c.execute('SELECT o.*,u.telegram_id,u.registered,u.blocked FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=?',(oid,)).fetchone()
    if not r or r['telegram_id']!=tid or r['amount']!=amount or currency!='XTR' or r['status']!='pending' or not r['registered'] or r['blocked'] or r['plan'] not in m.PLANS:return None
    # An old invoice must not charge someone promoted to admin or already upgraded.
    u={'id':r['user_id'],'telegram_id':r['telegram_id']}
    return dict(r) if m.RANK[m.plan(u)]<m.RANK[r['plan']] else None

def fulfill(payment,tid):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        charge=payment.get('telegram_payment_charge_id','')
        if not charge:raise ValueError('missing charge')
        if c.execute('SELECT 1 FROM purchases WHERE charge_id=?',(charge,)).fetchone():return False
        r=c.execute('SELECT o.*,u.telegram_id FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=?',(payment.get('invoice_payload'),)).fetchone()
        if not r or r['telegram_id']!=tid or payment.get('currency')!='XTR' or r['amount']!=payment.get('total_amount'):raise ValueError('payment mismatch')
        c.execute('INSERT INTO purchases(charge_id,user_id,plan,amount) VALUES(?,?,?,?)',(charge,r['user_id'],r['plan'],r['amount']))
        c.execute("UPDATE orders SET status='paid' WHERE id=?",(r['id'],))
    return True
async def handle(token,role,update):
    if 'pre_checkout_query' in update:
        q=update['pre_checkout_query'];valid=role=='main' and validate_order(q['invoice_payload'],q['from']['id'],q['total_amount'],q['currency'])
        await m.telegram(token,'answerPreCheckoutQuery',{'pre_checkout_query_id':q['id'],'ok':bool(valid),**({} if valid else {'error_message':'Order unavailable. Open CODEVERIO and try again.'})});return
    cb=update.get('callback_query')
    if cb:
        u=m.tg_user(cb['from']);data=cb.get('data','')
        if data.startswith('lang:') and data[5:] in ['uz','ru','en']:
            lang=data[5:]
            with db() as c:c.execute('UPDATE users SET language=? WHERE id=?',(lang,u['id']))
            await m.telegram(token,'answerCallbackQuery',{'callback_query_id':cb['id']})
            await send(token,cb['from']['id'],welcome(u,lang,role),keyboard(lang,role))
        return
    msg=update.get('message',{})
    if not msg.get('from') or msg.get('chat',{}).get('type')!='private':return
    tid=msg['from']['id'];u=m.tg_user(msg['from']);lang=u['language'];text=msg.get('text','')
    if role=='main' and text.startswith('/start link_'):
        try:
            m.link_telegram(text.split('link_',1)[1].strip(),tid)
            await send(token,tid,('Hisob ulandi. / Akкаунт подключён. / Account linked.'),keyboard(lang,role))
        except HTTPException:
            await send(token,tid,'Havola eskirgan yoki hisob band. / Ссылка истекла или аккаунт уже связан. / Link expired or account already linked. @mrjvxrv')
        return
    if 'successful_payment' in msg:
        if role!='main':return
        if fulfill(msg['successful_payment'],tid):await send(token,tid,tr('paid',lang),keyboard(lang,role))
        return
    if text.startswith('/start') or text.startswith('/language'):
        await greeting(token,tid,role);return
    if text.startswith('/id'):
        await send(token,tid,f'Telegram ID: {tid}');return
    if u['blocked']:
        await send(token,tid,tr('blocked',lang));return
    if text.split('@',1)[0].split(' ',1)[0]=='/plan':
        await send(token,tid,plan_summary(u,lang),keyboard(lang,role));return
    if text.startswith('/terms') or text.startswith('/paysupport'):
        await send(token,tid,tr('terms',lang)+'\n@mrjvxrv\n/ticket ...');return
    if text.startswith('/ticket '):
        m.limit(f'ticket:{u["id"]}',5,3600)
        with db() as c:c.execute('INSERT INTO tickets(user_id,subject,body) VALUES(?,?,?)',(u['id'],'Telegram support',text[8:6000]))
        await send(token,tid,tr('saved',lang),keyboard(lang,role));return
    if text.startswith('/admin'):
        if m.admin(u):
            markup={'inline_keyboard':[[{'text':'CODEVERIO Admin','web_app':{'url':m.PUBLIC+('/support?bot=support' if role=='support' else '/')+'#admin'}}]]} if m.PUBLIC else None
            await send(token,tid,'CODEVERIO Admin · '+m.staff_role(u)+('\n\n'+plan_summary(u,lang) if m.admin_access(u) else ''),markup)
        else:await send(token,tid,tr('admin_denied',lang))
        return
    if role=='support' and text:
        try:answer=await m.ai_answer(u,'support',text)
        except HTTPException:answer=tr('error',lang)
        await send(token,tid,answer,keyboard(lang,role));return
    await send(token,tid,welcome(u,lang,role),keyboard(lang,role))
async def poll(token,role):
    with db() as c:r=c.execute('SELECT value FROM settings WHERE key=?',('offset:'+role,)).fetchone()
    offset=int(r[0]) if r else 0
    setup_done=False;next_setup=0
    while True:
        try:
            if not setup_done and time.monotonic()>=next_setup:
                try:await setup(token,role);setup_done=True
                except Exception:
                    STATUS[role]['avatar']='pending';next_setup=time.monotonic()+300
                    log.warning('Bot branding setup pending: %s',role)
            updates=await m.telegram(token,'getUpdates',{'offset':offset,'timeout':25,'allowed_updates':['message','callback_query','pre_checkout_query']})
            STATUS[role].update(state='polling',last_poll=datetime.now(timezone.utc).isoformat())
            for update in updates:
                try:await handle(token,role,update)
                except Exception:
                    log.warning('Update processing failed: %s / %s',role,update.get('update_id'))
                    # Payment failures must retry; never silently acknowledge a lost purchase.
                    if update.get('message',{}).get('successful_payment'):raise
                offset=update['update_id']+1
                with db() as c:c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('offset:'+role,str(offset)))
        except asyncio.CancelledError:raise
        except Exception as exc:
            detail=exc.detail if isinstance(exc,HTTPException) else 'connection_error'
            STATUS[role]['state']=detail
            log.warning('Bot connection retry: %s (%s)',role,detail)
            await asyncio.sleep(5)
