import hashlib
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    make_response,
    render_template,
    request,
    send_file,
    send_from_directory,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

APP_SECRET = os.getenv('SECRET_KEY') or secrets.token_hex(32)
ADMIN_EMAIL = os.getenv('ADMIN_EMAIL', 'osamakhaireddin009@gmail.com').strip().lower()
ADMIN_INITIAL_PASSWORD = os.getenv('ADMIN_INITIAL_PASSWORD', '')
DB_PATH = BASE_DIR / os.getenv('DATABASE_PATH', 'osama_khaireddin.db')
UPLOAD_DIR = BASE_DIR / os.getenv('UPLOAD_FOLDER', 'uploads')
MAX_MB = int(os.getenv('MAX_CONTENT_LENGTH_MB', '250'))
SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
SESSION_DAYS = int(os.getenv('SESSION_LIFETIME_DAYS', '14'))
SESSION_COOKIE_NAME = 'ok_session'

ALLOWED_EXTENSIONS = {
    'image': {'png', 'jpg', 'jpeg', 'webp', 'gif'},
    'video': {'mp4', 'webm', 'mov', 'm4v'},
    'audio': {'mp3', 'wav', 'm4a', 'ogg', 'flac'},
    'file': {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'zip', 'rar', 'epub'},
    'cover': {'png', 'jpg', 'jpeg', 'webp'},
}
BLOCKED_EXTENSIONS = {'exe', 'bat', 'cmd', 'sh', 'php', 'js', 'py', 'rb', 'pl', 'dll', 'msi', 'svg', 'html', 'htm'}

DEFAULT_SETTINGS = {
    'site_name': 'osama khaireddin',
    'site_tagline': 'المنصة الرسمية للمحتوى المرئي والمسموع والمقروء',
    'hero_title': 'أهلاً بكم في منصة osama khaireddin',
    'hero_subtitle': 'مكتبة شاملة للصور والفيديوهات والتلاوات القرآنية والأناشيد والدروس والمقالات والملفات، متاحة للجميع للمشاهدة والاستماع والتحميل مباشرة.',
    'primary_color': '#D4AF37',
    'secondary_color': '#F3D98B',
    'dark_bg': '#09090B',
    'light_bg': '#F5F5F7',
    'glass_blur': '22',
    'glass_opacity': '0.68',
    'default_theme': 'dark',
    'font_family': 'IBM Plex Sans Arabic',
    'font_size_base': '16',
    'card_radius': '22',
    'enable_animations': 'true',
    'allow_registration': 'true',
    'default_allow_download': 'true',
    'show_whatsapp_fab': 'true',
    'whatsapp_number': '',
    'whatsapp_message': 'السلام عليكم، أتواصل معك من موقع osama khaireddin',
    'seo_title': 'osama khaireddin | المنصة الرسمية',
    'seo_description': 'منصة osama khaireddin لنشر ومشاركة الصور والفيديوهات والتلاوات القرآنية والأناشيد والدروس والمقالات والملفات.',
    'announcement_text': '',
    'show_announcement': 'false',
    'footer_heading': 'تابعني على منصاتي',
    'footer_copyright': 'osama khaireddin',
    'privacy_policy_text': 'نحترم خصوصية جميع الزوار. يتيح الموقع تصفح المحتوى العام ومشاهدته وتحميله (عند السماح) دون الحاجة لتسجيل حساب أو تقديم بيانات شخصية. عند إنشاء حساب اختياري أو استخدام لوحة الإدارة، تُحفظ كلمات المرور مشفرة بخوارزميات أمان حديثة ولا تُشارك بياناتك مع أي طرف ثالث.',
    'terms_of_use_text': 'جميع المواد المنشورة على منصة osama khaireddin مخصصة للاستفادة الشخصية والمشاركة المحترمة. يُسمح بتحميل المحتوى فقط للمنشورات التي يفعّل المشرف لها خيار التحميل. يُمنع إعادة رفع المواد المحمية أو محاولة التحايل على قيود التحميل.',
    'social_links': json.dumps([
        {'id': 'facebook', 'name': 'فيسبوك', 'url': ''},
        {'id': 'youtube', 'name': 'يوتيوب', 'url': ''},
        {'id': 'telegram', 'name': 'تيليجرام', 'url': ''},
        {'id': 'instagram', 'name': 'إنستجرام', 'url': ''},
        {'id': 'whatsapp', 'name': 'واتساب', 'url': ''},
        {'id': 'website', 'name': 'الموقع الشخصي', 'url': ''},
    ], ensure_ascii=False),
    'sections_config': json.dumps([
        {'id': 'image', 'name': 'الصور', 'visible': True, 'order': 1},
        {'id': 'video', 'name': 'الفيديوهات', 'visible': True, 'order': 2},
        {'id': 'audio', 'name': 'الصوتيات', 'visible': True, 'order': 3},
        {'id': 'article', 'name': 'النصوص والمقالات', 'visible': True, 'order': 4},
        {'id': 'file', 'name': 'الملفات', 'visible': True, 'order': 5},
    ], ensure_ascii=False),
}

