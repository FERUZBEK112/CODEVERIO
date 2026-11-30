"""Complimentary platform access must never become a payment or a group privilege."""
import asyncio
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

os.environ['RUN_BOTS'] = 'false'
os.environ['COOKIE_SECURE'] = 'false'
from fastapi.testclient import TestClient
from app import main, bots, ai_providers, db as database


class AdminAccessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = patch.object(database, 'PATH', self.tmp.name + '/test.db')
        self.path.start()
        self.owners = patch.object(main, 'ADMINS', {111})
        self.owners.start()
        self.clients = []
        self.owner = self.client(111)
        self.student = self.client(222)
        self.uid = self.student.get('/api/me').json()['id']

    def tearDown(self):
        for client in self.clients:
            client.__exit__(None, None, None)
        self.owners.stop()
        self.path.stop()
        self.tmp.cleanup()

    def client(self, tid, registered=True):
        client = TestClient(main.app)
        client.__enter__()
        self.clients.append(client)
        u = main.tg_user({'id': tid, 'language_code': 'uz', 'username': 'mrjvxrv'})
        with database.db() as c:
            c.execute('UPDATE users SET registered=?,name=? WHERE id=?',
                      (int(registered), 'Test User', u['id']))
        token = main.login_response(u['id']).headers['set-cookie'].split(';')[0].split('=', 1)[1]
        client.cookies.set('cv_session', token)
        return client

    def grant(self, role='admin', tid=222):
        r = self.owner.post('/api/admin/staff', json={
            'telegram_id': tid, 'display_name': 'Test Administrator', 'role': role})
        self.assertEqual(r.status_code, 200, r.text)

    def receipt(self, plan='plus', refunded=0):
        with database.db() as c:
            c.execute('INSERT INTO purchases(charge_id,user_id,plan,amount,refunded) VALUES(?,?,?,?,?)',
                      ('test-receipt', self.uid, plan, main.PLANS[plan], refunded))

    def test_owner_and_platform_admin_get_all_plans_without_payment(self):
        self.grant()
        for client in [self.owner, self.student]:
            u = client.get('/api/me').json()
            self.assertTrue(u['admin_access'])
            self.assertEqual((u['plan'], u['paid_plan']), ('center', 'free'))
            self.assertEqual(client.get('/api/lessons/python-4').status_code, 200)
            self.assertEqual(client.post('/api/groups', json={'name': 'Admin class'}).status_code, 200)
            self.assertEqual(client.get('/api/payments').json(), [])
        page = self.owner.get('/api/admin/users').json()['items']
        self.assertTrue(next(u for u in page if u['id'] == self.uid)['admin_access'])
        stats = self.owner.get('/api/admin').json()['stats']
        self.assertEqual((stats['purchases'], stats['stars']), (0, 0))

    def test_admin_never_creates_an_invoice_or_order(self):
        self.grant()
        with patch.object(main, 'telegram', new_callable=AsyncMock) as telegram:
            for client in [self.owner, self.student]:
                for plan in main.PLANS:
                    r = client.post('/api/payments/invoice', json={'plan': plan})
                    self.assertEqual(r.status_code, 409)
                    self.assertEqual(r.json()['detail'], 'already_owned')
            telegram.assert_not_awaited()
        with database.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM orders').fetchone()[0], 0)

    def test_other_staff_and_group_admin_do_not_get_complimentary_plans(self):
        for role in ['editor', 'mentor', 'support']:
            self.grant(role)
            u = self.student.get('/api/me').json()
            self.assertTrue(u['admin'])
            self.assertFalse(u['admin_access'])
            self.assertEqual(u['plan'], 'free')
        self.owner.delete('/api/admin/staff/222')
        gid = self.owner.post('/api/groups', json={'name': 'Scoped group'}).json()['id']
        invite = self.owner.get('/api/groups/' + str(gid)).json()['invite']
        self.student.post('/api/groups/join', json={'invite': invite})
        self.assertEqual(self.owner.patch(f'/api/groups/{gid}/members/{self.uid}', json={'role': 'admin'}).status_code, 200)
        self.assertFalse(self.student.get('/api/me').json()['admin_access'])
        self.assertEqual(self.student.get('/api/lessons/python-4').status_code, 403)

    def test_revocation_returns_to_paid_plan_without_changing_receipts(self):
        self.receipt()
        receipts = self.student.get('/api/payments').json()
        self.grant()
        self.assertEqual(self.student.get('/api/me').json()['plan'], 'center')
        self.grant('support')
        u = self.student.get('/api/me').json()
        self.assertEqual((u['plan'], u['paid_plan'], u['admin_access']), ('plus', 'plus', False))
        self.owner.delete('/api/admin/staff/222')
        self.assertEqual(self.student.get('/api/me').json()['plan'], 'plus')
        self.assertEqual(self.student.get('/api/payments').json(), receipts)
        self.assertEqual(self.student.post('/api/ai', json={'role': 'mentor', 'message': 'Help me learn'}).status_code, 403)

    def test_revocation_does_not_restore_a_refunded_plan(self):
        self.receipt('center', refunded=1)
        self.grant()
        self.assertEqual(self.student.get('/api/me').json()['paid_plan'], 'free')
        self.owner.delete('/api/admin/staff/222')
        self.assertEqual(self.student.get('/api/me').json()['plan'], 'free')
        self.assertEqual(self.student.get('/api/lessons/python-4').status_code, 403)

    def test_stale_invoice_is_rejected_after_admin_promotion(self):
        with database.db() as c:
            c.execute("INSERT INTO orders(id,user_id,plan,amount) VALUES('old-invoice',?,'plus',50)", (self.uid,))
        self.assertIsNotNone(bots.validate_order('old-invoice', 222, 50, 'XTR'))
        self.grant()
        with patch.object(main, 'telegram', new_callable=AsyncMock) as telegram:
            asyncio.run(bots.handle('test-token', 'main', {'pre_checkout_query': {
                'id': 'query', 'invoice_payload': 'old-invoice', 'from': {'id': 222},
                'total_amount': 50, 'currency': 'XTR'}}))
            self.assertFalse(telegram.call_args.args[2]['ok'])
        self.assertEqual(self.student.get('/api/payments').json(), [])

    def test_successful_charge_already_in_flight_is_still_recorded(self):
        with database.db() as c:
            c.execute("INSERT INTO orders(id,user_id,plan,amount) VALUES('in-flight',?,'plus',50)", (self.uid,))
        self.grant()
        payment = {'invoice_payload': 'in-flight', 'telegram_payment_charge_id': 'real-update-fixture',
                   'currency': 'XTR', 'total_amount': 50}
        self.assertTrue(bots.fulfill(payment, 222))
        self.assertFalse(bots.fulfill(payment, 222))
        self.owner.delete('/api/admin/staff/222')
        self.assertEqual(self.student.get('/api/me').json()['plan'], 'plus')
        self.assertEqual(len(self.student.get('/api/payments').json()), 1)

    def test_normal_users_keep_real_stars_prices(self):
        with patch.object(main, 'telegram', new_callable=AsyncMock, return_value='https://t.me/test-invoice') as telegram:
            for plan, amount in main.PLANS.items():
                r = self.student.post('/api/payments/invoice', json={'plan': plan})
                self.assertEqual(r.status_code, 200)
                payload = telegram.call_args.args[2]
                self.assertEqual(payload['currency'], 'XTR')
                self.assertEqual(payload['prices'][0]['amount'], amount)
            self.assertEqual(self.student.get('/api/me').json()['plan'], 'free')

    def test_forged_profile_and_username_cannot_grant_access(self):
        self.student.patch('/api/me', json={'language': 'uz', 'plan': 'center', 'admin_access': True, 'staff_role': 'admin'})
        u = self.student.get('/api/me').json()
        self.assertFalse(u['admin_access'])
        self.assertEqual(u['plan'], 'free')
        self.assertEqual(self.student.get('/api/admin').status_code, 403)

    def test_admin_still_requires_registration_and_unblocked_account(self):
        pending = self.client(333, registered=False)
        self.grant(tid=333)
        self.assertTrue(pending.get('/api/me').json()['admin_access'])
        self.assertEqual(pending.get('/api/lessons/python-4').status_code, 403)
        self.grant()
        with database.db() as c:
            c.execute('UPDATE users SET blocked=1 WHERE id=?', (self.uid,))
        self.assertEqual(self.student.get('/api/me').status_code, 403)
        self.assertEqual(self.student.post('/api/ai', json={'message': 'Explain Python'}).status_code, 403)

    def test_admin_ai_uses_center_route_and_shared_quota_on_site_and_bot(self):
        self.grant()
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key', 'AI_LIMIT_CENTER': '2'}), \
                patch.object(ai_providers, 'complete', new_callable=AsyncMock, return_value='Test explanation') as provider, \
                patch.object(main, 'telegram', new_callable=AsyncMock) as telegram:
            status = self.student.get('/api/ai/status').json()
            self.assertEqual((status['plan'], status['provider'], status['limit']), ('center', 'openai', 2))
            self.assertEqual(self.student.post('/api/ai', json={'role': 'mentor', 'message': 'Explain Python'}).status_code, 200)
            asyncio.run(bots.handle('test-token', 'support', {'message': {
                'from': {'id': 222}, 'chat': {'type': 'private'}, 'text': 'Explain lists'}}))
            self.assertEqual(telegram.call_args.args[2]['text'], 'Test explanation')
            self.assertEqual(provider.await_count, 2)
            self.assertTrue(all(call.args[0] == 'openai_mentor' for call in provider.call_args_list))
            self.assertEqual(self.student.get('/api/ai/status').json()['remaining'], 0)
            self.assertEqual(self.student.post('/api/ai', json={'message': 'One more question'}).status_code, 429)
            self.assertEqual(provider.await_count, 2)

    def test_both_bots_show_admin_plan_in_all_languages(self):
        self.grant()
        for lang in ['uz', 'ru', 'en']:
            self.student.patch('/api/me', json={'language': lang})
            for role in ['main', 'support']:
                with patch.object(main, 'telegram', new_callable=AsyncMock) as telegram:
                    asyncio.run(bots.handle('test-token', role, {'message': {
                        'from': {'id': 222}, 'chat': {'type': 'private'}, 'text': '/plan'}}))
                    self.assertIn(bots.tr('admin_access', lang), telegram.call_args.args[2]['text'])
                    asyncio.run(bots.handle('test-token', role, {'callback_query': {
                        'id': 'lang', 'from': {'id': 222}, 'data': 'lang:' + lang}}))
                    self.assertIn(bots.tr('admin_access', lang), telegram.call_args.args[2]['text'])
