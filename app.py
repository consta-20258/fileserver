import os, base64, json, zipfile, io
from flask import Flask, request, render_template_string, send_file, redirect, session, jsonify
from datetime import datetime
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3

app = Flask(__name__)
app.secret_key = "luano-debs-v5-2026"

if os.path.exists("/tmp") and os.access("/tmp", os.W_OK):
    UPLOAD_FOLDER = "/tmp/luano_uploads"
    BACKUP_FOLDER = "/tmp/luano_backups"
    DB_PATH = "/tmp/luano_schools.db"
else:
    UPLOAD_FOLDER = os.path.join(os.getcwd(), "uploads")
    BACKUP_FOLDER = os.path.join(os.getcwd(), "backups")
    DB_PATH = os.path.join(os.getcwd(), "luano_schools.db")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(BACKUP_FOLDER, exist_ok=True)

DATABASE_URL = os.environ.get('DATABASE_URL') or os.environ.get('POSTGRES_URL')
USE_POSTGRES = False
if DATABASE_URL:
    try:
        import psycopg2
        USE_POSTGRES=True
        if DATABASE_URL.startswith("postgres://"): DATABASE_URL=DATABASE_URL.replace("postgres://","postgresql://",1)
    except: pass

def get_conn():
    if USE_POSTGRES:
        return __import__('psycopg2').connect(DATABASE_URL)
    else:
        conn=sqlite3.connect(DB_PATH)
        conn.row_factory=sqlite3.Row
        return conn

def init_db():
    conn=get_conn(); cur=conn.cursor()
    if USE_POSTGRES:
        cur.execute("""CREATE TABLE IF NOT EXISTS schools (
            id SERIAL PRIMARY KEY, school_name TEXT, school_code TEXT UNIQUE, district TEXT, email TEXT, password TEXT, role TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS files (
            id SERIAL PRIMARY KEY, school_id INTEGER, filename TEXT, original_name TEXT, data_type TEXT, uploaded_by TEXT, size INTEGER, file_data TEXT, description TEXT, uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS backups (
            id SERIAL PRIMARY KEY, backup_name TEXT, backup_type TEXT, file_count INTEGER, school_count INTEGER, size INTEGER, created_by TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, backup_data TEXT)""")
    else:
        cur.execute("""CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY AUTOINCREMENT, school_name TEXT, school_code TEXT UNIQUE, district TEXT, email TEXT, password TEXT, role TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS files (
            id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER, filename TEXT, original_name TEXT, data_type TEXT, uploaded_by TEXT, size INTEGER, file_data TEXT, description TEXT, uploaded_at TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS backups (
            id INTEGER PRIMARY KEY AUTOINCREMENT, backup_name TEXT, backup_type TEXT, file_count INTEGER, school_count INTEGER, size INTEGER, created_by TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, backup_data TEXT)""")
    try:
        cur.execute("SELECT * FROM schools WHERE school_code=%s" if USE_POSTGRES else "SELECT * FROM schools WHERE school_code=?", ("ADMIN",))
        if not cur.fetchone():
            pwd=generate_password_hash("luano2026")
            cur.execute("INSERT INTO schools (school_name, school_code, district, email, password, role) VALUES (%s,%s,%s,%s,%s,%s)" if USE_POSTGRES else "INSERT INTO schools (school_name, school_code, district, email, password, role) VALUES (?,?,?,?,?,?)",
                        ("Luano Debs Admin", "ADMIN", "Central", "admin@luanodebs.com", pwd, "admin"))
    except Exception as e: print(e)
    conn.commit(); conn.close()

init_db()

def fetch_all(q,p=()):
    conn=get_conn(); cur=conn.cursor()
    if USE_POSTGRES:
        cur.execute(q.replace("?","%s"),p); cols=[d[0] for d in cur.description]; rows=[dict(zip(cols,r)) for r in cur.fetchall()]
    else:
        cur.execute(q,p); rows=[dict(r) for r in cur.fetchall()]
    conn.close(); return rows