DEFAULT_CATEGORIES = [
    ('تلاوات قرآنية', 'quran-recitations', 'audio', 1),
    ('أناشيد وإبتهالات', 'anasheed', 'audio', 2),
    ('دروس ومحاضرات', 'lessons', 'audio', 3),
    ('تصوير وإبداع', 'photography', 'image', 4),
    ('مقاطع مميزة', 'featured-videos', 'video', 5),
    ('مقالات وخواطر', 'articles', 'article', 6),
    ('مراجع وكتب', 'books-files', 'file', 7),
]

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, static_folder='static', template_folder='templates')
app.config['SECRET_KEY'] = APP_SECRET
app.config['MAX_CONTENT_LENGTH'] = MAX_MB * 1024 * 1024


def utcnow_str() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def get_db() -> sqlite3.Connection:
    if 'db' not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON;')
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    schema_sql = (BASE_DIR / 'schema.sql').read_text(encoding='utf-8')
    conn.executescript(schema_sql)

    for k, v in DEFAULT_SETTINGS.items():
        conn.execute(
            'INSERT OR IGNORE INTO site_settings (key, value, updated_at) VALUES (?, ?, ?)',
            (k, v, utcnow_str()),
        )

    for name, slug, sec, order in DEFAULT_CATEGORIES:
        conn.execute(
            'INSERT OR IGNORE INTO categories (name, slug, section_type, sort_order, is_visible) VALUES (?, ?, ?, ?, 1)',
            (name, slug, sec, order),
        )

    admin_row = conn.execute('SELECT id FROM users WHERE LOWER(email) = ?', (ADMIN_EMAIL,)).fetchone()
    if not admin_row:
        if ADMIN_INITIAL_PASSWORD:
            pw_hash = generate_password_hash(ADMIN_INITIAL_PASSWORD, method='scrypt')
            conn.execute(
                'INSERT INTO users (name, email, password_hash, role, is_banned, created_at, updated_at) VALUES (?, ?, ?, ?, 0, ?, ?)',
                ('أسامة خير الدين', ADMIN_EMAIL, pw_hash, 'admin', utcnow_str(), utcnow_str()),
            )
            print(f'[INIT] Admin account created for {ADMIN_EMAIL}.')
        else:
            print('[WARNING] ADMIN_INITIAL_PASSWORD is not set in .env! Admin account was not seeded.')
    else:
        conn.execute(
            "UPDATE users SET role = 'admin', is_banned = 0 WHERE id = ?",
            (admin_row['id'],),
        )

    conn.commit()
    conn.close()


def log_audit(admin_id: int | None, action: str, target_type: str = '', target_id: str = '', details: str = ''):
    db = get_db()
    db.execute(
        'INSERT INTO audit_logs (admin_id, action, target_type, target_id, details, created_at) VALUES (?, ?, ?, ?, ?, ?)',
        (admin_id, action, target_type, str(target_id), details, utcnow_str()),
    )


def get_current_user():
    if hasattr(g, 'current_user'):
        return g.current_user
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            raw_token = auth_header[7:].strip()
    if not raw_token:
        g.current_user = None
        return None
    db = get_db()
    row = db.execute(
        '''
        SELECT u.id, u.name, u.email, u.role, u.is_banned, u.ban_reason, u.created_at, s.expires_at, s.revoked_at
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ?
        ''',
        (hash_token(raw_token),),
    ).fetchone()
    if not row:
        g.current_user = None
        return None
    if row['revoked_at'] or row['is_banned'] or row['expires_at'] < utcnow_str():
        g.current_user = None
        return None
    user_dict = dict(row)
    user_dict.pop('expires_at', None)
    user_dict.pop('revoked_at', None)
    g.current_user = user_dict
    return user_dict


