from flask import Flask, request, jsonify, send_from_directory, session, redirect
from functools import wraps
import sqlite3, os, json
from datetime import datetime

app = Flask(__name__, static_folder='.')
app.secret_key = 'crm_secret_2024_change_me'

DB = 'crm.db'
PASSWORD = 'admin123'

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript('''
    CREATE TABLE IF NOT EXISTS team_members (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        role TEXT,
        avatar_url TEXT,
        email TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        status TEXT DEFAULT 'todo',
        priority TEXT DEFAULT 'medium',
        assigned_to INTEGER,
        assigned_by TEXT,
        due_date TEXT,
        tags TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (assigned_to) REFERENCES team_members(id)
    );
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER,
        author TEXT,
        content TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (task_id) REFERENCES tasks(id)
    );
    CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS kb_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT,
        category TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS activity_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT,
        details TEXT,
        timestamp TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        scheduled_at TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );
    ''')
    # Seed team members
    c.execute("SELECT COUNT(*) FROM team_members")
    if c.fetchone()[0] == 0:
        members = [
            ('Rahim Ahmed', 'Lead', 'https://api.dicebear.com/7.x/adventurer/svg?seed=Rahim', 'rahim@team.com'),
            ('Fatema Khatun', 'Editor', 'https://api.dicebear.com/7.x/adventurer/svg?seed=Fatema', 'fatema@team.com'),
            ('Karim Hassan', 'Manager', 'https://api.dicebear.com/7.x/adventurer/svg?seed=Karim', 'karim@team.com'),
            ('Nadia Islam', 'Designer', 'https://api.dicebear.com/7.x/adventurer/svg?seed=Nadia', 'nadia@team.com'),
        ]
        for m in members:
            c.execute("INSERT INTO team_members (name, role, avatar_url, email) VALUES (?,?,?,?)", m)
    conn.commit()
    conn.close()

def log_activity(action, details):
    conn = get_db()
    conn.execute("INSERT INTO activity_log (action, details) VALUES (?,?)", (action, details))
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            return jsonify({'error': 'Unauthorized'}), 401
        return f(*args, **kwargs)
    return decorated

# Auth
@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    if data.get('password') == PASSWORD:
        session['logged_in'] = True
        return jsonify({'success': True})
    return jsonify({'error': 'Invalid password'}), 401

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True})

@app.route('/api/check-auth')
def check_auth():
    return jsonify({'logged_in': bool(session.get('logged_in'))})

# Dashboard Stats
@app.route('/api/stats')
@login_required
def stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    inprogress = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='inprogress'").fetchone()[0]
    overdue = conn.execute("SELECT COUNT(*) FROM tasks WHERE due_date < date('now') AND status != 'done'").fetchone()[0]
    done_week = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='done' AND updated_at >= date('now','-7 days')").fetchone()[0]
    activity = conn.execute("SELECT * FROM activity_log ORDER BY timestamp DESC LIMIT 10").fetchall()
    conn.close()
    return jsonify({
        'total': total, 'inprogress': inprogress,
        'overdue': overdue, 'done_week': done_week,
        'activity': [dict(a) for a in activity]
    })

# Tasks
@app.route('/api/tasks', methods=['GET'])
@login_required
def get_tasks():
    conn = get_db()
    tasks = conn.execute('''
        SELECT t.*, tm.name as assigned_name, tm.avatar_url as assigned_avatar
        FROM tasks t LEFT JOIN team_members tm ON t.assigned_to = tm.id
        ORDER BY t.created_at DESC
    ''').fetchall()
    conn.close()
    return jsonify([dict(t) for t in tasks])

