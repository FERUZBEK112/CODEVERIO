import os, sqlite3
from contextlib import contextmanager
from pathlib import Path
PATH = os.getenv('DATABASE_PATH', './data/codeverio.db')
@contextmanager
def db():
    Path(PATH).parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(PATH,timeout=30)
    con.row_factory=sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback(); raise
    finally: con.close()
def init():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, telegram_id INTEGER UNIQUE, email TEXT UNIQUE, password TEXT, name TEXT DEFAULT '', birth_year INTEGER, region TEXT DEFAULT '', goal TEXT DEFAULT '', device TEXT DEFAULT '', experience TEXT DEFAULT 'beginner', language TEXT DEFAULT 'uz', registered INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),expires INTEGER);
CREATE TABLE IF NOT EXISTS telegram_links(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),expires INTEGER);
CREATE TABLE IF NOT EXISTS progress(user_id INTEGER REFERENCES users(id),lesson_id TEXT,score INTEGER,completed TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(user_id,lesson_id));
CREATE TABLE IF NOT EXISTS purchases(charge_id TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),plan TEXT,amount INTEGER,refunded INTEGER DEFAULT 0,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),plan TEXT,amount INTEGER,status TEXT DEFAULT 'pending',created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),subject TEXT,body TEXT,reply TEXT DEFAULT '',status TEXT DEFAULT 'open',created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),role TEXT,question TEXT,answer TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS usage(user_id INTEGER,day TEXT,amount INTEGER DEFAULT 0,PRIMARY KEY(user_id,day));
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),title TEXT,description TEXT,url TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS lesson_edits(id TEXT PRIMARY KEY,data TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor INTEGER,action TEXT,target TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY,owner INTEGER REFERENCES users(id),name TEXT,invite TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS members(group_id INTEGER REFERENCES groups(id),user_id INTEGER REFERENCES users(id),PRIMARY KEY(group_id,user_id));
CREATE TABLE IF NOT EXISTS assignments(id INTEGER PRIMARY KEY,group_id INTEGER REFERENCES groups(id),lesson_id TEXT,due TEXT);
CREATE TABLE IF NOT EXISTS bookmarks(user_id INTEGER REFERENCES users(id),lesson_id TEXT,PRIMARY KEY(user_id,lesson_id));
CREATE TABLE IF NOT EXISTS notes(user_id INTEGER REFERENCES users(id),lesson_id TEXT,text TEXT,PRIMARY KEY(user_id,lesson_id));
CREATE TABLE IF NOT EXISTS drafts(user_id INTEGER REFERENCES users(id),lesson_id TEXT,code TEXT,PRIMARY KEY(user_id,lesson_id));
CREATE TABLE IF NOT EXISTS submissions(user_id INTEGER REFERENCES users(id),lesson_id TEXT,description TEXT,url TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(user_id,lesson_id));
CREATE TABLE IF NOT EXISTS ratelimits(key TEXT PRIMARY KEY,window INTEGER,count INTEGER);
CREATE TABLE IF NOT EXISTS staff(telegram_id INTEGER PRIMARY KEY,role TEXT NOT NULL,display_name TEXT NOT NULL,created_by INTEGER REFERENCES users(id),created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS announcements(id INTEGER PRIMARY KEY,title TEXT NOT NULL,body TEXT NOT NULL,published INTEGER DEFAULT 0,author INTEGER REFERENCES users(id),created TEXT DEFAULT CURRENT_TIMESTAMP,updated TEXT DEFAULT CURRENT_TIMESTAMP);
''')

        if 'experience' not in {r[1] for r in c.execute('PRAGMA table_info(users)')}:
            c.execute("ALTER TABLE users ADD COLUMN experience TEXT DEFAULT 'beginner'")
        if 'feedback' not in {r[1] for r in c.execute('PRAGMA table_info(submissions)')}:
            c.execute("ALTER TABLE submissions ADD COLUMN feedback TEXT DEFAULT ''")

        migrations = {
            'chats': {'provider': "TEXT DEFAULT 'openai'", 'model': "TEXT DEFAULT ''", 'lesson_id': "TEXT DEFAULT ''"},
            'groups': {'description': "TEXT DEFAULT ''", 'schedule': "TEXT DEFAULT ''", 'archived': 'INTEGER DEFAULT 0', 'invite_enabled': 'INTEGER DEFAULT 1'},
            'members': {'role': "TEXT DEFAULT 'student'"},
            'assignments': {'title': "TEXT DEFAULT ''", 'description': "TEXT DEFAULT ''", 'created': "TEXT DEFAULT ''"},
        }
        for table, columns in migrations.items():
            existing = {r[1] for r in c.execute(f'PRAGMA table_info({table})')}
            for column, spec in columns.items():
                if column not in existing:
                    c.execute(f'ALTER TABLE {table} ADD COLUMN {column} {spec}')
        c.executescript("""
CREATE TABLE IF NOT EXISTS group_posts(id INTEGER PRIMARY KEY,group_id INTEGER REFERENCES groups(id),author INTEGER REFERENCES users(id),title TEXT NOT NULL,body TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS study_preferences(user_id INTEGER PRIMARY KEY REFERENCES users(id),course_id TEXT DEFAULT '',weekly_goal INTEGER DEFAULT 3);
CREATE TABLE IF NOT EXISTS study_tasks(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),title TEXT NOT NULL,due TEXT DEFAULT '',done INTEGER DEFAULT 0,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS chats_thread ON chats(user_id,role,lesson_id,provider,id);
CREATE INDEX IF NOT EXISTS group_assignments ON assignments(group_id);
CREATE INDEX IF NOT EXISTS user_study_tasks ON study_tasks(user_id);
""")
