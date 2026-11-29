import unittest, tempfile,os,json,time,hmac,hashlib
from urllib.parse import urlencode
from unittest.mock import AsyncMock,patch
os.environ['RUN_BOTS']='false';os.environ['COOKIE_SECURE']='false'
from fastapi.testclient import TestClient
from fastapi import HTTPException
from app import main,db as database,bots

class CodeverioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();database.PATH=self.tmp.name+'/test.db';database.init()
        self.client=TestClient(main.app);self.client.__enter__();main.ADMINS=set()
    def tearDown(self):
        self.client.__exit__(None,None,None);self.tmp.cleanup()
    def register(self,client=None,email='learner@example.test'):
        return (client or self.client).post('/api/auth/register',json={'name':'Test Student Name','birth_year':2009,'region':'Tashkent','goal':'Python','device':'computer','experience':'beginner','language':'uz','consent':True,'email':email,'password':'test-password-123'})
    def telegram_user(self,tid=123,registered=True):
        u=main.tg_user({'id':tid,'language_code':'uz'})
        with database.db() as c:c.execute('UPDATE users SET registered=?,name=? WHERE id=?',(int(registered),'Telegram Test',u['id']))
        token=main.login_response(u['id']).headers['set-cookie'].split(';')[0].split('=',1)[1]
        self.client.cookies.set('cv_session',token)
        return u
    def test_public_cannot_read_courses_or_lessons(self):
        for path in ['/api/courses','/api/lessons/python-1','/api/progress','/api/admin','/api/projects','/api/notes/python-1']:
            self.assertEqual(self.client.get(path).status_code,401,path)
    def test_profile_required_for_telegram(self):
        self.telegram_user(registered=False)
        self.assertEqual(self.client.get('/api/lessons/python-1').status_code,403)
        self.assertEqual(self.client.get('/api/me').status_code,200)
    def test_registration_and_login(self):
        self.assertEqual(self.register().status_code,200)
        self.assertEqual(self.client.get('/api/me').json()['name'],'Test Student Name')
        self.assertEqual(len(self.client.get('/api/courses').json()),20)
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.get('/api/courses').status_code,401)
        self.assertEqual(self.client.post('/api/auth/login',json={'email':'learner@example.test','password':'wrong'}).status_code,401)
        self.assertEqual(self.client.post('/api/auth/login',json={'email':'learner@example.test','password':'test-password-123'}).status_code,200)
    def test_validation_rejects_invalid_registration(self):
        self.assertEqual(self.client.post('/api/auth/register',json={'name':'A','birth_year':2100}).status_code,400)
    def test_answer_not_in_lesson_response(self):
        self.register();r=self.client.get('/api/lessons/python-1');self.assertEqual(r.status_code,200)
        self.assertNotIn('answer',r.json());self.assertNotIn('explanation',r.json())
    def test_wrong_answers_do_not_award_progress(self):
        self.register();self.client.post('/api/lessons/python-1/submit',json={'answer':0})
        self.assertEqual(self.client.get('/api/progress').json()['xp'],0)
        for _ in range(2):self.assertTrue(self.client.post('/api/lessons/python-1/submit',json={'answer':1}).json()['correct'])
        self.assertEqual(self.client.get('/api/progress').json()['xp'],20)
    def test_boolean_answer_does_not_pass(self):
        self.register();self.assertFalse(self.client.post('/api/lessons/python-1/submit',json={'answer':True}).json()['correct'])
    def test_free_projects_and_paid_advanced(self):
        self.register();self.assertEqual(self.client.get('/api/lessons/python-3').status_code,200)
        self.assertEqual(self.client.get('/api/lessons/python-4').status_code,403)
    def test_fake_paid_request_does_not_unlock(self):
        self.register();self.client.post('/api/payments',json={'plan':'mentor'})
        self.assertEqual(self.client.get('/api/me').json()['plan'],'free')
    def test_nonadmin_cannot_edit(self):
        self.register()
        self.assertEqual(self.client.get('/api/admin').status_code,403)
        self.assertEqual(self.client.put('/api/admin/lessons/python-1',json={}).status_code,403)
    def test_signed_telegram_auth(self):
        token='123:TEST';data={'auth_date':str(int(time.time())),'user':json.dumps({'id':321,'first_name':'Test'})}
        secret=hmac.new(b'WebAppData',token.encode(),hashlib.sha256).digest()
        data['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(data.items())).encode(),hashlib.sha256).hexdigest()
        self.assertEqual(main.telegram_identity(urlencode(data),token)['id'],321)
        with self.assertRaises(HTTPException):main.telegram_identity(urlencode(data),'wrong-token')
        data['auth_date']='1'
        with self.assertRaises(HTTPException):main.telegram_identity(urlencode(data),token)
    def test_admin_is_numeric_id_not_name(self):
        self.register();self.assertFalse(self.client.get('/api/me').json()['admin'])
        main.ADMINS={123};self.telegram_user();self.assertTrue(self.client.get('/api/me').json()['admin'])
        self.assertEqual(self.client.get('/api/admin').status_code,200)
    def test_payment_is_idempotent_and_checks_owner(self):
        u=self.telegram_user()
        with database.db() as c:c.execute("INSERT INTO orders VALUES('order1',?,'plus',50,'pending',CURRENT_TIMESTAMP)",(u['id'],))
        p={'invoice_payload':'order1','telegram_payment_charge_id':'charge1','currency':'XTR','total_amount':50}
        with self.assertRaises(ValueError):bots.fulfill(p,999)
        self.assertTrue(bots.fulfill(p,123));self.assertFalse(bots.fulfill(p,123))
        self.assertEqual(self.client.get('/api/me').json()['plan'],'plus')
        self.assertEqual(len(self.client.get('/api/payments').json()),1)
        self.assertEqual(self.client.get('/api/lessons/python-4').status_code,200)
    def test_amount_tampering_rejected(self):
        u=self.telegram_user()
        with database.db() as c:c.execute("INSERT INTO orders VALUES('order1',?,'mentor',150,'pending',CURRENT_TIMESTAMP)",(u['id'],))
        self.assertIsNone(bots.validate_order('order1',123,1,'XTR'))
        with self.assertRaises(ValueError):bots.fulfill({'invoice_payload':'order1','telegram_payment_charge_id':'charge1','currency':'XTR','total_amount':1},123)
        self.assertEqual(self.client.get('/api/me').json()['plan'],'free')
    def test_cross_user_notes_and_tickets_private(self):
        self.register();self.client.put('/api/notes/python-1',json={'text':'My private note'})
        self.client.post('/api/tickets',json={'subject':'Help','body':'Private question'})
        with TestClient(main.app) as other:
            self.register(other,'other@example.test')
            self.assertEqual(other.get('/api/notes/python-1').json()['text'],'')
            self.assertEqual(other.get('/api/tickets').json(),[])
    def test_bookmark_toggle_and_draft(self):
        self.register();self.client.post('/api/bookmarks/python-1')
        self.assertIn('python-1',self.client.get('/api/bookmarks').json())
        self.client.post('/api/bookmarks/python-1');self.assertEqual(self.client.get('/api/bookmarks').json(),[])
        self.client.put('/api/drafts/python-1',json={'code':'print(42)'})
        self.assertEqual(self.client.get('/api/drafts/python-1').json()['code'],'print(42)')
    def test_project_needs_submission_not_quiz(self):
        self.register();self.assertEqual(self.client.post('/api/lessons/python-3/submit',json={'answer':1}).status_code,400)
        r=self.client.post('/api/lessons/python-3/project',json={'description':'I built an expense calculator with validation and tested empty input and negative amounts.','url':'https://example.com/project'})
        self.assertEqual(r.status_code,200);self.assertFalse(r.json()['reviewed'])
    def test_ai_missing_configuration_is_explicit(self):
        self.register()
        with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
            r=self.client.post('/api/ai',json={'role':'teacher','message':'Explain lists'})
        self.assertEqual(r.status_code,503);self.assertEqual(r.json()['detail'],'ai_not_configured')
    def test_ai_does_not_send_identity(self):
        self.register();response=httpx_response={'output':[{'content':[{'type':'output_text','text':'Try a list.'}]}]}
        class R:
            def raise_for_status(self):pass
            def json(self):return response
        fake=AsyncMock();fake.__aenter__.return_value=fake;fake.post.return_value=R()
        with patch.dict(os.environ,{'OPENAI_API_KEY':'test-key'}),patch('httpx.AsyncClient',return_value=fake):
            r=self.client.post('/api/ai',json={'role':'teacher','message':'Explain lists','lesson_id':'python-1'})
            self.assertEqual(r.status_code,200)
            sent=json.dumps(fake.post.call_args.kwargs['json']);self.assertNotIn('Test Student Name',sent);self.assertNotIn('2009',sent)
    def test_group_isolation(self):
        u=self.telegram_user();main.ADMINS={123};r=self.client.post('/api/groups',json={'name':'Python club'});self.assertEqual(r.status_code,200)
        g=self.client.get('/api/groups').json()[0]
        with TestClient(main.app) as other:
            self.register(other,'other@example.test');self.assertEqual(other.get('/api/groups').json(),[])
            other.post('/api/groups/join',json={'invite':g['invite']});joined=other.get('/api/groups').json()[0]
            self.assertNotIn('invite',joined);self.assertNotIn('students',joined)
            self.assertEqual(other.post('/api/groups/'+str(g['id'])+'/assign',json={'lesson_id':'python-1'}).status_code,403)
    def test_cross_origin_write_rejected(self):
        self.register();r=self.client.post('/api/auth/logout',headers={'Origin':'https://evil.example'})
        self.assertEqual(r.status_code,403)
    def test_complete_curriculum(self):
        self.assertEqual(len(main.COURSES),20);self.assertEqual(len(main.LESSONS),80)
        self.assertEqual(sum(not l['premium'] for l in main.LESSONS.values()),60)
        for lid,l in main.LESSONS.items():
            self.assertEqual(l['id'],lid)
            for key in ['title','body','task','question','options','explanation']:
                for lang in ['uz','ru','en']:self.assertTrue(l[key][lang],(lid,key,lang))
            self.assertIn(l['answer'],[0,1,2])
            self.assertTrue(l['code'])

    def test_project_awards_xp_only_after_admin_review(self):
        self.register();uid=self.client.get('/api/me').json()['id']
        data={'description':'A real expense calculator implementation with input validation and boundary tests.','url':'https://example.com/project'}
        self.client.post('/api/lessons/python-3/project',json=data)
        self.assertEqual(self.client.get('/api/progress').json()['xp'],0)
        self.assertEqual(self.client.get('/api/admin/submissions').status_code,403)
        self.telegram_user(456);main.ADMINS={456}
        self.assertEqual(len(self.client.get('/api/admin/submissions').json()),1)
        r=self.client.post(f'/api/admin/submissions/{uid}/python-3',json={'feedback':'Reviewed the working solution and tests. Good work.','approved':True})
        self.assertEqual(r.status_code,200)
        self.client.cookies.clear()
        self.client.post('/api/auth/login',json={'email':'learner@example.test','password':'test-password-123'})
        self.assertEqual(self.client.get('/api/progress').json()['xp'],20)
        self.assertIn('Reviewed',self.client.get('/api/lessons/python-3/project').json()['feedback'])
        self.client.post('/api/lessons/python-3/project',json=data)
        self.assertEqual(self.client.get('/api/progress').json()['xp'],0)

    def test_telegram_account_link_is_one_time_and_preserves_progress(self):
        self.register();uid=self.client.get('/api/me').json()['id']
        self.client.post('/api/lessons/python-1/submit',json={'answer':1})
        with patch.object(main,'MAIN','test'),patch.dict(os.environ,{'BOT_USERNAME':'test_bot'}):
            r=self.client.post('/api/me/telegram-link')
        self.assertEqual(r.status_code,200);token=r.json()['url'].split('link_')[1]
        main.link_telegram(token,9876)
        self.assertEqual(main.tg_user({'id':9876})['id'],uid)
        self.assertEqual(self.client.get('/api/progress').json()['xp'],20)
        with self.assertRaises(HTTPException):main.link_telegram(token,9876)

    def test_telegram_link_cannot_replace_registered_identity(self):
        old=self.telegram_user(555);self.client.post('/api/auth/logout');self.register()
        with patch.object(main,'MAIN','test'),patch.dict(os.environ,{'BOT_USERNAME':'test_bot'}):
            token=self.client.post('/api/me/telegram-link').json()['url'].split('link_')[1]
        with self.assertRaises(HTTPException):main.link_telegram(token,555)
        self.assertEqual(main.tg_user({'id':555})['id'],old['id'])

    def test_admin_lesson_edit_keeps_answers_private(self):
        self.telegram_user(456);main.ADMINS={456};lesson=self.client.get('/api/admin/lessons/python-1').json()
        lesson['title']['uz']='Ro‘yxatlar: yangi izoh'
        self.assertEqual(self.client.put('/api/admin/lessons/python-1',json=lesson).status_code,200)
        self.client.post('/api/auth/logout');self.register()
        r=self.client.get('/api/lessons/python-1').json()
        self.assertEqual(r['title']['uz'],'Ro‘yxatlar: yangi izoh');self.assertNotIn('answer',r)

    def test_owner_can_add_change_and_revoke_staff_immediately(self):
        self.telegram_user(111);main.ADMINS={111}
        payload={'telegram_id':222,'display_name':'Staff Example','role':'support'}
        self.assertEqual(self.client.post('/api/admin/staff',json=payload).status_code,200)
        self.client.cookies.clear();self.telegram_user(222)
        self.assertEqual(self.client.get('/api/me').json()['staff_role'],'support')
        self.assertEqual(self.client.get('/api/admin').status_code,200)
        self.assertEqual(self.client.post('/api/admin/staff',json=payload|{'role':'admin'}).status_code,403)
        self.assertEqual(self.client.get('/api/admin/users').status_code,403)
        self.assertEqual(self.client.get('/api/admin/export').status_code,403)
        self.assertEqual(self.client.get('/api/admin/submissions').status_code,403)
        self.assertEqual(self.client.get('/api/admin/lessons/python-1').status_code,403)
        staff_cookie=self.client.cookies.get('cv_session')
        self.client.cookies.clear();self.telegram_user(111)
        self.assertEqual(self.client.post('/api/admin/staff',json=payload|{'role':'editor'}).status_code,200)
        self.client.cookies.clear();self.client.cookies.set('cv_session',staff_cookie)
        self.assertEqual(self.client.get('/api/admin/lessons/python-1').status_code,200)
        self.assertEqual(self.client.post('/api/admin/tickets/1',json={'reply':'no'}).status_code,403)
        self.client.cookies.clear();self.telegram_user(111)
        self.assertEqual(self.client.delete('/api/admin/staff/222').status_code,200)
        self.client.cookies.clear();self.client.cookies.set('cv_session',staff_cookie)
        self.assertEqual(self.client.get('/api/admin').status_code,403)
        self.assertFalse(self.client.get('/api/me').json()['admin'])

    def test_owner_and_staff_accounts_are_protected(self):
        owner=self.telegram_user(111);main.ADMINS={111,112}
        other=main.tg_user({'id':112})
        for tid in [111,112]:
            self.assertEqual(self.client.delete('/api/admin/staff/'+str(tid)).status_code,403)
            self.assertEqual(self.client.post('/api/admin/staff',json={'telegram_id':tid,'role':'admin','display_name':'Example Staff'}).status_code,403)
        self.assertEqual(self.client.post('/api/admin/users/'+str(other['id']),json={'blocked':True}).status_code,403)
        for tid in [True,'@mrjvxrv',-1,2**52]:
            self.assertEqual(self.client.post('/api/admin/staff',json={'telegram_id':tid,'role':'support','display_name':'Example Staff'}).status_code,400)
        self.assertEqual(self.client.post('/api/admin/staff',json={'telegram_id':222,'role':'owner','display_name':'Example Staff'}).status_code,400)
        self.client.post('/api/admin/staff',json={'telegram_id':222,'role':'admin','display_name':'Example Staff'})
        self.client.cookies.clear();self.telegram_user(222)
        self.assertEqual(self.client.delete('/api/admin/staff/111').status_code,403)
        self.assertEqual(self.client.post('/api/admin/users/'+str(owner['id']),json={'blocked':True}).status_code,403)

    def test_role_scoped_overview_does_not_leak_student_or_financial_data(self):
        self.telegram_user(111);main.ADMINS={111}
        self.client.post('/api/admin/staff',json={'telegram_id':222,'role':'support','display_name':'Support Agent'})
        self.client.cookies.clear();self.telegram_user(222)
        d=self.client.get('/api/admin').json()
        for key in ['users','payments','audit','staff','announcements','submissions']:self.assertEqual(d[key],[],key)
        self.assertEqual(d['permissions'],['tickets']);self.assertNotIn('stars',d['stats'])
        self.assertEqual(self.client.get('/api/admin/system').status_code,403)
        self.assertEqual(self.client.post('/api/admin/refund/charge',json={}).status_code,403)

    def test_staff_assignment_cannot_be_spoofed_by_profile(self):
        self.register();me=self.client.get('/api/me').json()
        self.assertEqual(self.client.post('/api/admin/staff',json={'telegram_id':123,'role':'admin','display_name':'Example Staff'}).status_code,403)
        self.client.patch('/api/me',json={'language':'uz','telegram_id':123,'staff_role':'owner'})
        self.assertIsNone(self.client.get('/api/me').json()['telegram_id'])
        self.assertFalse(self.client.get('/api/me').json()['admin'])

    def test_announcements_are_private_drafts_and_require_three_languages(self):
        self.assertEqual(self.client.get('/api/announcements').status_code,401)
        self.telegram_user(111);main.ADMINS={111}
        data={'title':{l:'Academy news' for l in ['uz','ru','en']},'body':{l:'Learning continues.' for l in ['uz','ru','en']},'published':False}
        aid=self.client.post('/api/admin/announcements',json=data).json()['id']
        self.assertEqual(self.client.get('/api/announcements').json(),[])
        invalid=data|{'title':{'uz':'Only one language'},'published':True}
        self.assertEqual(self.client.put('/api/admin/announcements/'+str(aid),json=invalid).status_code,400)
        self.assertEqual(self.client.put('/api/admin/announcements/'+str(aid),json=data|{'published':True}).status_code,200)
        self.client.cookies.clear();self.telegram_user(222)
        self.assertEqual(self.client.get('/api/announcements').json()[0]['title']['en'],'Academy news')
        self.assertEqual(self.client.delete('/api/admin/announcements/'+str(aid)).status_code,403)
        self.client.cookies.clear();self.telegram_user(111)
        self.assertEqual(self.client.delete('/api/admin/announcements/'+str(aid)).status_code,200)
        self.assertEqual(self.client.get('/api/announcements').json(),[])

    def test_user_search_pagination_and_progress_exclude_failed_submissions(self):
        self.telegram_user(111);main.ADMINS={111}
        with database.db() as c:
            for i in range(55):c.execute('INSERT INTO users(name,registered) VALUES(?,1)',('Learner '+str(i),))
            uid=c.execute("SELECT id FROM users WHERE name='Learner 42'").fetchone()[0]
            c.execute("INSERT INTO progress(user_id,lesson_id,score) VALUES(?,'python-3',0)",(uid,))
        page=self.client.get('/api/admin/users?page=1').json();self.assertEqual(len(page['items']),50)
        self.assertEqual(self.client.get('/api/admin/users?page=2').json()['total'],56)
        found=self.client.get('/api/admin/users?q=Learner%2042').json()['items'];self.assertEqual(len(found),1);self.assertEqual(found[0]['completed'],0)
        self.assertEqual(self.client.get('/api/admin/users?q=%25').json()['items'],[])
        detail=self.client.get('/api/admin/users/'+str(uid)).json();self.assertNotIn('password',detail['user'])
        self.assertEqual(self.client.get('/api/admin').json()['stats']['progress'],0)

    def test_ticket_status_changes_validate_and_audit(self):
        u=self.telegram_user(111);main.ADMINS={111}
        with database.db() as c:tid=c.execute("INSERT INTO tickets(user_id,subject,body) VALUES(?,'Help','Question')",(u['id'],)).lastrowid
        for status in ['closed','open']:
            self.assertEqual(self.client.patch('/api/admin/tickets/'+str(tid),json={'status':status}).status_code,200)
        self.assertEqual(self.client.patch('/api/admin/tickets/'+str(tid),json={'status':'invalid'}).status_code,400)
        self.assertEqual(self.client.post('/api/admin/tickets/999999',json={'reply':'Help reply'}).status_code,404)
        self.assertTrue(any(a['action']=='ticket_status:closed' for a in self.client.get('/api/admin').json()['audit']))

    def test_mentor_can_review_but_not_edit_content_or_payments(self):
        self.telegram_user(111);main.ADMINS={111}
        self.client.post('/api/admin/staff',json={'telegram_id':222,'role':'mentor','display_name':'Mentor Example'})
        self.client.cookies.clear();self.telegram_user(222)
        self.assertEqual(self.client.get('/api/admin/submissions').status_code,200)
        self.assertEqual(self.client.get('/api/admin/lessons/python-1').status_code,403)
        self.assertEqual(self.client.get('/api/admin/users/1').status_code,403)
        self.assertEqual(self.client.post('/api/admin/refund/charge',json={}).status_code,403)

    def test_bot_admin_denial_replies_instead_of_silence(self):
        import asyncio
        with patch.object(main,'telegram',new_callable=AsyncMock) as send:
            asyncio.run(bots.handle('test','main',{'message':{'from':{'id':987,'language_code':'uz'},'chat':{'type':'private'},'text':'/admin'}}))
            self.assertEqual(send.call_args.args[1],'sendMessage')
            self.assertIn('/id',send.call_args.args[2]['text'])

    def test_bot_photo_failure_falls_back_to_language_buttons(self):
        import asyncio
        with patch.object(main,'telegram_file',new_callable=AsyncMock,side_effect=RuntimeError('upload failed')),patch.object(main,'telegram',new_callable=AsyncMock) as send:
            asyncio.run(bots.greeting('test',987,'main'))
            self.assertEqual(send.call_args.args[1],'sendMessage')
            self.assertIn('Choose language',send.call_args.args[2]['text'])
            self.assertEqual(len(send.call_args.args[2]['reply_markup']['inline_keyboard']),2)

    def test_ai_diagnostic_distinguishes_quota_from_request_rate(self):
        import asyncio
        from unittest.mock import Mock
        from app.diagnostics import check_ai_connection
        for code,expected in [('insufficient_quota','quota_exhausted'),('rate_limit_exceeded','request_rate_limit'),('credit_balance_exhausted','credit_balance_exhausted'),('project_spend_limit_exceeded','project_spend_limit_exceeded')]:
            response=Mock(status_code=429);response.json.return_value={'error':{'code':code,'message':'Must never log provider error text'}}
            fake=AsyncMock();fake.post.return_value=response
            with patch.dict(os.environ,{'OPENAI_API_KEY':'test-key'}),patch('app.diagnostics.httpx.AsyncClient') as factory:
                factory.return_value.__aenter__.return_value=fake
                result=asyncio.run(check_ai_connection())
            self.assertEqual(result['state'],expected)
            self.assertNotIn('test-key',json.dumps(result))

if __name__=='__main__':unittest.main()
