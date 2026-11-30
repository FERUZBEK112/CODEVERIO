"""Personal study plan, real activity and private AI history."""
from datetime import datetime, timezone, timedelta
from fastapi import Request
from .db import db
from .groups import valid_date
from . import ai_providers


def register_routes(app, m):
    def ai_status(u):
        p = m.plan(u)
        day = datetime.now(timezone.utc).date().isoformat()
        with db() as c:
            row = c.execute('SELECT amount FROM usage WHERE user_id=? AND day=?', (u['id'], day)).fetchone()
        maximum = m.config()['ai_limits'][p]
        used = row[0] if row else 0
        return {**ai_providers.public_settings(ai_providers.route_for(p)), 'plan': p,
                'limit': maximum, 'used': used, 'remaining': max(0, maximum - used), 'reset_timezone': 'UTC'}

    @app.get('/api/workspace')
    def workspace(req: Request):
        u = m.current(req)
        today = datetime.now(timezone.utc).date()
        days = [(today - timedelta(days=n)).isoformat() for n in range(6, -1, -1)]
        with db() as c:
            preferences = c.execute('SELECT course_id,weekly_goal FROM study_preferences WHERE user_id=?', (u['id'],)).fetchone()
            activity = {r['day']: r['amount'] for r in c.execute('SELECT substr(completed,1,10) day,COUNT(*) amount FROM progress WHERE user_id=? AND score>0 GROUP BY day', (u['id'],))}
            tasks = [dict(r) for r in c.execute('SELECT * FROM study_tasks WHERE user_id=? ORDER BY done,CASE WHEN due="" THEN 1 ELSE 0 END,due,id DESC LIMIT 100', (u['id'],))]
            groups = [dict(r) for r in c.execute('SELECT DISTINCT g.id,g.name FROM groups g LEFT JOIN members mem ON mem.group_id=g.id WHERE (g.owner=? OR mem.user_id=?) AND g.archived=0', (u['id'], u['id']))]
            assignments = [dict(r) for r in c.execute('SELECT a.*,g.name group_name,COALESCE(p.score,0) score FROM assignments a JOIN groups g ON g.id=a.group_id JOIN members mem ON mem.group_id=g.id LEFT JOIN progress p ON p.lesson_id=a.lesson_id AND p.user_id=? WHERE mem.user_id=? AND g.archived=0 ORDER BY CASE WHEN a.due="" THEN 1 ELSE 0 END,a.due LIMIT 100', (u['id'], u['id']))]
        # A repeated view or a wrong answer never creates activity.
        streak = 0
        cursor = today if activity.get(today.isoformat()) else today - timedelta(days=1)
        while activity.get(cursor.isoformat()):
            streak += 1
            cursor -= timedelta(days=1)
        return {'preferences': dict(preferences) if preferences else {'course_id': '', 'weekly_goal': 3},
                'activity': [{'day': day, 'completed': activity.get(day, 0)} for day in days],
                'weekly_completed': sum(activity.get(day, 0) for day in days), 'streak': streak,
                'tasks': tasks, 'groups': groups, 'assignments': assignments, 'ai': ai_status(u)}

    @app.put('/api/workspace/preferences')
    async def preferences(req: Request):
        u = m.current(req)
        d = await req.json()
        course = d.get('course_id', '')
        goal = d.get('weekly_goal', 3)
        if course not in [''] + [c['id'] for c in m.COURSES] or type(goal) is not int or not 1 <= goal <= 20:
            m.fail(400, 'invalid_study_goal')
        with db() as c:
            c.execute('INSERT INTO study_preferences(user_id,course_id,weekly_goal) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET course_id=excluded.course_id,weekly_goal=excluded.weekly_goal', (u['id'], course, goal))
        return {'ok': True}

    @app.post('/api/workspace/tasks')
    async def add_task(req: Request):
        u = m.current(req)
        d = await req.json()
        title = str(d.get('title', '')).strip()
        due = valid_date(d.get('due', ''), m.fail)
        if not title or len(title) > 200:
            m.fail(400, 'invalid_task')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT COUNT(*) FROM study_tasks WHERE user_id=?', (u['id'],)).fetchone()[0] >= 100:
                m.fail(409, 'task_limit')
            tid = c.execute('INSERT INTO study_tasks(user_id,title,due) VALUES(?,?,?)', (u['id'], title, due)).lastrowid
        return {'id': tid}

    @app.patch('/api/workspace/tasks/{tid}')
    async def task_done(tid: int, req: Request):
        u = m.current(req)
        d = await req.json()
        if type(d.get('done')) is not bool:
            m.fail(400, 'invalid_status')
        with db() as c:
            if not c.execute('UPDATE study_tasks SET done=? WHERE id=? AND user_id=?', (int(d['done']), tid, u['id'])).rowcount:
                m.fail(404, 'task_not_found')
        return {'ok': True}

    @app.delete('/api/workspace/tasks/{tid}')
    def delete_task(tid: int, req: Request):
        u = m.current(req)
        with db() as c:
            if not c.execute('DELETE FROM study_tasks WHERE id=? AND user_id=?', (tid, u['id'])).rowcount:
                m.fail(404, 'task_not_found')
        return {'ok': True}

    @app.get('/api/ai/status')
    def status(req: Request):
        return ai_status(m.current(req, registered=False))

    def thread(req, role, lesson_id):
        if role not in ('teacher', 'mentor', 'support'):
            m.fail(400, 'invalid_role')
        u = m.current(req, registered=role != 'support')
        if role == 'mentor' and m.RANK[m.plan(u)] < 2 and not m.admin(u):
            m.fail(403, 'mentor_required')
        lid = '' if role == 'support' else lesson_id
        if lid:
            m.access(u, m.get_lesson(lid))
        return u, lid

    @app.get('/api/ai/history')
    def history(req: Request, role: str = 'teacher', lesson_id: str = ''):
        u, lid = thread(req, role, lesson_id)
        provider = ai_providers.public_settings(ai_providers.route_for(m.plan(u)))['provider']
        with db() as c:
            rows = [dict(r) for r in c.execute('SELECT id,question,answer,created,provider,model FROM chats WHERE user_id=? AND role=? AND lesson_id=? AND provider=? ORDER BY id DESC LIMIT 30', (u['id'], role, lid, provider))]
        return rows[::-1]

    @app.delete('/api/ai/history')
    def clear_history(req: Request, role: str = 'teacher', lesson_id: str = ''):
        u, lid = thread(req, role, lesson_id)
        with db() as c:
            c.execute('DELETE FROM chats WHERE user_id=? AND role=? AND lesson_id=?', (u['id'], role, lid))
        return {'ok': True}