def fetch_one(q,p=()):
    conn=get_conn(); cur=conn.cursor()
    if USE_POSTGRES:
        cur.execute(q.replace("?","%s"),p); row=cur.fetchone(); res=dict(zip([d[0] for d in cur.description], row)) if row else None
    else:
        cur.execute(q,p); r=cur.fetchone(); res=dict(r) if r else None
    conn.close(); return res

def execute(q,p=()):
    conn=get_conn(); cur=conn.cursor()
    cur.execute(q.replace("?","%s") if USE_POSTGRES else q,p); conn.commit()
    try:
        if USE_POSTGRES: cur.execute("SELECT LASTVAL()"); lid=cur.fetchone()[0]
        else: lid=cur.lastrowid
    except: lid=None
    conn.close(); return lid

DATA_TYPES = ["Enrollment Data","Exam Results","Financial Report","Staff Data","Student Records","General Report","Other"]

BASE="""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Luano Debs</title>
<style>
body{font-family:Arial;background:#f0f4f8;margin:0}
header{background:#0d2a54;color:white;padding:12px;text-align:center}
.card{background:white;margin:10px;padding:14px;border-radius:10px;box-shadow:0 2px 8px #ccc}
.btn{background:#0d2a54;color:white;padding:8px 12px;border:none;border-radius:6px;cursor:pointer;text-decoration:none;display:inline-block;margin:2px;font-size:12px}
.btn-green{background:#27ae60} .btn-red{background:#c0392b} .btn-orange{background:#e67e22} .btn-blue{background:#2980b9}
input,select,textarea{width:100%;padding:10px;border-radius:6px;border:1px solid #ccc;margin:6px 0;box-sizing:border-box}
nav a{color:white;margin:0 5px;text-decoration:none;font-size:12px}
.alert{background:#d4edda;border:1px solid #c3e6cb;color:#155724;padding:10px;border-radius:6px;margin:8px 0;font-size:13px}
.file-item{padding:10px;border-bottom:1px solid #eee;display:flex;justify-content:space-between;flex-wrap:wrap;align-items:center}
table{width:100%;border-collapse:collapse;font-size:12px} th,td{padding:8px;text-align:left;border-bottom:1px solid #ddd} th{background:#f0f4f8}
</style></head><body>
<header><div style="font-size:20px">🏫📁 Luano Debs</div><h4 style="margin:4px">Schools Data Portal + Backup</h4>
<nav>
<a href="/">My Files</a>
{% if session.role=='admin' %}
<a href="/admin">Dashboard</a> <a href="/admin/schools">Schools</a> <a href="/admin/backup">Backup</a>
{% endif %}
{% if session.school_id %}<a href="/upload">Upload</a> <a href="/reset-password">Password</a> <a href="/logout">Logout ({{session.school_code}})</a>
{% else %}<a href="/login">Login</a> <a href="/register">Register</a>{% endif %}
</nav></header><div>{{content|safe}}</div>
<footer style="text-align:center;padding:14px;background:#0d2a54;color:white;font-size:11px">Luano Debs | Backup Enabled | V5 with Edit/Delete & Password Reset</footer>
</body></html>"""

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        school_name=request.form['school_name'].strip(); school_code=request.form['school_code'].strip().upper()
        district=request.form['district'].strip(); email=request.form['email'].strip(); password=request.form['password']
        if fetch_one("SELECT * FROM schools WHERE school_code=?", (school_code,)):
            return render_template_string(BASE, content=f"<div class=card><p style=color:red>Code {school_code} exists!</p><a href=/register class=btn>Back</a></div>")
        execute("INSERT INTO schools (school_name, school_code, district, email, password, role) VALUES (?,?,?,?,?,?)",
                (school_name, school_code, district, email, generate_password_hash(password), "school"))
        return render_template_string(BASE, content=f"<div class=card style='text-align:center'><h3>✅ Registered {school_name}</h3><p>Code: {school_code}</p><a href=/login class='btn btn-green'>Login</a></div>")
    return render_template_string(BASE, content='<div class=card style="max-width:500px;margin:20px auto"><h3>🏫 Register School</h3><form method=post>School Name:*<input name=school_name required>School Code:*<input name=school_code required placeholder="LUANO001" style="text-transform:uppercase">District:<input name=district placeholder="Luano">Email:<input name=email type=email>Password:*<input name=password type=password required><button class=btn style="width:100%;padding:12px">Register</button></form></div>')

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        code=request.form['school_code'].strip().upper(); pwd=request.form['password']
        u=fetch_one("SELECT * FROM schools WHERE school_code=?", (code,))
        if u and check_password_hash(u['password'], pwd):
            session['school_id']=u['id']; session['school_name']=u['school_name']; session['school_code']=u['school_code']; session['role']=u['role']
            return redirect("/admin" if u['role']=='admin' else "/")
        return render_template_string(BASE, content="<div class=card><p style=color:red>Wrong code/password</p><a href=/login class=btn>Retry</a> <a href=/reset-password class=btn-orange>Forgot Password?</a></div>")
    return render_template_string(BASE, content='<div class=card style="max-width:400px;margin:30px auto"><h3>🔐 Login</h3><form method=post>School Code:<input name=school_code required placeholder="ADMIN or code" style="text-transform:uppercase">Password:<input name=password type=password required><button class=btn style="width:100%;padding:12px">Login</button></form><p><small>Admin: ADMIN / luano2026</small><br><a href=/register>Register</a> | <a href=/reset-password>Forgot Password?</a></p></div>')