def require_auth(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({'error': 'يجب تسجيل الدخول أو تم حظر هذا الحساب.'}), 401
        return f(*args, **kwargs)
    return wrapper


def require_admin(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({'error': 'غير مصرح. يرجى تسجيل الدخول بحساب المشرف.'}), 401
        if user['role'] != 'admin' or user['email'].lower() != ADMIN_EMAIL or user['is_banned']:
            return jsonify({'error': 'ممنوع. هذه الصلاحية خاصة بالمشرف الرئيسي فقط.'}), 403
        return f(*args, **kwargs)
    return wrapper


def create_session_cookie(response, user_id: int):
    raw_token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    db = get_db()
    db.execute(
        'INSERT INTO sessions (token_hash, user_id, created_at, expires_at, user_agent, ip_address) VALUES (?, ?, ?, ?, ?, ?)',
        (hash_token(raw_token), user_id, utcnow_str(), expires, request.headers.get('User-Agent', '')[:250], request.remote_addr or ''),
    )
    db.execute('UPDATE users SET last_login_at = ? WHERE id = ?', (utcnow_str(), user_id))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE_NAME,
        raw_token,
        httponly=True,
        samesite='Lax',
        secure=SESSION_COOKIE_SECURE,
        max_age=SESSION_DAYS * 86400,
    )
    return response, raw_token


def save_uploaded_file(file_storage, expected_kind: str):
    if not file_storage or not file_storage.filename:
        return None
    orig_name = file_storage.filename.strip()
    ext = orig_name.rsplit('.', 1)[-1].lower() if '.' in orig_name else ''
    if not ext or ext in BLOCKED_EXTENSIONS:
        raise ValueError(f'نوع الملف غير مسموح به أمنياً (.{ext}).')
    allowed = ALLOWED_EXTENSIONS.get(expected_kind, ALLOWED_EXTENSIONS['file'])
    if ext not in allowed:
        raise ValueError(f'امتداد الملف .{ext} غير متوافق مع قسم {expected_kind}.')
    stored_name = f'{uuid.uuid4().hex}.{ext}'
    target_path = (UPLOAD_DIR / stored_name).resolve()
    if not str(target_path).startswith(str(UPLOAD_DIR.resolve())):
        raise ValueError('مسار ملف غير صالح.')
    file_storage.save(target_path)
    file_size = target_path.stat().st_size
    mime_type = file_storage.mimetype or mimetypes.guess_type(orig_name)[0] or 'application/octet-stream'
    return {
        'stored_name': stored_name,
        'original_filename': orig_name,
        'mime_type': mime_type,
        'file_size': file_size,
    }


def serialize_post(row, include_file_info: bool = True):
    d = dict(row)
    d['allow_download'] = bool(d.get('allow_download', 1))
    d['has_file'] = bool(d.get('file_stored_name'))
    d['has_cover'] = bool(d.get('cover_stored_name'))
    d['stream_url'] = f"/api/media/{d['id']}/stream" if d['has_file'] else None
    d['cover_url'] = f"/api/media/{d['id']}/cover" if d['has_cover'] else None
    d['download_url'] = f"/api/posts/{d['id']}/download" if (d['allow_download'] and (d['has_file'] or d['section_type'] == 'article')) else None
    d.pop('file_stored_name', None)
    d.pop('cover_stored_name', None)
    return d


@app.after_request
def add_security_headers(resp):
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'SAMEORIGIN'
    resp.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    return resp


# -------------------- Frontend & PWA --------------------

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory(app.static_folder, filename)


# -------------------- Public APIs (No Login Required) --------------------

@app.route('/api/settings', methods=['GET'])
def api_get_settings():
    db = get_db()
    rows = db.execute('SELECT key, value FROM site_settings').fetchall()
    data = {r['key']: r['value'] for r in rows}
    for json_key in ('social_links', 'sections_config'):
        if json_key in data:
            try:
                data[json_key] = json.loads(data[json_key])
            except Exception:
                pass
    return jsonify(data)


@app.route('/api/categories', methods=['GET'])
def api_get_categories():
    db = get_db()
    rows = db.execute('SELECT * FROM categories WHERE is_visible = 1 ORDER BY sort_order ASC, id ASC').fetchall()
    return jsonify([dict(r) for r in rows])


@app.route('/api/posts', methods=['GET'])
def api_list_posts():
    db = get_db()
    q = (request.args.get('q') or '').strip()
    section_type = (request.args.get('type') or '').strip()
    category_id = (request.args.get('category') or '').strip()
    date_from = (request.args.get('date_from') or '').strip()
    date_to = (request.args.get('date_to') or '').strip()
    sort = (request.args.get('sort') or 'newest').strip()

    sql = '''
        SELECT p.*, c.name AS category_name
        FROM posts p
        LEFT JOIN categories c ON c.id = p.category_id
        WHERE p.status = 'published'
    '''
    params = []
    if section_type in ('image', 'video', 'audio', 'article', 'file'):
        sql += ' AND p.section_type = ?'
        params.append(section_type)
    if category_id.isdigit():
        sql += ' AND p.category_id = ?'
        params.append(int(category_id))
    if q:
        sql += ' AND (p.title LIKE ? OR p.description LIKE ? OR p.author_speaker LIKE ? OR p.content_html LIKE ?)'
        like = f'%{q}%'
        params.extend([like, like, like, like])
    if date_from:
        sql += ' AND date(COALESCE(p.published_at, p.created_at)) >= date(?)'
        params.append(date_from)
    if date_to:
        sql += ' AND date(COALESCE(p.published_at, p.created_at)) <= date(?)'
        params.append(date_to)

    order_sql = 'ORDER BY COALESCE(p.published_at, p.created_at) DESC, p.id DESC'
    if sort == 'oldest':
        order_sql = 'ORDER BY COALESCE(p.published_at, p.created_at) ASC, p.id ASC'
    elif sort == 'popular':
        order_sql = 'ORDER BY p.view_count DESC, p.id DESC'
    rows = db.execute(f'{sql} {order_sql}', params).fetchall()
    return jsonify([serialize_post(r) for r in rows])


@app.route('/api/posts/<int:post_id>', methods=['GET'])
def api_get_post(post_id: int):
    db = get_db()
    user = get_current_user()
    is_admin = bool(user and user['role'] == 'admin' and user['email'].lower() == ADMIN_EMAIL)
    row = db.execute(
        '''
        SELECT p.*, c.name AS category_name
        FROM posts p
        LEFT JOIN categories c ON c.id = p.category_id
        WHERE p.id = ?
        ''',
        (post_id,),
    ).fetchone()
    if not row:
        return jsonify({'error': 'المنشور غير موجود.'}), 404
    if row['status'] != 'published' and not is_admin:
        return jsonify({'error': 'هذا المنشور غير متاح للعامة.'}), 403
    if row['status'] == 'published':
        db.execute('UPDATE posts SET view_count = view_count + 1 WHERE id = ?', (post_id,))
        db.commit()
    return jsonify(serialize_post(row))


@app.route('/api/media/<int:post_id>/cover', methods=['GET'])
def api_media_cover(post_id: int):
    db = get_db()
    row = db.execute('SELECT cover_stored_name, status FROM posts WHERE id = ?', (post_id,)).fetchone()
    if not row or not row['cover_stored_name']:
        abort(404)
    path = (UPLOAD_DIR / row['cover_stored_name']).resolve()
    if not path.exists() or not str(path).startswith(str(UPLOAD_DIR.resolve())):
        abort(404)
    return send_file(path, conditional=True)


@app.route('/api/media/<int:post_id>/stream', methods=['GET'])
def api_media_stream(post_id: int):
    db = get_db()
    row = db.execute('SELECT file_stored_name, mime_type, original_filename, status FROM posts WHERE id = ?', (post_id,)).fetchone()
    if not row or not row['file_stored_name']:
        abort(404)
    user = get_current_user()
    is_admin = bool(user and user['role'] == 'admin' and user['email'].lower() == ADMIN_EMAIL)
    if row['status'] != 'published' and not is_admin:
        abort(403)
    path = (UPLOAD_DIR / row['file_stored_name']).resolve()
    if not path.exists() or not str(path).startswith(str(UPLOAD_DIR.resolve())):
        abort(404)

    file_size = path.stat().st_size
    mime = row['mime_type'] or 'application/octet-stream'
    range_header = request.headers.get('Range')
    if not range_header:
        return send_file(path, mimetype=mime, conditional=True)

    match = re.search(r'bytes=(\d+)-(\d*)', range_header)
    if not match:
        return send_file(path, mimetype=mime, conditional=True)
    byte1 = int(match.group(1))
    byte2 = int(match.group(2)) if match.group(2) else file_size - 1
    byte2 = min(byte2, file_size - 1)
    if byte1 > byte2 or byte1 >= file_size:
        return Response(status=416, headers={'Content-Range': f'bytes */{file_size}'})

    length = byte2 - byte1 + 1
    with open(path, 'rb') as f:
        f.seek(byte1)
        data = f.read(length)
    resp = Response(data, 206, mimetype=mime, direct_passthrough=True)
    resp.headers['Content-Range'] = f'bytes {byte1}-{byte2}/{file_size}'
    resp.headers['Accept-Ranges'] = 'bytes'
    resp.headers['Content-Length'] = str(length)
    return resp


@app.route('/api/posts/<int:post_id>/download', methods=['GET'])
def api_download_post(post_id: int):
    db = get_db()
    row = db.execute('SELECT * FROM posts WHERE id = ?', (post_id,)).fetchone()
    if not row or row['status'] != 'published':
        return jsonify({'error': 'المنشور غير موجود.'}), 404
    if not row['allow_download']:
        return jsonify({'error': 'التحميل غير مسموح لهذا المنشور من قبل المشرف.'}), 403
    if not row['file_stored_name']:
        return jsonify({'error': 'لا يوجد ملف مرفق بهذا المنشور.'}), 404
    path = (UPLOAD_DIR / row['file_stored_name']).resolve()
    if not path.exists() or not str(path).startswith(str(UPLOAD_DIR.resolve())):
        return jsonify({'error': 'الملف غير موجود على الخادم.'}), 404

    db.execute('UPDATE posts SET download_count = download_count + 1 WHERE id = ?', (post_id,))
    db.commit()
    orig_name = row['original_filename'] or f'file_{post_id}'
    safe_ascii = secure_filename(orig_name) or f'file_{post_id}'
    encoded = quote(orig_name)
    resp = make_response(send_file(path, as_attachment=True, download_name=safe_ascii, mimetype=row['mime_type'] or 'application/octet-stream'))
    resp.headers['Content-Disposition'] = f"attachment; filename=\"{safe_ascii}\"; filename*=UTF-8''{encoded}"
    return resp


@app.route('/api/posts/<int:post_id>/export/txt', methods=['GET'])
def api_export_article_txt(post_id: int):
    db = get_db()
    row = db.execute('SELECT * FROM posts WHERE id = ? AND status = "published"', (post_id,)).fetchone()
    if not row:
        return jsonify({'error': 'المقال غير موجود.'}), 404
    if not row['allow_download']:
        return jsonify({'error': 'التحميل غير مسموح لهذا المقال.'}), 403
    plain = re.sub(r'<[^>]+>', '', row['content_html'] or '')
    text = f"{row['title']}\n\n{row['description']}\n\n{plain}\n"
    encoded = quote(f"{row['title']}.txt")
    resp = Response(text.encode('utf-8'), mimetype='text/plain; charset=utf-8')
    resp.headers['Content-Disposition'] = f"attachment; filename=\"article_{post_id}.txt\"; filename*=UTF-8''{encoded}"
    return resp


# -------------------- Auth APIs --------------------

@app.route('/api/auth/register', methods=['POST'])
def api_register():
    db = get_db()
    allow_reg = db.execute("SELECT value FROM site_settings WHERE key = 'allow_registration'").fetchone()
    if allow_reg and allow_reg['value'] != 'true':
        return jsonify({'error': 'التسجيل مغلق حالياً من قبل المشرف.'}), 403
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    if not name or not email or len(password) < 6:
        return jsonify({'error': 'يرجى إدخال الاسم وبريد صحيح وكلمة مرور لا تقل عن 6 أحرف.'}), 400
    if email == ADMIN_EMAIL:
        return jsonify({'error': 'لا يمكن التسجيل بهذا البريد الإلكتروني.'}), 403
    exists = db.execute('SELECT id FROM users WHERE LOWER(email) = ?', (email,)).fetchone()
    if exists:
        return jsonify({'error': 'هذا البريد الإلكتروني مسجل مسبقاً.'}), 409

    pw_hash = generate_password_hash(password, method='scrypt')
    cur = db.execute(
        "INSERT INTO users (name, email, password_hash, role, is_banned, created_at, updated_at) VALUES (?, ?, ?, 'member', 0, ?, ?)",
        (name, email, pw_hash, utcnow_str(), utcnow_str()),
    )
    user_id = cur.lastrowid
    db.commit()
    resp = make_response(jsonify({'user': {'id': user_id, 'name': name, 'email': email, 'role': 'member'}}), 201)
    resp, _ = create_session_cookie(resp, user_id)
    return resp


@app.route('/api/auth/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    if not email or not password:
        return jsonify({'error': 'يرجى إدخال البريد الإلكتروني وكلمة المرور.'}), 400
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE LOWER(email) = ?', (email,)).fetchone()
    if not user or not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'البريد الإلكتروني أو كلمة المرور غير صحيحة.'}), 401
    if user['is_banned']:
        return jsonify({'error': 'تم حظر هذا الحساب ولا يمكنه تسجيل الدخول.'}), 403

    safe_user = {'id': user['id'], 'name': user['name'], 'email': user['email'], 'role': user['role']}
    resp = make_response(jsonify({'user': safe_user}))
    resp, _ = create_session_cookie(resp, user['id'])
    return resp


