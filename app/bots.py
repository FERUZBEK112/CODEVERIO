import asyncio,json,logging,os
from fastapi import HTTPException
from .db import db
from . import main as m
log=logging.getLogger('codeverio.bots')
TEXT={
'open':('Akademiyani ochish','Открыть академию','Open academy'),
'welcome':('CODEVERIO — bilimdan loyihagacha. Darslarga kirish uchun profilni to‘ldiring.','CODEVERIO — от знаний к проекту. Заполните профиль для доступа к урокам.','CODEVERIO — from knowledge to projects. Complete your profile to access lessons.'),
'support':('Men CODEVERIO AI yordamchisiman. Savolingizni yozing. Administratorga yuborish: /ticket matn','Я AI-помощник CODEVERIO. Напишите вопрос. Передать администратору: /ticket текст','I am CODEVERIO’s AI support assistant. Ask a question. To contact the administrator: /ticket message'),
'saved':('Murojaatingiz saqlandi. Javob ilovadagi Support bo‘limida chiqadi.','Обращение сохранено. Ответ появится в разделе поддержки приложения.','Your ticket is saved. The reply will appear in the app’s support section.'),
'error':('AI hozir javob bera olmadi. /ticket orqali administratorga yozishingiz mumkin.','AI сейчас недоступен. Напишите администратору через /ticket.','AI is unavailable right now. Use /ticket to contact the administrator.'),
'paid':('To‘lov qabul qilindi. Doimiy tarif ochildi.','Платёж получен. Постоянный доступ открыт.','Payment received. Lifetime access unlocked.'),
'blocked':('Hisob bloklangan. @mrjvxrv bilan bog‘laning.','Аккаунт заблокирован. Свяжитесь с @mrjvxrv.','Account blocked. Contact @mrjvxrv.'),
'terms':('Tariflar bir martalik: Plus 50, AI Mentor 150, Markaz 300 Stars. AI kunlik limit bilan. Xarid — platforma mavjud bo‘lgan davrda shu tarifga kirish. To‘lov yordami: /paysupport.','Разовая оплата: Plus 50, AI Mentor 150, Центр 300 Stars. Дневные лимиты AI. Доступ действует в течение работы платформы. Помощь: /paysupport.','One-time: Plus 50, AI Mentor 150, Center 300 Stars. AI has daily quotas. Access lasts for the operating lifetime of the platform. Payment help: /paysupport.'),
}
def tr(k,lang):return TEXT[k][['uz','ru','en'].index(lang if lang in ['uz','ru','en'] else 'en')]
async def send(token,chat,text,markup=None):
    payload={'chat_id':chat,'text':text[:4000]}
    if markup:payload['reply_markup']=markup
    return await m.telegram(token,'sendMessage',payload)
def keyboard(lang,role):
    if not m.PUBLIC:return None
    return {'inline_keyboard':[[{'text':tr('open',lang),'web_app':{'url':m.PUBLIC+('/support?bot=support' if role=='support' else '/')}}]]}
def validate_order(oid,tid,amount,currency):
    with db() as c:
        r=c.execute('SELECT o.*,u.telegram_id,u.registered,u.blocked FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=?',(oid,)).fetchone()
        return dict(r) if r and r['telegram_id']==tid and r['amount']==amount and currency=='XTR' and r['status']=='pending' and r['registered'] and not r['blocked'] else None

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
            await send(token,cb['from']['id'],tr('support' if role=='support' else 'welcome',lang),keyboard(lang,role))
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
        await send(token,tid,'Welcome to CODEVERIO.\nChoose language / Tilni tanlang / Выберите язык',{'inline_keyboard':[[{'text':'O‘zbekcha','callback_data':'lang:uz'},{'text':'Русский','callback_data':'lang:ru'},{'text':'English','callback_data':'lang:en'}]]});return
    if text.startswith('/id'):
        await send(token,tid,f'Telegram ID: {tid}');return
    if u['blocked']:
        await send(token,tid,tr('blocked',lang));return
    if text.startswith('/terms') or text.startswith('/paysupport'):
        await send(token,tid,tr('terms',lang)+'\n@mrjvxrv\n/ticket ...');return
    if text.startswith('/ticket '):
        m.limit(f'ticket:{u["id"]}',5,3600)
        with db() as c:c.execute('INSERT INTO tickets(user_id,subject,body) VALUES(?,?,?)',(u['id'],'Telegram support',text[8:6000]))
        await send(token,tid,tr('saved',lang),keyboard(lang,role));return
    if text.startswith('/admin'):
        if m.admin(u):await send(token,tid,'CODEVERIO Admin',keyboard(lang,role))
        return
    if role=='support' and text:
        try:answer=await m.ai_answer(u,'support',text)
        except HTTPException:answer=tr('error',lang)
        await send(token,tid,answer,keyboard(lang,role));return
    await send(token,tid,tr('welcome',lang),keyboard(lang,role))
async def poll(token,role):
    with db() as c:r=c.execute('SELECT value FROM settings WHERE key=?',('offset:'+role,)).fetchone()
    offset=int(r[0]) if r else 0
    try:
        await m.telegram(token,'setMyCommands',{'commands':[{'command':'start','description':'Choose language / Start'},{'command':'language','description':'Change language'},{'command':'id','description':'Your Telegram ID'},{'command':'paysupport','description':'Payment support'},{'command':'terms','description':'Purchase terms'},{'command':'ticket','description':'Contact administrator'}]})
        if m.PUBLIC:await m.telegram(token,'setChatMenuButton',{'menu_button':{'type':'web_app','text':'CODEVERIO','web_app':{'url':m.PUBLIC+('/support?bot=support' if role=='support' else '/')}}})
    except Exception:log.warning('Bot setup pending: %s',role)
    while True:
        try:
            updates=await m.telegram(token,'getUpdates',{'offset':offset,'timeout':25,'allowed_updates':['message','callback_query','pre_checkout_query']})
            for update in updates:
                try:await handle(token,role,update)
                except Exception:
                    log.warning('Update processing failed: %s / %s',role,update.get('update_id'))
                    # Payment failures must retry; never silently acknowledge a lost purchase.
                    if update.get('message',{}).get('successful_payment'):raise
                offset=update['update_id']+1
                with db() as c:c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('offset:'+role,str(offset)))
        except asyncio.CancelledError:raise
        except Exception:
            log.warning('Bot connection retry: %s',role)
            await asyncio.sleep(5)