@app.route('/api/tasks', methods=['POST'])
@login_required
def create_task():
    d = request.json
    conn = get_db()
    cur = conn.execute('''
        INSERT INTO tasks (title, description, status, priority, assigned_to, assigned_by, due_date, tags)
        VALUES (?,?,?,?,?,?,?,?)
    ''', (d['title'], d.get('description',''), d.get('status','todo'),
          d.get('priority','medium'), d.get('assigned_to'), d.get('assigned_by','Admin'),
          d.get('due_date'), d.get('tags','')))
    conn.commit()
    log_activity('Task Created', f"'{d['title']}'")
    task_id = cur.lastrowid
    conn.close()
    return jsonify({'id': task_id, 'success': True})

@app.route('/api/tasks/<int:tid>', methods=['GET'])
@login_required
def get_task(tid):
    conn = get_db()
    task = conn.execute('''
        SELECT t.*, tm.name as assigned_name, tm.avatar_url as assigned_avatar
        FROM tasks t LEFT JOIN team_members tm ON t.assigned_to = tm.id
        WHERE t.id = ?
    ''', (tid,)).fetchone()
    comments = conn.execute("SELECT * FROM comments WHERE task_id=? ORDER BY created_at ASC", (tid,)).fetchall()
    conn.close()
    if not task: return jsonify({'error': 'Not found'}), 404
    return jsonify({'task': dict(task), 'comments': [dict(c) for c in comments]})

@app.route('/api/tasks/<int:tid>', methods=['PUT'])
@login_required
def update_task(tid):
    d = request.json
    conn = get_db()
    conn.execute('''
        UPDATE tasks SET title=?, description=?, status=?, priority=?,
        assigned_to=?, due_date=?, tags=?, updated_at=datetime('now') WHERE id=?
    ''', (d['title'], d.get('description',''), d['status'], d['priority'],
          d.get('assigned_to'), d.get('due_date'), d.get('tags',''), tid))
    conn.commit()
    log_activity('Task Updated', f"'{d['title']}'")
    conn.close()
    return jsonify({'success': True})

@app.route('/api/tasks/<int:tid>', methods=['DELETE'])
@login_required
def delete_task(tid):
    conn = get_db()
    task = conn.execute("SELECT title FROM tasks WHERE id=?", (tid,)).fetchone()
    conn.execute("DELETE FROM tasks WHERE id=?", (tid,))
    conn.execute("DELETE FROM comments WHERE task_id=?", (tid,))
    conn.commit()
    if task: log_activity('Task Deleted', f"'{task['title']}'")
    conn.close()
    return jsonify({'success': True})

@app.route('/api/tasks/<int:tid>/comments', methods=['POST'])
@login_required
def add_comment(tid):
    d = request.json
    conn = get_db()
    conn.execute("INSERT INTO comments (task_id, author, content) VALUES (?,?,?)",
                 (tid, d.get('author','Admin'), d['content']))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

# Team
@app.route('/api/team', methods=['GET'])
@login_required
def get_team():
    conn = get_db()
    members = conn.execute("SELECT * FROM team_members ORDER BY name").fetchall()
    result = []
    for m in members:
        tasks = conn.execute("SELECT COUNT(*) FROM tasks WHERE assigned_to=?", (m['id'],)).fetchone()[0]
        active = conn.execute("SELECT COUNT(*) FROM tasks WHERE assigned_to=? AND status='inprogress'", (m['id'],)).fetchone()[0]
        result.append({**dict(m), 'total_tasks': tasks, 'active_tasks': active})
    conn.close()
    return jsonify(result)

@app.route('/api/team', methods=['POST'])
@login_required
def add_member():
    d = request.json
    conn = get_db()
    avatar = f"https://api.dicebear.com/7.x/adventurer/svg?seed={d['name'].replace(' ','')}"
    conn.execute("INSERT INTO team_members (name, role, avatar_url, email) VALUES (?,?,?,?)",
                 (d['name'], d.get('role','Member'), d.get('avatar_url', avatar), d.get('email','')))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/team/<int:mid>', methods=['DELETE'])