@app.route('/api/auth/logout', methods=['POST'])
def api_logout():
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token:
        db = get_db()
        db.execute('UPDATE sessions SET revoked_at = ? WHERE token_hash = ?', (utcnow_str(), hash_token(raw_token)))
        db.commit()
    resp = make_response(jsonify({'ok': True}))
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


@app.route('/api/auth/me', methods=['GET'])
def api_me():
    user = get_current_user()
    if not user:
        return jsonify({'user': None})
    return jsonify({'user': user})


@app.route('/api/auth/change-password', methods=['POST'])
@require_auth
def api_change_password():
    data = request.get_json(silent=True) or {}
    current_pw = data.get('current_password') or ''
    new_pw = data.get('new_password') or ''
    if len(new_pw) < 6:
        return jsonify({'error': 'كلمة المرور الجديدة يجب ألا تقل عن 6 أحرف.'}), 400
    db = get_db()
    user_id = g.current_user['id']
    row = db.execute('SELECT password_hash FROM users WHERE id = ?', (user_id,)).fetchone()
    if not check_password_hash(row['password_hash'], current_pw):
        return jsonify({'error': 'كلمة المرور الحالية غير صحيحة.'}), 400
    new_hash = generate_password_hash(new_pw, method='scrypt')
    db.execute('UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?', (new_hash, utcnow_str(), user_id))
    log_audit(user_id if g.current_user['role'] == 'admin' else None, 'change_password', 'user', str(user_id), 'تم تغيير كلمة المرور')
    db.commit()
    return jsonify({'ok': True, 'message': 'تم تحديث كلمة المرور بنجاح.'})