@app.route("/logout")
def logout(): session.clear(); return redirect("/login")

# PASSWORD RESET - FOR SCHOOLS AND ADMIN CAN RESET ANY
@app.route("/reset-password", methods=["GET","POST"])
def reset_password():
    # If not logged in, allow reset via school code + new password (simple version for office)
    if request.method=="POST":
        if session.get('school_id'):
            # Logged in user changing own password
            old=request.form.get('old_password',''); new=request.form.get('new_password',''); confirm=request.form.get('confirm_password','')
            u=fetch_one("SELECT * FROM schools WHERE id=?", (session['school_id'],))
            if not check_password_hash(u['password'], old):
                return render_template_string(BASE, content="<div class=card><p style=color:red>Old password wrong</p><a href=/reset-password class=btn>Back</a></div>")
            if new!=confirm or len(new)<4:
                return render_template_string(BASE, content="<div class=card><p style=color:red>New passwords don't match or too short</p><a href=/reset-password class=btn>Back</a></div>")
            execute("UPDATE schools SET password=? WHERE id=?", (generate_password_hash(new), session['school_id']))
            return render_template_string(BASE, content="<div class=card><div class=alert>✅ Password changed! Please login again</div><a href=/logout class=btn>Login Again</a></div>")
        else:
            # Not logged in - reset via school code (office use)
            code=request.form.get('school_code','').strip().upper()
            new=request.form.get('new_password',''); confirm=request.form.get('confirm_password','')
            u=fetch_one("SELECT * FROM schools WHERE school_code=?", (code,))
            if not u:
                return render_template_string(BASE, content=f"<div class=card><p style=color:red>School Code {code} not found</p><a href=/reset-password class=btn>Back</a></div>")
            if new!=confirm or len(new)<4:
                return render_template_string(BASE, content="<div class=card><p style=color:red>Passwords don't match or too short</p><a href=/reset-password class=btn>Back</a></div>")
            execute("UPDATE schools SET password=? WHERE school_code=?", (generate_password_hash(new), code))
            return render_template_string(BASE, content=f"<div class=card><div class=alert>✅ Password for {code} reset! New password set.</div><a href=/login class=btn>Login</a></div>")
    
    if session.get('school_id'):
        return render_template_string(BASE, content="""
        <div class=card style="max-width:450px;margin:20px auto">
        <h3>🔑 Change My Password</h3>
        <form method=post>
        Old Password:<input name=old_password type=password required>
        New Password:<input name=new_password type=password required placeholder="Min 4 chars">
        Confirm New:<input name=confirm_password type=password required>
        <button class=btn style="width:100%;padding:12px">Update Password</button>
        </form></div>
        """)
    else:
        return render_template_string(BASE, content="""
        <div class=card style="max-width:450px;margin:20px auto">
        <h3>🔑 Reset School Password</h3>
        <p><small>For schools that forgot password - enter school code and set new password (Admin or school owner)</small></p>
        <form method=post>
        School Code:*<input name=school_code required placeholder="e.g. 002 or 001" style="text-transform:uppercase">
        New Password:*<input name=new_password type=password required>
        Confirm New:*<input name=confirm_password type=password required>
        <button class=btn btn-orange style="width:100%;padding:12px">Reset Password</button>
        </form>
        <p><a href=/login>Back to Login</a></p>
        </div>
        """)

