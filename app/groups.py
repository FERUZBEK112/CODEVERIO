"""Group-scoped roles, invitations and coursework. No implicit global staff access."""
import secrets
from datetime import date
from fastapi import Request
from .db import db


def valid_date(value, fail):
    if not value:
        return ''
    if not isinstance(value, str) or len(value) != 10:
        fail(400, 'invalid_due')
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        fail(400, 'invalid_due')


def register_routes(app, m):
    def scope(c, gid, u, roles=None, write=False):
        row = c.execute('SELECT * FROM groups WHERE id=?', (gid,)).fetchone()
        if not row:
            m.fail(404, 'group_not_found')
        g = dict(row)
        member = c.execute('SELECT role FROM members WHERE group_id=? AND user_id=?', (gid, u['id'])).fetchone()
        role = 'owner' if g['owner'] == u['id'] else member['role'] if member else None
        if not role or (roles and role not in roles):
            m.fail(403, 'group_permission')
        if write and g['archived']:
            m.fail(409, 'group_archived')
        return g, role

    def audit(c, u, action, gid):
        c.execute('INSERT INTO audit(actor,action,target) VALUES(?,?,?)', (u['id'], 'group_' + action, str(gid)))

    def overview(c, g, u):
        g, role = scope(c, g['id'], u)
        g['role'] = role
        g['member_count'] = c.execute('SELECT COUNT(*) FROM members WHERE group_id=? AND user_id<>?', (g['id'], g['owner'])).fetchone()[0]
        g['member_limit'] = 20
        g['assignment_count'] = c.execute('SELECT COUNT(*) FROM assignments WHERE group_id=?', (g['id'],)).fetchone()[0]
        g['assignments'] = [dict(r) for r in c.execute('SELECT a.*,COALESCE(p.score,0) score FROM assignments a LEFT JOIN progress p ON p.lesson_id=a.lesson_id AND p.user_id=? WHERE a.group_id=? ORDER BY a.id DESC', (u['id'], g['id']))]
        if role not in ('owner', 'admin'):
            g.pop('invite')
        if role in ('owner', 'admin', 'mentor'):
            g['students'] = [dict(r) for r in c.execute('SELECT u.id,u.name,mem.role,(SELECT COUNT(*) FROM progress p WHERE p.user_id=u.id AND p.score>0) completed FROM users u JOIN members mem ON mem.user_id=u.id WHERE mem.group_id=? AND u.id<>? ORDER BY u.name', (g['id'], g['owner']))]
        return g

    @app.get('/api/groups')
    def groups(req: Request):
        u = m.current(req)
        with db() as c:
            rows = c.execute('SELECT DISTINCT g.* FROM groups g LEFT JOIN members mem ON mem.group_id=g.id WHERE g.owner=? OR mem.user_id=? ORDER BY g.archived,g.id DESC', (u['id'], u['id'])).fetchall()
            return [overview(c, r, u) for r in rows]

    @app.post('/api/groups')
    async def create(req: Request):
        u = m.current(req)
        if m.plan(u) != 'center' and not m.admin(u):
            m.fail(403, 'center_required')
        d = await req.json()
        name = str(d.get('name', '')).strip()
        description = str(d.get('description', '')).strip()
        if not name or len(name) > 100 or len(description) > 1500:
            m.fail(400, 'invalid_name')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT COUNT(*) FROM groups WHERE owner=?', (u['id'],)).fetchone()[0] >= 1:
                m.fail(409, 'group_limit')
            gid = c.execute('INSERT INTO groups(owner,name,invite,description) VALUES(?,?,?,?)', (u['id'], name, secrets.token_urlsafe(12), description)).lastrowid
            audit(c, u, 'create', gid)
        return {'id': gid}

    @app.post('/api/groups/join')
    async def join(req: Request):
        u = m.current(req)
        m.limit('group_join:' + str(u['id']), 12, 300)
        d = await req.json()
        invite = str(d.get('invite', '')).strip()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            g = c.execute('SELECT * FROM groups WHERE invite=? AND archived=0 AND invite_enabled=1', (invite,)).fetchone()
            if not g:
                m.fail(404, 'group_not_found')
            existing = c.execute('SELECT 1 FROM members WHERE group_id=? AND user_id=?', (g['id'], u['id'])).fetchone()
            if g['owner'] == u['id'] or existing:
                return {'id': g['id']}
            if c.execute('SELECT COUNT(*) FROM members WHERE group_id=? AND user_id<>?', (g['id'], g['owner'])).fetchone()[0] >= 20:
                m.fail(409, 'group_full')
            c.execute('INSERT INTO members(group_id,user_id,role) VALUES(?,?,?)', (g['id'], u['id'], 'student'))
            audit(c, u, 'join', g['id'])
        return {'id': g['id']}

    @app.get('/api/groups/{gid}')
    def detail(gid: int, req: Request):
        u = m.current(req)
        with db() as c:
            g, role = scope(c, gid, u)
            result = overview(c, g, u)
            result['owner_name'] = c.execute('SELECT name FROM users WHERE id=?', (g['owner'],)).fetchone()[0]
            result['posts'] = [dict(r) for r in c.execute('SELECT p.*,u.name author_name FROM group_posts p JOIN users u ON u.id=p.author WHERE group_id=? ORDER BY p.id DESC LIMIT 50', (gid,))]
            if role in ('owner', 'admin', 'mentor'):
                for a in result['assignments']:
                    a['results'] = [dict(r) for r in c.execute('SELECT u.id,u.name,COALESCE(p.score,0) score,p.completed,s.url,s.feedback FROM members mem JOIN users u ON u.id=mem.user_id LEFT JOIN progress p ON p.user_id=u.id AND p.lesson_id=? LEFT JOIN submissions s ON s.user_id=u.id AND s.lesson_id=? WHERE mem.group_id=? AND u.id<>? ORDER BY u.name', (a['lesson_id'], a['lesson_id'], gid, g['owner']))]
            return result

    @app.patch('/api/groups/{gid}')
    async def update(gid: int, req: Request):
        u = m.current(req)
        d = await req.json()
        updates = {}
        for k, maximum in [('name', 100), ('description', 1500), ('schedule', 300)]:
            if k in d:
                value = str(d[k]).strip()
                if len(value) > maximum or (k == 'name' and not value):
                    m.fail(400, 'invalid_name')
                updates[k] = value
        for k in ('archived', 'invite_enabled'):
            if k in d:
                if type(d[k]) is not bool:
                    m.fail(400, 'invalid_status')
                updates[k] = int(d[k])
        with db() as c:
            g, role = scope(c, gid, u, ('owner', 'admin'))
            if 'archived' in updates and role != 'owner':
                m.fail(403, 'group_permission')
            if g['archived'] and not (role == 'owner' and updates.get('archived') == 0):
                m.fail(409, 'group_archived')
            if updates:
                c.execute('UPDATE groups SET ' + ','.join(k + '=?' for k in updates) + ' WHERE id=?', (*updates.values(), gid))
                audit(c, u, 'update', gid)
        return {'ok': True}

    @app.post('/api/groups/{gid}/invite')
    def rotate(gid: int, req: Request):
        u = m.current(req)
        with db() as c:
            scope(c, gid, u, ('owner', 'admin'), write=True)
            code = secrets.token_urlsafe(12)
            c.execute('UPDATE groups SET invite=? WHERE id=?', (code, gid))
            audit(c, u, 'rotate_invite', gid)
        return {'invite': code}

    @app.patch('/api/groups/{gid}/members/{uid}')
    async def member_role(gid: int, uid: int, req: Request):
        u = m.current(req)
        d = await req.json()
        role = d.get('role')
        if role not in ('admin', 'mentor', 'student'):
            m.fail(400, 'invalid_role')
        with db() as c:
            g, _ = scope(c, gid, u, ('owner',), write=True)
            if uid == g['owner']:
                m.fail(403, 'group_permission')
            if not c.execute('SELECT 1 FROM members WHERE group_id=? AND user_id=?', (gid, uid)).fetchone():
                m.fail(404, 'member_not_found')
            c.execute('UPDATE members SET role=? WHERE group_id=? AND user_id=?', (role, gid, uid))
            audit(c, u, 'role_' + role + '_' + str(uid), gid)
        return {'ok': True}

    @app.delete('/api/groups/{gid}/members/{uid}')
    def remove(gid: int, uid: int, req: Request):
        u = m.current(req)
        with db() as c:
            g, role = scope(c, gid, u)
            target = c.execute('SELECT role FROM members WHERE group_id=? AND user_id=?', (gid, uid)).fetchone()
            if uid == g['owner'] or (uid != u['id'] and (role not in ('owner', 'admin') or (role == 'admin' and target and target['role'] == 'admin'))):
                m.fail(403, 'group_permission')
            if not target:
                m.fail(404, 'member_not_found')
            c.execute('DELETE FROM members WHERE group_id=? AND user_id=?', (gid, uid))
            audit(c, u, 'remove_' + str(uid), gid)
        return {'ok': True}

    @app.post('/api/groups/{gid}/assign')
    async def assign(gid: int, req: Request):
        u = m.current(req)
        d = await req.json()
        lid = str(d.get('lesson_id', ''))
        lesson = m.get_lesson(lid)
        m.access(u, lesson)
        due = valid_date(d.get('due', ''), m.fail)
        title = str(d.get('title', '')).strip()
        description = str(d.get('description', '')).strip()
        if len(title) > 140 or len(description) > 3000:
            m.fail(400, 'invalid_assignment')
        with db() as c:
            scope(c, gid, u, ('owner', 'admin', 'mentor'), write=True)
            if c.execute('SELECT COUNT(*) FROM assignments WHERE group_id=?', (gid,)).fetchone()[0] >= 200:
                m.fail(409, 'assignment_limit')
            if c.execute('SELECT 1 FROM assignments WHERE group_id=? AND lesson_id=?', (gid, lid)).fetchone():
                m.fail(409, 'already_assigned')
            aid = c.execute('INSERT INTO assignments(group_id,lesson_id,due,title,description,created) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)', (gid, lid, due, title, description)).lastrowid
            audit(c, u, 'assign_' + str(aid), gid)
        return {'id': aid}

    @app.delete('/api/groups/{gid}/assignments/{aid}')
    def delete_assignment(gid: int, aid: int, req: Request):
        u = m.current(req)
        with db() as c:
            scope(c, gid, u, ('owner', 'admin', 'mentor'), write=True)
            if not c.execute('DELETE FROM assignments WHERE id=? AND group_id=?', (aid, gid)).rowcount:
                m.fail(404, 'assignment_not_found')
            audit(c, u, 'delete_assignment_' + str(aid), gid)
        return {'ok': True}

    @app.post('/api/groups/{gid}/posts')
    async def post(gid: int, req: Request):
        u = m.current(req)
        d = await req.json()
        title, body = str(d.get('title', '')).strip(), str(d.get('body', '')).strip()
        if not title or not body or len(title) > 140 or len(body) > 4000:
            m.fail(400, 'invalid_post')
        with db() as c:
            scope(c, gid, u, ('owner', 'admin', 'mentor'), write=True)
            if c.execute('SELECT COUNT(*) FROM group_posts WHERE group_id=?', (gid,)).fetchone()[0] >= 100:
                m.fail(409, 'post_limit')
            pid = c.execute('INSERT INTO group_posts(group_id,author,title,body) VALUES(?,?,?,?)', (gid, u['id'], title, body)).lastrowid
            audit(c, u, 'post_' + str(pid), gid)
        return {'id': pid}

    @app.delete('/api/groups/{gid}/posts/{pid}')
    def delete_post(gid: int, pid: int, req: Request):
        u = m.current(req)
        with db() as c:
            scope(c, gid, u, ('owner', 'admin', 'mentor'), write=True)
            if not c.execute('DELETE FROM group_posts WHERE id=? AND group_id=?', (pid, gid)).rowcount:
                m.fail(404, 'post_not_found')
            audit(c, u, 'delete_post_' + str(pid), gid)
        return {'ok': True}