@app.route('/api/auth/forgot-password', methods=['POST'])
def api_forgot_password():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    if not email:
        return jsonify({'error': 'يرجى إدخال البريد الإلكتروني.'}), 400
    db = get_db()
    user = db.execute('SELECT id FROM users WHERE LOWER(email) = ?', (email,)).fetchone()
    if user:
        raw_token = secrets.token_urlsafe(24)
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
        db.execute(
            'INSERT INTO password_resets (user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)',
            (user['id'], hash_token(raw_token), expires, utcnow_str()),
        )
        db.commit()
        smtp_configured = bool(os.getenv('SMTP_HOST') and os.getenv('SMTP_USER') and os.getenv('SMTP_PASSWORD'))
        if not smtp_configured:
            return jsonify({
                'ok': True,
                'smtp_configured': False,
                'message': 'تم إنشاء طلب استعادة كلمة المرور، لكن خدمة البريد SMTP غير مربوطة في ملف .env بعد. أضف بيانات SMTP لإرسال الرسائل تلقائياً.',
            })
    return jsonify({'ok': True, 'message': 'إذا كان البريد الإلكتروني مسجلاً لدينا، فسيتم إرسال تعليمات الاستعادة.'})


# -------------------- Admin APIs --------------------

@app.route('/api/admin/stats', methods=['GET'])
@require_admin
def api_admin_stats():
    db = get_db()
    stats = {
        'users_total': db.execute('SELECT COUNT(*) FROM users').fetchone()[0],
        'users_banned': db.execute('SELECT COUNT(*) FROM users WHERE is_banned = 1').fetchone()[0],
        'posts_total': db.execute('SELECT COUNT(*) FROM posts').fetchone()[0],
        'posts_published': db.execute("SELECT COUNT(*) FROM posts WHERE status = 'published'").fetchone()[0],
        'posts_draft': db.execute("SELECT COUNT(*) FROM posts WHERE status = 'draft'").fetchone()[0],
        'images_count': db.execute("SELECT COUNT(*) FROM posts WHERE section_type = 'image'").fetchone()[0],
        'videos_count': db.execute("SELECT COUNT(*) FROM posts WHERE section_type = 'video'").fetchone()[0],
        'audios_count': db.execute("SELECT COUNT(*) FROM posts WHERE section_type = 'audio'").fetchone()[0],
        'articles_count': db.execute("SELECT COUNT(*) FROM posts WHERE section_type = 'article'").fetchone()[0],
        'files_count': db.execute("SELECT COUNT(*) FROM posts WHERE section_type = 'file'").fetchone()[0],
        'total_views': db.execute('SELECT COALESCE(SUM(view_count), 0) FROM posts').fetchone()[0],
        'total_downloads': db.execute('SELECT COALESCE(SUM(download_count), 0) FROM posts').fetchone()[0],
    }
    return jsonify(stats)