@app.route("/")
def my_files():
    if not session.get('school_id'): return redirect("/login")
    if session.get('role')=='admin': return redirect("/admin")
    files=fetch_all("SELECT * FROM files WHERE school_id=? ORDER BY uploaded_at DESC", (session['school_id'],))
    html=f"<div class=card><h3>📂 {session['school_name']}</h3><p>{len(files)} files</p></div><div class=card>"
    if not files: html+="<p>No files. <a href=/upload>Upload</a></p>"
    for f in files:
        kb=round((f['size'] or 0)/1024,1)
        html+=f'<div class=file-item><div><b>{f["original_name"]}</b><br><small>Type: {f["data_type"]} | {kb}KB</small></div><div><a class=btn href=/download/{f["id"]}>📥</a> <a class=btn-red href=/delete/{f["id"]}>🗑️</a></div></div>'
    html+="</div>"
    return render_template_string(BASE, content=html)

@app.route("/upload", methods=["GET","POST"])
def upload():
    if not session.get('school_id'): return redirect("/login")
    if request.method=="POST":
        file=request.files['file']
        data_type=request.form.get('data_type','Other'); desc=request.form.get('description','')
        filename=secure_filename(file.filename)
        filepath=os.path.join(UPLOAD_FOLDER, f"{session['school_id']}_{datetime.now().timestamp()}_{filename}")
        file.save(filepath)
        size=os.path.getsize(filepath)
        try:
            with open(filepath, 'rb') as fh:
                b64=base64.b64encode(fh.read()).decode('utf-8')
                if len(b64)>15_000_000: b64=None
        except: b64=None
        execute("INSERT INTO files (school_id, filename, original_name, data_type, uploaded_by, size, file_data, description, uploaded_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (session['school_id'], filepath, filename, data_type, session['school_name'], size, b64, desc, datetime.now().isoformat()))
        return redirect("/")
    opts="".join([f"<option>{d}</option>" for d in DATA_TYPES])
    return render_template_string(BASE, content=f'<div class=card style="max-width:600px;margin:20px auto"><h3>📤 Upload - {session["school_name"]}</h3><form method=post enctype=multipart/form-data>Data Type:<select name=data_type>{opts}</select><br>File:*<input type=file name=file required><br>Description:<textarea name=description></textarea><br><button class=btn style="width:100%;padding:12px">Upload with Backup</button></form></div>')

@app.route("/download/<int:file_id>")
def download(file_id):
    if not session.get('school_id'): return redirect("/login")
    f=fetch_one("SELECT * FROM files WHERE id=?", (file_id,)) if session.get('role')=='admin' else fetch_one("SELECT * FROM files WHERE id=? AND school_id=?", (file_id, session['school_id']))
    if not f: return "Not found",404
    if os.path.exists(f['filename']):
        return send_file(f['filename'], as_attachment=True, download_name=f['original_name'])
    elif f.get('file_data'):
        try:
            data=base64.b64decode(f['file_data'])
            os.makedirs(UPLOAD_FOLDER, exist_ok=True)
            with open(f['filename'], 'wb') as out: out.write(data)
            return send_file(f['filename'], as_attachment=True, download_name=f['original_name'])
        except Exception as e: return f"Recovery failed: {e}",500
    else: return "No backup",404

@app.route("/delete/<int:file_id>")
def delete_file(file_id):
    if not session.get('school_id'): return redirect("/login")
    files=fetch_all("SELECT * FROM files WHERE id=?", (file_id,)) if session.get('role')=='admin' else fetch_all("SELECT * FROM files WHERE id=? AND school_id=?", (file_id, session['school_id']))
    if files:
        try: os.remove(files[0]['filename'])
        except: pass
        execute("DELETE FROM files WHERE id=?", (file_id,)) if session.get('role')=='admin' else execute("DELETE FROM files WHERE id=? AND school_id=?", (file_id, session['school_id']))
    return redirect("/admin" if session.get('role')=='admin' else "/")

@app.route("/admin")
def admin_dash():
    if session.get('role')!='admin': return redirect("/login")
    files=fetch_all("SELECT f.*, s.school_name, s.school_code, s.district FROM files f JOIN schools s ON f.school_id=s.id ORDER BY f.uploaded_at DESC")
    schools=fetch_all("SELECT * FROM schools WHERE role='school' ORDER BY created_at DESC")
    html=f"<div class=card><h3>👑 Admin Dashboard</h3><p><b>{len(schools)} Schools</b> | <b>{len(files)} Files</b></p><a href=/admin/schools class=btn>Manage Schools</a> <a href=/admin/backup class='btn btn-green'>Backup Center</a></div><div class=card><h3>Recent Files</h3>"
    for f in files[:15]:
        html+=f'<div class=file-item><div><b>{f["original_name"]}</b> [{f["school_code"]}]<br><small>{f["school_name"]}</small></div><div><a class=btn href=/download/{f["id"]}>📥</a></div></div>'
    html+="</div>"
    return render_template_string(BASE, content=html)

# SCHOOLS LIST WITH EDIT/DELETE + PASSWORD RESET
@app.route("/admin/schools")
def admin_schools():
    if session.get('role')!='admin': return redirect("/login")
    schools=fetch_all("SELECT s.*, COUNT(f.id) as file_count FROM schools s LEFT JOIN files f ON f.school_id=s.id WHERE s.role='school' GROUP BY s.id ORDER BY s.created_at DESC")
    html="""
    <div class=card><h3>🏫 Schools Management - Edit/Delete/Reset Password</h3>
    <table><tr><th>Code</th><th>Name</th><th>District</th><th>Email</th><th>Files</th><th>Actions</th></tr>
    """
    for s in schools:
        html+=f"""
        <tr>
        <td><b>{s['school_code']}</b></td>
        <td>{s['school_name']}</td>
        <td>{s.get('district','')}</td>
        <td>{s.get('email','')}</td>
        <td>{s['file_count']}</td>
        <td>
        <a href="/admin/schools/edit/{s['id']}" class="btn btn-blue">✏️ Edit</a>
        <a href="/admin/schools/reset/{s['id']}" class="btn btn-orange">🔑 Reset Pwd</a>
        <a href="/admin/schools/delete/{s['id']}" class="btn btn-red" onclick="return confirm('DELETE {s['school_name']} and ALL its files? This cannot be undone!')">🗑️ Delete</a>
        </td></tr>
        """
    html+="</table></div>"
    return render_template_string(BASE, content=html)

@app.route("/admin/schools/edit/<int:school_id>", methods=["GET","POST"])
def edit_school(school_id):
    if session.get('role')!='admin': return redirect("/login")
    school=fetch_one("SELECT * FROM schools WHERE id=?", (school_id,))
    if not school: return "School not found",404
    if request.method=="POST":
        name=request.form['school_name'].strip()
        code=request.form['school_code'].strip().upper()
        district=request.form['district'].strip()
        email=request.form['email'].strip()
        # Check if new code conflicts
        existing=fetch_one("SELECT * FROM schools WHERE school_code=? AND id!=?", (code, school_id))
        if existing:
            return render_template_string(BASE, content=f"<div class=card><p style=color:red>Code {code} already used by another school!</p><a href=/admin/schools/edit/{school_id} class=btn>Back</a></div>")
        execute("UPDATE schools SET school_name=?, school_code=?, district=?, email=? WHERE id=?", (name, code, district, email, school_id))
        return redirect("/admin/schools")
    return render_template_string(BASE, content=f"""
    <div class=card style="max-width:500px;margin:20px auto">
    <h3>✏️ Edit School - {school['school_name']}</h3>
    <form method=post>
    School Name:<input name=school_name required value="{school['school_name']}">
    School Code:<input name=school_code required value="{school['school_code']}" style="text-transform:uppercase">
    District:<input name=district value="{school.get('district','')}">
    Email:<input name=email type=email value="{school.get('email','')}">
    <button class=btn style="width:100%;padding:12px">Save Changes</button>
    </form>
    <p><a href=/admin/schools class=btn>Cancel</a></p>
    </div>
    """)

@app.route("/admin/schools/reset/<int:school_id>", methods=["GET","POST"])
def admin_reset_pwd(school_id):
    if session.get('role')!='admin': return redirect("/login")
    school=fetch_one("SELECT * FROM schools WHERE id=?", (school_id,))
    if not school: return "Not found",404
    if request.method=="POST":
        new=request.form['new_password']; confirm=request.form['confirm_password']
        if new!=confirm or len(new)<4:
            return render_template_string(BASE, content="<div class=card><p style=color:red>Passwords don't match or too short</p><a href=/admin/schools class=btn>Back</a></div>")
        execute("UPDATE schools SET password=? WHERE id=?", (generate_password_hash(new), school_id))
        return render_template_string(BASE, content=f"<div class=card><div class=alert>✅ Password for <b>{school['school_code']} - {school['school_name']}</b> reset to new password!</div><p>Tell school: New password is <b>{new}</b></p><a href=/admin/schools class=btn>Back to Schools</a></div>")
    return render_template_string(BASE, content=f"""
    <div class=card style="max-width:450px;margin:20px auto">
    <h3>🔑 Reset Password - {school['school_name']}</h3>
    <p>Code: <b>{school['school_code']}</b><br>Name: {school['school_name']}</p>
    <form method=post>
    New Password:*<input name=new_password type=password required placeholder="e.g. mkushi2026">
    Confirm New:*<input name=confirm_password type=password required>
    <button class=btn btn-orange style="width:100%;padding:12px">Reset Password</button>
    </form>
    <p><a href=/admin/schools class=btn>Cancel</a></p>
    </div>
    """)

@app.route("/admin/schools/delete/<int:school_id>")
def delete_school(school_id):
    if session.get('role')!='admin': return redirect("/login")
    school=fetch_one("SELECT * FROM schools WHERE id=?", (school_id,))
    if not school: return redirect("/admin/schools")
    if school['school_code']=='ADMIN':
        return render_template_string(BASE, content="<div class=card><p style=color:red>Cannot delete ADMIN!</p><a href=/admin/schools class=btn>Back</a></div>")
    # Delete all files of this school
    files=fetch_all("SELECT * FROM files WHERE school_id=?", (school_id,))
    for f in files:
        try: os.remove(f['filename'])
        except: pass
    execute("DELETE FROM files WHERE school_id=?", (school_id,))
    execute("DELETE FROM schools WHERE id=?", (school_id,))
    return redirect("/admin/schools")

# BACKUP CENTER
@app.route("/admin/backup")
def backup_center():
    if session.get('role')!='admin': return redirect("/login")
    backups=fetch_all("SELECT * FROM backups ORDER BY created_at DESC")
    html=f"<div class=card><h3>💾 Backup & Recovery</h3><p>{len(backups)} backups</p><a href=/admin/backup/create class='btn btn-green'>Create Backup</a> <a href=/admin/backup/download-zip class='btn btn-orange'>Download ZIP</a></div><div class=card><h3>Backup History</h3>"
    for b in backups:
        html+=f'<div class=file-item><div><b>{b["backup_name"]}</b><br><small>{b["created_at"]} | {b["file_count"]} files</small></div><div><a class=btn href=/admin/backup/restore/{b["id"]}>♻️ Restore</a> <a class=btn-red href=/admin/backup/delete/{b["id"]}>🗑️</a></div></div>'
    html+="</div>"
    return render_template_string(BASE, content=html)

@app.route("/admin/backup/create")
def create_backup():
    if session.get('role')!='admin': return redirect("/login")
    schools=fetch_all("SELECT * FROM schools"); files=fetch_all("SELECT id, school_id, original_name, data_type, uploaded_by, size, description, uploaded_at FROM files")
    backup_data={"created_at": datetime.now().isoformat(), "created_by": session['school_name'], "schools": schools, "files_meta": files}
    backup_json=json.dumps(backup_data); backup_name=f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    execute("INSERT INTO backups (backup_name, backup_type, file_count, school_count, size, created_by, backup_data) VALUES (?,?,?,?,?,?,?)",
            (backup_name, "full", len(files), len([s for s in schools if s['role']=='school']), len(backup_json), session['school_name'], backup_json))
    return redirect("/admin/backup")

@app.route("/admin/backup/download-zip")
def download_zip():
    if session.get('role')!='admin': return redirect("/login")
    schools=fetch_all("SELECT * FROM schools"); files=fetch_all("SELECT * FROM files")
    mem=io.BytesIO()
    with zipfile.ZipFile(mem, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr("schools.json", json.dumps(schools, indent=2))
        z.writestr("files_metadata.json", json.dumps([{k:v for k,v in f.items() if k!='file_data'} for f in files], indent=2))
    mem.seek(0)
    return send_file(mem, as_attachment=True, download_name=f"luano_debs_backup_{datetime.now().strftime('%Y%m%d')}.zip", mimetype="application/zip")

@app.route("/admin/backup/restore/<int:backup_id>")
def restore_backup(backup_id):
    if session.get('role')!='admin': return redirect("/login")
    b=fetch_one("SELECT * FROM backups WHERE id=?", (backup_id,))
    if not b: return "Not found",404
    try:
        data=json.loads(b['backup_data'])
        for s in data.get('schools', []):
            if s['school_code']=='ADMIN': continue
            if not fetch_one("SELECT * FROM schools WHERE school_code=?", (s['school_code'],)):
                execute("INSERT INTO schools (school_name, school_code, district, email, password, role) VALUES (?,?,?,?,?,?)",
                        (s['school_name'], s['school_code'], s.get('district',''), s.get('email',''), s['password'], s.get('role','school')))
        return render_template_string(BASE, content=f"<div class=card><div class=alert>✅ Restored {b['backup_name']}</div><a href=/admin/backup class=btn>Back</a></div>")
    except Exception as e: return f"Failed: {e}",500

@app.route("/admin/backup/delete/<int:backup_id>")
def delete_backup(backup_id):
    if session.get('role')!='admin': return redirect("/login")
    execute("DELETE FROM backups WHERE id=?", (backup_id,))
    return redirect("/admin/backup")

if __name__=="__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