@login_required
def delete_member(mid):
    conn = get_db()
    conn.execute("DELETE FROM team_members WHERE id=?", (mid,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

# Notes
@app.route('/api/notes', methods=['GET'])
@login_required
def get_notes():
    conn = get_db()
    notes = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC").fetchall()
    conn.close()
    return jsonify([dict(n) for n in notes])

@app.route('/api/notes', methods=['POST'])
@login_required
def create_note():
    d = request.json
    conn = get_db()
    cur = conn.execute("INSERT INTO notes (title, content) VALUES (?,?)", (d['title'], d.get('content','')))
    conn.commit()
    conn.close()
    return jsonify({'id': cur.lastrowid, 'success': True})

@app.route('/api/notes/<int:nid>', methods=['PUT'])
@login_required
def update_note(nid):
    d = request.json
    conn = get_db()
    conn.execute("UPDATE notes SET title=?, content=?, updated_at=datetime('now') WHERE id=?",
                 (d['title'], d.get('content',''), nid))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/notes/<int:nid>', methods=['DELETE'])
@login_required
def delete_note(nid):
    conn = get_db()
    conn.execute("DELETE FROM notes WHERE id=?", (nid,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

# Knowledge Base
@app.route('/api/kb', methods=['GET'])
@login_required
def get_kb():
    conn = get_db()
    entries = conn.execute("SELECT * FROM kb_entries ORDER BY category, title").fetchall()
    conn.close()
    return jsonify([dict(e) for e in entries])

@app.route('/api/kb', methods=['POST'])
@login_required
def create_kb():
    d = request.json
    conn = get_db()
    cur = conn.execute("INSERT INTO kb_entries (title, content, category) VALUES (?,?,?)",
                       (d['title'], d.get('content',''), d.get('category','General')))
    conn.commit()
    conn.close()
    return jsonify({'id': cur.lastrowid, 'success': True})

@app.route('/api/kb/<int:kid>', methods=['PUT'])
@login_required
def update_kb(kid):
    d = request.json
    conn = get_db()
    conn.execute("UPDATE kb_entries SET title=?, content=?, category=? WHERE id=?",
                 (d['title'], d.get('content',''), d.get('category','General'), kid))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/kb/<int:kid>', methods=['DELETE'])
@login_required
def delete_kb(kid):
    conn = get_db()
    conn.execute("DELETE FROM kb_entries WHERE id=?", (kid,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

# Reminders/Scheduled
@app.route('/api/reminders', methods=['GET'])
@login_required
def get_reminders():
    conn = get_db()
    reminders = conn.execute("SELECT * FROM reminders ORDER BY scheduled_at ASC").fetchall()
    conn.close()
    return jsonify([dict(r) for r in reminders])

@app.route('/api/reminders', methods=['POST'])
@login_required
def create_reminder():
    d = request.json
    conn = get_db()
    cur = conn.execute("INSERT INTO reminders (title, description, scheduled_at) VALUES (?,?,?)",
                       (d['title'], d.get('description',''), d.get('scheduled_at')))
    conn.commit()
    conn.close()
    return jsonify({'id': cur.lastrowid, 'success': True})

@app.route('/api/reminders/<int:rid>', methods=['DELETE'])
@login_required
def delete_reminder(rid):
    conn = get_db()
    conn.execute("DELETE FROM reminders WHERE id=?", (rid,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

# Calendar
@app.route('/api/calendar')
@login_required
def get_calendar():
    year = request.args.get('year', datetime.now().year)
    month = request.args.get('month', datetime.now().month)
    conn = get_db()
    tasks = conn.execute('''
        SELECT t.id, t.title, t.status, t.priority, t.due_date, tm.name as assigned_name
        FROM tasks t LEFT JOIN team_members tm ON t.assigned_to = tm.id
        WHERE strftime('%Y', due_date) = ? AND strftime('%m', due_date) = ?
    ''', (str(year), str(month).zfill(2))).fetchall()
    conn.close()
    return jsonify([dict(t) for t in tasks])

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=8090, debug=False)
