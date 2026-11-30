"""Permission-scoped administration. Telegram IDs are verified at sign-in."""
import json
import os
from fastapi import Request
from .db import db


def register_routes(app, m):
    def audit(c, actor, action, target):
        c.execute('INSERT INTO audit(actor,action,target) VALUES(?,?,?)', (actor['id'], action, str(target)))

    def user_page(query='', status='all', page=1):
        page=max(1, min(page, 100000)); query=query.strip()[:120]
        # Escape LIKE metacharacters: searching for an underscore must remain literal.
        needle='%'+query.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        where="(u.name LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\' OR CAST(u.telegram_id AS TEXT) LIKE ? ESCAPE '\\' OR CAST(u.id AS TEXT)=?)"
        args=[needle,needle,needle,query]
        if status=='blocked':where+=' AND u.blocked=1'
        elif status=='registered':where+=' AND u.registered=1 AND u.blocked=0'
        elif status=='pending':where+=' AND u.registered=0'
        elif status!='all':m.fail(400,'invalid_status')
        with db() as c:
            total=c.execute('SELECT COUNT(*) FROM users u WHERE '+where,args).fetchone()[0]
            rows=c.execute('SELECT u.id,u.telegram_id,u.name,u.email,u.birth_year,u.region,u.registered,u.blocked,u.created, '
                           '(SELECT COUNT(*) FROM progress p WHERE p.user_id=u.id AND p.score>0) AS completed '
                           'FROM users u WHERE '+where+' ORDER BY u.id DESC LIMIT 50 OFFSET ?',args+[(page-1)*50]).fetchall()
        items=[]
        for row in rows:
            u=dict(row);u['staff_role']=m.staff_role(u);u['paid_plan']=m.paid_plan(u)
            u['admin_access']=u['staff_role'] in m.COMPLIMENTARY_ROLES
            u['plan']='center' if u['admin_access'] else u['paid_plan'];items.append(u)
        return {'items':items,'total':total,'page':page,'page_size':50}

    def staff_list():
        with db() as c:
            rows=[dict(r) for r in c.execute('SELECT s.*,u.id AS user_id,u.name AS account_name,u.registered FROM staff s LEFT JOIN users u ON u.telegram_id=s.telegram_id ORDER BY s.created DESC')]
            owners=[]
            for tid in sorted(m.ADMINS):
                u=c.execute('SELECT id,name,registered FROM users WHERE telegram_id=?',(tid,)).fetchone()
                owners.append({'telegram_id':tid,'role':'owner','display_name':u['name'] if u and u['name'] else 'CODEVERIO','user_id':u['id'] if u else None,'registered':u['registered'] if u else 0,'protected':True})
        return owners+[r|{'protected':False} for r in rows if r['telegram_id'] not in m.ADMINS]

    def announcements(all_rows=False):
        with db() as c:
            rows=c.execute('SELECT * FROM announcements '+('' if all_rows else 'WHERE published=1 ')+'ORDER BY id DESC LIMIT '+('100' if all_rows else '5')).fetchall()
        return [dict(r)|{'title':json.loads(r['title']),'body':json.loads(r['body'])} for r in rows]

    @app.get('/api/admin')
    def overview(req:Request):
        actor=m.require_admin(req);allowed=m.permissions(actor)
        data={'role':m.staff_role(actor),'permissions':sorted(allowed),'users':[],'tickets':[],'payments':[],'audit':[],'submissions':[],'staff':[],'announcements':[],'stats':{}}
        with db() as c:
            if 'users' in allowed:
                data['stats'].update({
                    'users':c.execute('SELECT COUNT(*) FROM users').fetchone()[0],
                    'registered':c.execute('SELECT COUNT(*) FROM users WHERE registered=1').fetchone()[0],
                    'progress':c.execute('SELECT COUNT(*) FROM progress WHERE score>0').fetchone()[0],
                    'new_week':c.execute("SELECT COUNT(*) FROM users WHERE created>=datetime('now','-7 days')").fetchone()[0]})
            if 'tickets' in allowed:
                data['tickets']=[dict(r) for r in c.execute('SELECT t.*,u.name FROM tickets t JOIN users u ON t.user_id=u.id ORDER BY t.id DESC LIMIT 200')]
                data['stats']['tickets']=c.execute("SELECT COUNT(*) FROM tickets WHERE status='open'").fetchone()[0]
            if 'payments' in allowed:
                data['payments']=[dict(r) for r in c.execute('SELECT p.*,u.name FROM purchases p JOIN users u ON u.id=p.user_id ORDER BY p.created DESC LIMIT 200')]
                data['stats']['purchases']=c.execute('SELECT COUNT(*) FROM purchases WHERE refunded=0').fetchone()[0]
                data['stats']['stars']=c.execute('SELECT COALESCE(SUM(amount),0) FROM purchases WHERE refunded=0').fetchone()[0]
                data['stats']['refunded']=c.execute('SELECT COALESCE(SUM(amount),0) FROM purchases WHERE refunded=1').fetchone()[0]
            if 'review' in allowed:
                data['submissions']=[dict(r) for r in c.execute('SELECT s.*,u.name,p.score FROM submissions s JOIN users u ON u.id=s.user_id LEFT JOIN progress p ON p.user_id=s.user_id AND p.lesson_id=s.lesson_id ORDER BY s.created DESC LIMIT 200')]
                data['stats']['pending_review']=c.execute("SELECT COUNT(*) FROM submissions WHERE feedback=''").fetchone()[0]
            if 'content' in allowed:data['stats']['lessons']=len(m.LESSONS)
            if 'audit' in allowed:
                data['audit']=[dict(r) for r in c.execute('SELECT a.*,u.name AS actor_name FROM audit a LEFT JOIN users u ON u.id=a.actor ORDER BY a.id DESC LIMIT 200')]
        if 'users' in allowed:
            data['user_page']=user_page();data['users']=data['user_page']['items']
        if 'staff' in allowed:data['staff']=staff_list()
        if 'announcements' in allowed:data['announcements']=announcements(True)
        return data

    @app.get('/api/admin/users')
    def users(req:Request,q:str='',status:str='all',page:int=1):
        m.require_admin(req,'users');return user_page(q,status,page)

    @app.get('/api/admin/users/{uid}')
    def user_detail(uid:int,req:Request):
        m.require_admin(req,'users')
        with db() as c:
            row=c.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
            if not row:m.fail(404,'user_not_found')
            u=dict(row)
            result={'user':m.public_user(u)|{'blocked':u['blocked'],'created':u['created']},
                    'progress':[dict(r) for r in c.execute('SELECT lesson_id,score,completed FROM progress WHERE user_id=? ORDER BY completed DESC',(uid,))],
                    'projects':[dict(r) for r in c.execute('SELECT lesson_id,url,description,feedback,created FROM submissions WHERE user_id=? ORDER BY created DESC',(uid,))]}
        return result

    @app.get('/api/admin/staff')
    def get_staff(req:Request):
        m.require_admin(req,'staff');return staff_list()

    @app.post('/api/admin/staff')
    async def save_staff(req:Request):
        actor=m.require_admin(req,'staff');d=await req.json()
        tid=d.get('telegram_id');role=d.get('role');name=str(d.get('display_name','')).strip()
        if type(tid) is not int or not 0<tid<2**52:m.fail(400,'invalid_telegram_id')
        if tid in m.ADMINS:m.fail(403,'owner_protected')
        if role not in ['admin','editor','mentor','support']:m.fail(400,'invalid_role')
        if len(name)<2 or len(name)>120:m.fail(400,'full_name_required')
        with db() as c:
            target=c.execute('SELECT blocked FROM users WHERE telegram_id=?',(tid,)).fetchone()
            if target and target[0]:m.fail(400,'unblock_before_assigning')
            old=c.execute('SELECT role FROM staff WHERE telegram_id=?',(tid,)).fetchone()
            if not old and c.execute('SELECT COUNT(*) FROM staff').fetchone()[0]>=100:m.fail(400,'staff_limit')
            c.execute('INSERT INTO staff(telegram_id,role,display_name,created_by) VALUES(?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET role=excluded.role,display_name=excluded.display_name',(tid,role,name,actor['id']))
            audit(c,actor,'staff_role:'+role,tid)
        return {'ok':True}

    @app.delete('/api/admin/staff/{tid}')
    def remove_staff(tid:int,req:Request):
        actor=m.require_admin(req,'staff')
        if tid in m.ADMINS:m.fail(403,'owner_protected')
        with db() as c:
            if not c.execute('SELECT 1 FROM staff WHERE telegram_id=?',(tid,)).fetchone():m.fail(404,'staff_not_found')
            c.execute('DELETE FROM staff WHERE telegram_id=?',(tid,))
            audit(c,actor,'staff_remove',tid)
        # Every request re-reads the role. Existing sessions immediately lose privileges.
        return {'ok':True}

    @app.patch('/api/admin/tickets/{tid}')
    async def ticket_status(tid:int,req:Request):
        actor=m.require_admin(req,'tickets');d=await req.json();status=d.get('status')
        if status not in ['open','closed']:m.fail(400,'invalid_status')
        with db() as c:
            if not c.execute('SELECT 1 FROM tickets WHERE id=?',(tid,)).fetchone():m.fail(404,'ticket_not_found')
            c.execute('UPDATE tickets SET status=? WHERE id=?',(status,tid))
            audit(c,actor,'ticket_status:'+status,tid)
        return {'ok':True}

    @app.get('/api/announcements')
    def public_announcements(req:Request):
        m.current(req);return announcements()

    async def save_announcement(req,aid=None):
        actor=m.require_admin(req,'announcements');d=await req.json()
        for field,maximum in [('title',140),('body',5000)]:
            if not isinstance(d.get(field),dict):m.fail(400,'three_languages_required')
            for lang in ['uz','ru','en']:
                value=d[field].get(lang)
                if not isinstance(value,str) or not value.strip() or len(value)>maximum:m.fail(400,'three_languages_required')
        if type(d.get('published')) is not bool:m.fail(400,'invalid_status')
        title=json.dumps({l:d['title'][l].strip() for l in ['uz','ru','en']},ensure_ascii=False)
        body=json.dumps({l:d['body'][l].strip() for l in ['uz','ru','en']},ensure_ascii=False)
        with db() as c:
            if aid is None:
                if c.execute('SELECT COUNT(*) FROM announcements').fetchone()[0]>=100:m.fail(400,'announcement_limit')
                aid=c.execute('INSERT INTO announcements(title,body,published,author) VALUES(?,?,?,?)',(title,body,int(d['published']),actor['id'])).lastrowid
            else:
                if not c.execute('SELECT 1 FROM announcements WHERE id=?',(aid,)).fetchone():m.fail(404,'announcement_not_found')
                c.execute('UPDATE announcements SET title=?,body=?,published=?,updated=CURRENT_TIMESTAMP WHERE id=?',(title,body,int(d['published']),aid))
            audit(c,actor,'announcement_publish' if d['published'] else 'announcement_draft',aid)
        return {'ok':True,'id':aid}

    @app.post('/api/admin/announcements')
    async def create_announcement(req:Request):return await save_announcement(req)

    @app.put('/api/admin/announcements/{aid}')
    async def update_announcement(aid:int,req:Request):return await save_announcement(req,aid)

    @app.delete('/api/admin/announcements/{aid}')
    def delete_announcement(aid:int,req:Request):
        actor=m.require_admin(req,'announcements')
        with db() as c:
            if not c.execute('SELECT 1 FROM announcements WHERE id=?',(aid,)).fetchone():m.fail(404,'announcement_not_found')
            c.execute('DELETE FROM announcements WHERE id=?',(aid,));audit(c,actor,'announcement_delete',aid)
        return {'ok':True}

    @app.get('/api/admin/system')
    def system_status(req:Request):
        m.require_admin(req,'system')
        from .bots import STATUS
        from .diagnostics import AI_STATUS, PROVIDER_STATUS
        return {'version':'1.2.1','owner_configured':bool(m.ADMINS),'bots':STATUS,'ai':AI_STATUS,'providers':{r:{**m.ai_providers.public_settings(r),**status} for r,status in PROVIDER_STATUS.items()},
                'ai_configured':bool(os.getenv('OPENAI_API_KEY')),'ai_model':os.getenv('OPENAI_MODEL','gpt-6.2-sol'),
                'ai_limits':m.config()['ai_limits'],'courses':len(m.COURSES),'lessons':len(m.LESSONS),
                'avatars':{'main':'/assets/brand/avatar-main.jpg','support':'/assets/brand/avatar-support.jpg'}}

    @app.post('/api/admin/system/check-ai')
    async def check_ai(req:Request):
        actor=m.require_admin(req,'system');m.limit('ai-diagnostic',2,300)
        from .diagnostics import check_all_connections
        providers=await check_all_connections()
        result={'state':'ready' if all(x['state']=='ready' for x in providers.values()) else 'check_providers','providers':providers}
        with db() as c:audit(c,actor,'ai_connection_check',result['state'])
        return result
