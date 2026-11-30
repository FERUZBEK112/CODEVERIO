import asyncio
import json
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch
from fastapi.testclient import TestClient
os.environ['RUN_BOTS'] = 'false'
os.environ['COOKIE_SECURE'] = 'false'
from app import main, db as database, ai_providers


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        database.PATH = self.tmp.name + '/test.db'
        database.init()
        main.ADMINS = {111}
        self.clients = []
        self.owner = self.client(111)
        self.student = self.client(222)
        self.stranger = self.client(333)
        self.gid = self.owner.post('/api/groups', json={'name': 'Python lab', 'description': 'Practice together'}).json()['id']
        self.group = self.owner.get('/api/groups/' + str(self.gid)).json()
        self.student.post('/api/groups/join', json={'invite': self.group['invite']})
        self.uid = self.student.get('/api/me').json()['id']
        self.sid = self.stranger.get('/api/me').json()['id']

    def tearDown(self):
        for c in self.clients:
            c.__exit__(None, None, None)
        self.tmp.cleanup()

    def client(self, tid):
        c = TestClient(main.app)
        c.__enter__()
        self.clients.append(c)
        u = main.tg_user({'id': tid, 'language_code': 'uz'})
        with database.db() as db:
            db.execute("UPDATE users SET registered=1,name=? WHERE id=?", ('User ' + str(tid), u['id']))
        token = main.login_response(u['id']).headers['set-cookie'].split(';')[0].split('=', 1)[1]
        c.cookies.set('cv_session', token)
        return c

    def role(self, role):
        return self.owner.patch(f'/api/groups/{self.gid}/members/{self.uid}', json={'role': role})

    def test_group_admin_is_scoped_and_revoked_immediately(self):
        self.assertEqual(self.role('admin').status_code, 200)
        self.assertEqual(self.student.patch(f'/api/groups/{self.gid}', json={'schedule': 'Monday 16:00'}).status_code, 200)
        self.assertEqual(self.student.get('/api/admin').status_code, 403)
        self.assertEqual(self.student.get(f'/api/groups/{self.gid}').json()['schedule'], 'Monday 16:00')
        self.role('student')
        self.assertEqual(self.student.patch(f'/api/groups/{self.gid}', json={'name': 'Hijacked'}).status_code, 403)

    def test_owner_cannot_be_removed_or_role_changed(self):
        oid = self.owner.get('/api/me').json()['id']
        self.role('admin')
        self.assertEqual(self.student.delete(f'/api/groups/{self.gid}/members/{oid}').status_code, 403)
        self.assertEqual(self.owner.patch(f'/api/groups/{self.gid}/members/{oid}', json={'role': 'student'}).status_code, 403)
        self.assertEqual(self.student.patch(f'/api/groups/{self.gid}/members/{self.uid}', json={'role': 'owner'}).status_code, 400)
        self.assertEqual(self.student.patch(f'/api/groups/{self.gid}/members/{self.uid}', json={'role': 'mentor'}).status_code, 403)

    def test_cannot_promote_outsider(self):
        self.assertEqual(self.owner.patch(f'/api/groups/{self.gid}/members/{self.sid}', json={'role': 'admin'}).status_code, 404)
        self.assertEqual(self.stranger.get(f'/api/groups/{self.gid}').status_code, 403)
        self.assertEqual(self.stranger.post(f'/api/groups/{self.gid}/invite').status_code, 403)

    def test_mentor_can_assign_but_cannot_change_settings(self):
        self.role('mentor')
        self.assertEqual(self.student.post(f'/api/groups/{self.gid}/assign', json={'lesson_id': 'python-1', 'due': '2026-12-31'}).status_code, 200)
        self.assertEqual(self.student.patch(f'/api/groups/{self.gid}', json={'invite_enabled': False}).status_code, 403)
        self.assertNotIn('invite', self.student.get(f'/api/groups/{self.gid}').json())
        self.assertEqual(self.student.post(f'/api/groups/{self.gid}/assign', json={'lesson_id': 'python-4'}).status_code, 403)

    def test_rotate_and_pause_invite_preserve_members(self):
        code = self.owner.post(f'/api/groups/{self.gid}/invite').json()['invite']
        self.assertNotEqual(code, self.group['invite'])
        self.assertEqual(self.stranger.post('/api/groups/join', json={'invite': self.group['invite']}).status_code, 404)
        self.assertEqual(self.student.get(f'/api/groups/{self.gid}').status_code, 200)
        self.owner.patch(f'/api/groups/{self.gid}', json={'invite_enabled': False})
        self.assertEqual(self.stranger.post('/api/groups/join', json={'invite': code}).status_code, 404)
        self.owner.patch(f'/api/groups/{self.gid}', json={'invite_enabled': True})
        self.assertEqual(self.stranger.post('/api/groups/join', json={'invite': code}).status_code, 200)

    def test_archive_restores_without_destroying_data(self):
        self.owner.post(f'/api/groups/{self.gid}/posts', json={'title': 'Welcome', 'body': 'Group plan'})
        self.owner.patch(f'/api/groups/{self.gid}', json={'archived': True})
        self.assertEqual(self.owner.post(f'/api/groups/{self.gid}/assign', json={'lesson_id': 'python-1'}).status_code, 409)
        self.assertEqual(self.stranger.post('/api/groups/join', json={'invite': self.group['invite']}).status_code, 404)
        self.assertEqual(len(self.student.get(f'/api/groups/{self.gid}').json()['posts']), 1)
        self.owner.patch(f'/api/groups/{self.gid}', json={'archived': False})
        self.assertEqual(self.owner.post(f'/api/groups/{self.gid}/assign', json={'lesson_id': 'python-1'}).status_code, 200)

    def test_assignment_validation_and_student_result_privacy(self):
        url = f'/api/groups/{self.gid}/assign'
        self.assertEqual(self.owner.post(url, json={'lesson_id': 'python-1', 'due': 'tomorrow'}).status_code, 400)
        self.assertEqual(self.owner.post(url, json={'lesson_id': 'python-1', 'due': '2026-02-30'}).status_code, 400)
        self.assertEqual(self.owner.post(url, json={'lesson_id': 'python-1'}).status_code, 200)
        self.assertEqual(self.owner.post(url, json={'lesson_id': 'python-1'}).status_code, 409)
        self.student.post('/api/lessons/python-1/submit', json={'answer': 1})
        detail = self.owner.get(f'/api/groups/{self.gid}').json()
        self.assertEqual(detail['assignments'][0]['results'][0]['score'], 100)
        private = self.student.get(f'/api/groups/{self.gid}').json()
        self.assertNotIn('results', private['assignments'][0])
        self.assertNotIn('students', private)
        self.assertNotIn('password', json.dumps(detail))
        self.assertNotIn('email', json.dumps(detail))

    def test_post_scope_and_membership_removal(self):
        self.assertEqual(self.student.post(f'/api/groups/{self.gid}/posts', json={'title': 'X', 'body': 'Y'}).status_code, 403)
        self.role('mentor')
        post = self.student.post(f'/api/groups/{self.gid}/posts', json={'title': 'Practice', 'body': 'Complete Python lesson'}).json()['id']
        self.assertEqual(self.stranger.delete(f'/api/groups/{self.gid}/posts/{post}').status_code, 403)
        self.assertEqual(self.student.delete(f'/api/groups/{self.gid}/members/{self.uid}').status_code, 200)
        self.assertEqual(self.student.get(f'/api/groups/{self.gid}').status_code, 403)
        self.assertEqual(self.student.get('/api/groups').json(), [])

    def test_join_is_idempotent_at_capacity(self):
        with database.db() as c:
            for n in range(19):
                uid = c.execute('INSERT INTO users(name,registered) VALUES(?,1)', ('Student ' + str(n),)).lastrowid
                c.execute('INSERT INTO members(group_id,user_id) VALUES(?,?)', (self.gid, uid))
        self.assertEqual(self.student.post('/api/groups/join', json={'invite': self.group['invite']}).status_code, 200)
        self.assertEqual(self.stranger.post('/api/groups/join', json={'invite': self.group['invite']}).status_code, 409)

    def test_personal_tasks_are_private_and_validate_dates(self):
        self.assertEqual(self.student.post('/api/workspace/tasks', json={'title': 'Study', 'due': 'invalid'}).status_code, 400)
        tid = self.student.post('/api/workspace/tasks', json={'title': 'Practice Python', 'due': '2026-12-01'}).json()['id']
        self.assertEqual(self.stranger.patch('/api/workspace/tasks/' + str(tid), json={'done': True}).status_code, 404)
        self.assertEqual(self.stranger.delete('/api/workspace/tasks/' + str(tid)).status_code, 404)
        self.assertEqual(self.student.patch('/api/workspace/tasks/' + str(tid), json={'done': 'true'}).status_code, 400)
        self.student.patch('/api/workspace/tasks/' + str(tid), json={'done': True})
        self.assertEqual(self.student.get('/api/workspace').json()['tasks'][0]['done'], 1)
        self.assertEqual(self.stranger.get('/api/workspace').json()['tasks'], [])

    def test_activity_counts_only_real_completed_lessons(self):
        self.student.get('/api/lessons/python-1')
        self.student.post('/api/lessons/python-1/submit', json={'answer': 0})
        self.assertEqual(self.student.get('/api/workspace').json()['weekly_completed'], 0)
        self.student.post('/api/lessons/python-1/submit', json={'answer': 1})
        self.student.post('/api/lessons/python-1/submit', json={'answer': 1})
        data = self.student.get('/api/workspace').json()
        self.assertEqual(data['weekly_completed'], 1)
        self.assertEqual(data['streak'], 1)
        self.assertEqual(self.student.put('/api/workspace/preferences', json={'course_id': 'python', 'weekly_goal': 4}).status_code, 200)
        self.assertEqual(self.student.put('/api/workspace/preferences', json={'course_id': 'unknown', 'weekly_goal': 4}).status_code, 400)
        self.assertEqual(self.student.put('/api/workspace/preferences', json={'course_id': 'python', 'weekly_goal': True}).status_code, 400)

    def test_server_selects_ai_provider_and_paid_model(self):
        for plan, expected in [('free', 'deepseek'), ('plus', 'openai'), ('mentor', 'openai_mentor'), ('center', 'openai_mentor')]:
            with database.db() as c:
                c.execute('DELETE FROM purchases WHERE user_id=?', (self.uid,))
                if plan != 'free':
                    c.execute('INSERT INTO purchases(charge_id,user_id,plan,amount) VALUES(?,?,?,?)', ('test-' + plan, self.uid, plan, main.PLANS[plan]))
            with patch.dict(os.environ, {'OPENAI_API_KEY': 'not-real', 'DEEPSEEK_API_KEY': 'not-real'}), patch.object(ai_providers, 'complete', new_callable=AsyncMock, return_value='An explanation.') as complete:
                r = self.student.post('/api/ai', json={'role': 'teacher', 'message': 'Explain lists', 'provider': 'openai_mentor', 'plan': 'center'})
                self.assertEqual(r.status_code, 200)
                self.assertEqual(complete.call_args.args[0], expected)
                sent = json.dumps(complete.call_args.args)
                self.assertNotIn('User 222', sent)
        self.assertEqual(self.student.get('/api/ai/status').json()['provider'], 'openai')

    def test_provider_failure_refunds_quota_and_never_falls_back(self):
        with patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'not-real', 'OPENAI_API_KEY': 'not-real'}), patch.object(ai_providers, 'complete', new_callable=AsyncMock, side_effect=RuntimeError('private provider details')) as call:
            self.assertEqual(self.student.post('/api/ai', json={'message': 'Explain Python'}).status_code, 503)
            self.assertEqual(call.await_count, 1)
            self.assertEqual(call.call_args.args[0], 'deepseek')
        self.assertEqual(self.student.get('/api/ai/status').json()['used'], 0)
        self.assertEqual(self.student.get('/api/ai/history').json(), [])

    def test_missing_deepseek_does_not_use_openai_key(self):
        with patch.dict(os.environ, {'DEEPSEEK_API_KEY': '', 'OPENAI_API_KEY': 'not-real'}), patch.object(ai_providers, 'complete', new_callable=AsyncMock) as call:
            self.assertEqual(self.student.post('/api/ai', json={'message': 'Explain Python'}).json()['detail'], 'ai_not_configured')
            call.assert_not_called()

    def test_ai_history_is_private_and_isolated_by_lesson(self):
        with patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'not-real'}), patch.object(ai_providers, 'complete', new_callable=AsyncMock, return_value='Explanation') as call:
            self.student.post('/api/ai', json={'message': 'Private question about loops', 'lesson_id': 'python-1'})
            self.student.post('/api/ai', json={'message': 'Different topic', 'lesson_id': 'html-1'})
            self.assertNotIn('Private question', json.dumps(call.call_args.args))
        query = '?role=teacher&lesson_id=python-1'
        self.assertEqual(len(self.student.get('/api/ai/history' + query).json()), 1)
        self.assertEqual(self.stranger.get('/api/ai/history' + query).json(), [])
        self.stranger.delete('/api/ai/history' + query)
        self.assertEqual(len(self.student.get('/api/ai/history' + query).json()), 1)
        self.student.delete('/api/ai/history' + query)
        self.assertEqual(self.student.get('/api/ai/history' + query).json(), [])
        self.assertEqual(self.student.get('/api/ai/status').json()['used'], 2)

    def test_ai_daily_limit_and_private_keys(self):
        with patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'private-test-secret', 'AI_LIMIT_FREE': '1'}), patch.object(ai_providers, 'complete', new_callable=AsyncMock, return_value='Answer') as call:
            self.assertEqual(self.student.post('/api/ai', json={'message': 'Question one'}).status_code, 200)
            self.assertEqual(self.student.post('/api/ai', json={'message': 'Question two'}).status_code, 429)
            self.assertEqual(call.await_count, 1)
            for path in ('/api/config', '/api/ai/status', '/api/workspace'):
                self.assertNotIn('private-test-secret', self.student.get(path).text)
            self.assertEqual(self.student.get('/api/ai/status').json()['used'], 1)

    def test_provider_payloads_are_compatible_and_bounded(self):
        deep = ai_providers.settings('deepseek')
        payload = ai_providers.payload(deep, 'Teach', [{'role': 'user', 'content': 'Loops'}])
        self.assertEqual(payload['thinking'], {'type': 'disabled'})
        self.assertEqual(payload['messages'][0]['role'], 'system')
        self.assertNotIn('reasoning', payload)
        openai = ai_providers.settings('openai_mentor')
        payload = ai_providers.payload(openai, 'Teach', [{'role': 'user', 'content': 'Loops'}])
        self.assertFalse(payload['store'])
        self.assertEqual(payload['reasoning']['effort'], 'low')
        with patch.dict(os.environ, {'OPENAI_MAX_OUTPUT_TOKENS': '999999', 'DEEPSEEK_MAX_OUTPUT_TOKENS': 'oops'}):
            self.assertEqual(ai_providers.settings('openai')['max_tokens'], 16384)
            self.assertEqual(ai_providers.settings('deepseek')['max_tokens'], 2048)

    def test_existing_legacy_database_is_upgraded_without_data_loss(self):
        import sqlite3
        original = database.PATH
        legacy = self.tmp.name + '/legacy.db'
        c = sqlite3.connect(legacy)
        c.executescript("""
CREATE TABLE users(id INTEGER PRIMARY KEY,telegram_id INTEGER UNIQUE,email TEXT UNIQUE,password TEXT,name TEXT,birth_year INTEGER,region TEXT,goal TEXT,device TEXT,language TEXT,registered INTEGER,blocked INTEGER,created TEXT);
INSERT INTO users VALUES(41,555,NULL,NULL,'Existing owner',2000,'City','Code','computer','uz',1,0,'2026-01-01');
CREATE TABLE groups(id INTEGER PRIMARY KEY,owner INTEGER,name TEXT,invite TEXT UNIQUE);
INSERT INTO groups VALUES(7,41,'Existing group','legacy-invite');
CREATE TABLE members(group_id INTEGER,user_id INTEGER,PRIMARY KEY(group_id,user_id));
INSERT INTO members VALUES(7,41);
CREATE TABLE assignments(id INTEGER PRIMARY KEY,group_id INTEGER,lesson_id TEXT,due TEXT);
INSERT INTO assignments VALUES(9,7,'python-1','2026-12-31');
CREATE TABLE chats(id INTEGER PRIMARY KEY,user_id INTEGER,role TEXT,question TEXT,answer TEXT,created TEXT);
INSERT INTO chats VALUES(5,41,'teacher','Question','Answer','2026-01-01');
""")
        c.close()
        try:
            database.PATH = legacy
            database.init()
            database.init()
            with database.db() as c:
                self.assertEqual(c.execute('SELECT name FROM users WHERE id=41').fetchone()[0], 'Existing owner')
                self.assertEqual(c.execute('SELECT role FROM members WHERE group_id=7').fetchone()[0], 'student')
                self.assertEqual(c.execute('SELECT invite FROM groups WHERE id=7').fetchone()[0], 'legacy-invite')
                self.assertEqual(c.execute('SELECT lesson_id FROM assignments WHERE id=9').fetchone()[0], 'python-1')
                self.assertEqual(c.execute('SELECT provider FROM chats WHERE id=5').fetchone()[0], 'openai')
        finally:
            database.PATH = original

    def test_migrations_are_repeatable(self):
        database.init()
        database.init()
        self.assertEqual(self.owner.get(f'/api/groups/{self.gid}').json()['name'], 'Python lab')
        self.assertEqual(self.owner.get(f'/api/groups/{self.gid}').json()['member_count'], 1)


if __name__ == '__main__':
    unittest.main()
