"""Small self-contained JWT authentication store for SignSpeak (stdlib only)."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, sqlite3, time
from pathlib import Path
from fastapi import HTTPException, Header

DB_PATH = Path(os.getenv('SIGNSPEAK_DB_PATH', str(Path(__file__).resolve().parent.parent / 'signspeak.sqlite3')))
JWT_SECRET = os.getenv('SIGNSPEAK_JWT_SECRET', '')
TOKEN_TTL = int(os.getenv('SIGNSPEAK_TOKEN_TTL', '43200'))


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'teacher',
        created_at INTEGER NOT NULL
    )''')
    conn.commit()
    return conn


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 310_000)
    return f"pbkdf2_sha256$310000${_b64(salt)}${_b64(digest)}"


def _verify(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, digest = stored.split('$')
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), base64.urlsafe_b64decode(salt + '=='), int(rounds))
        return hmac.compare_digest(_b64(actual), digest)
    except Exception:
        return False


def _token(user: dict) -> str:
    if len(JWT_SECRET) < 32:
        raise HTTPException(503, 'Authentication is not configured. Set SIGNSPEAK_JWT_SECRET to a random 32+ character value.')
    header = _b64(json.dumps({'alg':'HS256','typ':'JWT'}, separators=(',',':')).encode())
    payload = _b64(json.dumps({'sub':str(user['id']), 'email':user['email'], 'role':user['role'], 'name':user['name'], 'iat':int(time.time()), 'exp':int(time.time())+TOKEN_TTL}, separators=(',',':')).encode())
    signing = f'{header}.{payload}'
    signature = _b64(hmac.new(JWT_SECRET.encode(), signing.encode(), hashlib.sha256).digest())
    return f'{signing}.{signature}'


def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Authentication required.')
    try:
        token = authorization[7:]
        head, payload, signature = token.split('.')
        expected = _b64(hmac.new(JWT_SECRET.encode(), f'{head}.{payload}'.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected): raise ValueError('signature')
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        if claims.get('exp', 0) < time.time(): raise ValueError('expired')
        return {'id':int(claims['sub']), 'email':claims['email'], 'role':claims['role'], 'name':claims['name']}
    except Exception:
        raise HTTPException(401, 'Invalid or expired token.')


def register_user(name: str, email: str, password: str, role: str = 'teacher') -> dict:
    name, email = name.strip(), email.strip().lower()
    if len(name) < 2 or '@' not in email or len(password) < 8:
        raise HTTPException(400, 'Enter a name, valid email and password of at least 8 characters.')
    if role not in ('teacher', 'student'): raise HTTPException(400, 'Invalid role.')
    # Public self-registration is restricted to teacher accounts; student accounts can be created by admin tooling later.
    if role != 'teacher': raise HTTPException(403, 'Student accounts must be provisioned by a teacher.')
    conn = _db()
    try:
        cur = conn.execute('INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)', (name,email,_password_hash(password),role,int(time.time())))
        conn.commit()
        return {'id':cur.lastrowid,'name':name,'email':email,'role':role}
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'An account with this email already exists.')
    finally: conn.close()


def authenticate(email: str, password: str) -> dict:
    conn = _db()
    try:
        row = conn.execute('SELECT * FROM users WHERE email=?', (email.strip().lower(),)).fetchone()
        if not row or not _verify(password, row['password_hash']): raise HTTPException(401, 'Incorrect email or password.')
        return {'id':row['id'],'name':row['name'],'email':row['email'],'role':row['role']}
    finally: conn.close()