@app.route('/api/admin/posts', methods=['GET'])
@require_admin
def api_admin_list_posts():
    db = get_db()
    rows = db.execute(
        '''
        SELECT p.*, c.name AS category_name
        FROM posts p
        LEFT JOIN categories c ON c.id = p.category_id
        ORDER BY p.created_at DESC, p.id DESC
        '''
    ).fetchall()
    return jsonify([serialize_post(r) for r in rows])


@app.route('/api/admin/posts', methods=['POST'])
@require_admin
def api_admin_create_post():
    form = request.form if request.form else (request.get_json(silent=True) or {})
    title = (form.get('title') or '').strip()
    section_type = (form.get('section_type') or 'article').strip()
    if not title or section_type not in ('image', 'video', 'audio', 'article', 'file'):
        return jsonify({'error': 'يرجى إدخال العنوان واختيار قسم صحيح.'}), 400
    description = (form.get('description') or '').strip()
    content_html = form.get('content_html') or ''
    author_speaker = (form.get('author_speaker') or '').strip()
    category_id = form.get('category_id')
    category_id = int(category_id) if str(category_id).isdigit() else None
    allow_download = 1 if str(form.get('allow_download', 'true')).lower() in ('1', 'true', 'yes', 'on') else 0
    status = 'draft' if form.get('status') == 'draft' else 'published'

    file_meta = None
    cover_meta = None
    try:
        if 'file' in request.files and request.files['file'].filename:
            file_meta = save_uploaded_file(request.files['file'], section_type)
        if 'cover' in request.files and request.files['cover'].filename:
            cover_meta = save_uploaded_file(request.files['cover'], 'cover')
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    now = utcnow_str()
    published_at = now if status == 'published' else None
    db = get_db()
    cur = db.execute(
        '''
        INSERT INTO posts (
            title, description, content_html, section_type, category_id, author_speaker,
            cover_stored_name, cover_original_name, file_stored_name, original_filename,
            mime_type, file_size, allow_download, status, created_by, created_at, updated_at, published_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            title, description, content_html, section_type, category_id, author_speaker,
            cover_meta['stored_name'] if cover_meta else None,
            cover_meta['original_filename'] if cover_meta else None,
            file_meta['stored_name'] if file_meta else None,
            file_meta['original_filename'] if file_meta else None,
            file_meta['mime_type'] if file_meta else None,
            file_meta['file_size'] if file_meta else 0,
            allow_download, status, g.current_user['id'], now, now, published_at,
        ),
    )
    post_id = cur.lastrowid
    log_audit(g.current_user['id'], 'create_post', 'post', str(post_id), f'إنشاء منشور: {title}')
    db.commit()
    row = db.execute('SELECT p.*, c.name AS category_name FROM posts p LEFT JOIN categories c ON c.id = p.category_id WHERE p.id = ?', (post_id,)).fetchone()
    return jsonify(serialize_post(row)), 201


@app.route('/api/admin/posts/<int:post_id>', methods=['PUT'])
@require_admin
def api_admin_update_post(post_id: int):
    db = get_db()
    existing = db.execute('SELECT * FROM posts WHERE id = ?', (post_id,)).fetchone()
    if not existing:
        return jsonify({'error': 'المنشور غير موجود.'}), 404
    form = request.form if request.form else (request.get_json(silent=True) or {})
    title = (form.get('title', existing['title']) or '').strip()
    section_type = (form.get('section_type', existing['section_type']) or existing['section_type']).strip()
    description = form.get('description', existing['description'])
    content_html = form.get('content_html', existing['content_html'])
    author_speaker = form.get('author_speaker', existing['author_speaker'])
    category_id = form.get('category_id', existing['category_id'])
    category_id = int(category_id) if str(category_id).isdigit() else None
    allow_download = existing['allow_download']
    if 'allow_download' in form:
        allow_download = 1 if str(form.get('allow_download')).lower() in ('1', 'true', 'yes', 'on') else 0
    status = form.get('status', existing['status'])
    if status not in ('published', 'draft'):
        status = existing['status']

    file_stored, orig_fn, mime, fsize = existing['file_stored_name'], existing['original_filename'], existing['mime_type'], existing['file_size']
    cover_stored, cover_orig = existing['cover_stored_name'], existing['cover_original_name']

    try:
        if 'file' in request.files and request.files['file'].filename:
            new_file = save_uploaded_file(request.files['file'], section_type)
            if file_stored and (UPLOAD_DIR / file_stored).exists():
                (UPLOAD_DIR / file_stored).unlink(missing_ok=True)
            file_stored, orig_fn, mime, fsize = new_file['stored_name'], new_file['original_filename'], new_file['mime_type'], new_file['file_size']
        if 'cover' in request.files and request.files['cover'].filename:
            new_cov = save_uploaded_file(request.files['cover'], 'cover')
            if cover_stored and (UPLOAD_DIR / cover_stored).exists():
                (UPLOAD_DIR / cover_stored).unlink(missing_ok=True)
            cover_stored, cover_orig = new_cov['stored_name'], new_cov['original_filename']
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    published_at = existing['published_at'] or (utcnow_str() if status == 'published' else None)
    db.execute(
        '''
        UPDATE posts SET title=?, description=?, content_html=?, section_type=?, category_id=?,
        author_speaker=?, cover_stored_name=?, cover_original_name=?, file_stored_name=?,
        original_filename=?, mime_type=?, file_size=?, allow_download=?, status=?,
        updated_at=?, published_at=?
        WHERE id=?
        ''',
        (
            title, description, content_html, section_type, category_id, author_speaker,
            cover_stored, cover_orig, file_stored, orig_fn, mime, fsize,
            allow_download, status, utcnow_str(), published_at, post_id,
        ),
    )
    log_audit(g.current_user['id'], 'update_post', 'post', str(post_id), f'تعديل منشور: {title}')
    db.commit()
    row = db.execute('SELECT p.*, c.name AS category_name FROM posts p LEFT JOIN categories c ON c.id = p.category_id WHERE p.id = ?', (post_id,)).fetchone()
    return jsonify(serialize_post(row))


@app.route('/api/admin/posts/<int:post_id>', methods=['DELETE'])
@require_admin
def api_admin_delete_post(post_id: int):
    db = get_db()
    existing = db.execute('SELECT title, file_stored_name, cover_stored_name FROM posts WHERE id = ?', (post_id,)).fetchone()
    if not existing:
        return jsonify({'error': 'المنشور غير موجود.'}), 404
    for col in ('file_stored_name', 'cover_stored_name'):
        if existing[col]:
            (UPLOAD_DIR / existing[col]).unlink(missing_ok=True)
    db.execute('DELETE FROM posts WHERE id = ?', (post_id,))
    log_audit(g.current_user['id'], 'delete_post', 'post', str(post_id), f"حذف منشور: {existing['title']}")
    db.commit()
    return jsonify({'ok': True})


@app.route('/api/admin/users', methods=['GET'])
@require_admin
def api_admin_users():
    db = get_db()
    rows = db.execute('SELECT id, name, email, role, is_banned, ban_reason, created_at, last_login_at FROM users ORDER BY created_at DESC').fetchall()
    return jsonify([dict(r) for r in rows])


@app.route('/api/admin/users/<int:user_id>/ban', methods=['POST'])
@require_admin
def api_admin_ban_user(user_id: int):
    db = get_db()
    target = db.execute('SELECT id, email, role FROM users WHERE id = ?', (user_id,)).fetchone()
    if not target:
        return jsonify({'error': 'المستخدم غير موجود.'}), 404
    if target['role'] == 'admin' or target['email'].lower() == ADMIN_EMAIL:
        return jsonify({'error': 'لا يمكن حظر حساب المشرف الرئيسي.'}), 403
    data = request.get_json(silent=True) or {}
    reason = (data.get('reason') or 'حظر إداري').strip()
    now = utcnow_str()
    db.execute('UPDATE users SET is_banned = 1, ban_reason = ?, updated_at = ? WHERE id = ?', (reason, now, user_id))
    db.execute('UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL', (now, user_id))
    log_audit(g.current_user['id'], 'ban_user', 'user', str(user_id), f"حظر {target['email']} وإبطال جلساته")
    db.commit()
    return jsonify({'ok': True})


@app.route('/api/admin/users/<int:user_id>/unban', methods=['POST'])
@require_admin
def api_admin_unban_user(user_id: int):
    db = get_db()
    target = db.execute('SELECT id, email FROM users WHERE id = ?', (user_id,)).fetchone()
    if not target:
        return jsonify({'error': 'المستخدم غير موجود.'}), 404
    db.execute('UPDATE users SET is_banned = 0, ban_reason = NULL, updated_at = ? WHERE id = ?', (utcnow_str(), user_id))
    log_audit(g.current_user['id'], 'unban_user', 'user', str(user_id), f"إلغاء حظر {target['email']}")
    db.commit()
    return jsonify({'ok': True})


@app.route('/api/admin/settings', methods=['PUT'])
@require_admin
def api_admin_update_settings():
    data = request.get_json(silent=True) or {}
    db = get_db()
    now = utcnow_str()
    for key, val in data.items():
        if key not in DEFAULT_SETTINGS:
            continue
        store_val = json.dumps(val, ensure_ascii=False) if isinstance(val, (list, dict)) else str(val)
        db.execute(
            'INSERT INTO site_settings (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at',
            (key, store_val, now),
        )
    log_audit(g.current_user['id'], 'update_settings', 'settings', 'site', f'تحديث {len(data)} إعداد')
    db.commit()
    return api_get_settings()


@app.route('/api/admin/settings/reset', methods=['POST'])
@require_admin
def api_admin_reset_settings():
    db = get_db()
    now = utcnow_str()
    for k, v in DEFAULT_SETTINGS.items():
        db.execute(
            'INSERT INTO site_settings (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at',
            (k, v, now),
        )
    log_audit(g.current_user['id'], 'reset_settings', 'settings', 'site', 'استعادة الإعدادات الافتراضية')
    db.commit()
    return api_get_settings()


@app.route('/api/admin/audit-logs', methods=['GET'])
@require_admin
def api_admin_audit_logs():
    db = get_db()
    rows = db.execute('SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100').fetchall()
    return jsonify([dict(r) for r in rows])


init_db()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', '5000')), debug=False)
