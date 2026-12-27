import os
import re
import random
import string
import secrets
import threading
import time
import urllib.parse
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, g, request, jsonify, redirect, session
from sqlalchemy import func, inspect, text
from sqlalchemy.exc import IntegrityError
from flask_socketio import SocketIO, ConnectionRefusedError, emit
from flask_cors import CORS
from auth import OneTimeCodes, RateLimiter, Sessions, signing_key
from db import db, hash_password, check_password
from models import User, PlayerStats, GameRoom, UserSettings
from game import Table
from variants import make_table, restore_table
from rooms import Room

def load_dotenv(path=None):
    path = path or os.path.join(os.path.dirname(__file__), '.env')
    if not os.path.exists(path):
        return
    with open(path, 'r', encoding='utf-8') as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

load_dotenv()

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///blackjack_dev.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# Neon (serverless Postgres) drops idle connections; pre-ping + recycle so a
# stale connection is transparently replaced instead of throwing mid-request.
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_pre_ping': True,
    'pool_recycle': 280,
}
app.config['SECRET_KEY'] = signing_key(os.environ.get('SECRET_KEY'))
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'   # only used during Discord sign-in

# --- OAuth / front-end config (all read from backend/.env) ---
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173')
BACKEND_URL = os.environ.get('BACKEND_URL', 'http://localhost:5000')
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')
DISCORD_CLIENT_ID = os.environ.get('DISCORD_CLIENT_ID', '')
DISCORD_CLIENT_SECRET = os.environ.get('DISCORD_CLIENT_SECRET', '')
APPLE_CLIENT_ID = os.environ.get('APPLE_CLIENT_ID', '')

# Behind a reverse proxy the caller's address is in X-Forwarded-For. Only trust
# that header when told to: anyone can send it.
if os.environ.get('TRUST_PROXY') == '1':
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)


def _allowed_origins():
    """Sites that may call this server: the frontend plus CORS_ORIGINS."""
    origins = {FRONTEND_URL.rstrip('/')}
    if '//localhost' in FRONTEND_URL:
        origins.add(FRONTEND_URL.rstrip('/').replace('//localhost', '//127.0.0.1'))
    extra = os.environ.get('CORS_ORIGINS', '')
    origins.update(o.strip().rstrip('/') for o in extra.split(',') if o.strip())
    return sorted(origins)


ALLOWED_ORIGINS = _allowed_origins()
CORS(app, origins=ALLOWED_ORIGINS)

db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins=ALLOWED_ORIGINS, async_mode='threading',
                    max_http_buffer_size=64 * 1024)

sessions = Sessions(app.config['SECRET_KEY'])
login_codes = OneTimeCodes()
login_limit = RateLimiter(per_minute=10, burst=10)       # per address
register_limit = RateLimiter(per_minute=3, burst=5)      # per address
event_limit = RateLimiter(per_minute=600, burst=40)      # per connection
new_room_limit = RateLimiter(per_minute=10, burst=10)    # per user

# Live rooms, keyed by room code.
ACTIVE_ROOMS = {}
# Serialises everything that decides where a user is seated. Always taken
# BEFORE a room lock, and only one room lock is held at a time.
SEAT_LOCK = threading.RLock()


USERNAME_RE = re.compile(r'^[A-Za-z0-9 _.\-]{3,20}$')
PASSWORD_MIN, PASSWORD_MAX_BYTES = 8, 72        # 72 is bcrypt's own limit


def _signed_in(user):
    """The body every successful sign-in returns."""
    return {"username": user.username, "balance": user.balance,
            "token": sessions.issue(user.id)}


def _user_from_token(token):
    uid = sessions.user_id(token)
    return db.session.get(User, uid) if uid is not None else None


def require_session(view):
    """REST: `Authorization: Bearer <token>`; the account is in g.user."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        scheme, _, token = request.headers.get('Authorization', '').partition(' ')
        g.user = _user_from_token(token) if scheme == 'Bearer' else None
        if g.user is None:
            return jsonify({"error": "Please sign in again."}), 401
        return view(*args, **kwargs)
    return wrapped


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _text(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ''


def _name_taken(name, except_id=None):
    if name.lower() in (b.lower() for b in BOT_POOL):
        return True                              # a bot's name would share its seat
    q = User.query.filter(func.lower(User.username) == name.lower())
    if except_id is not None:
        q = q.filter(User.id != except_id)
    return q.first() is not None


def _unique_username(base):
    """Turn a raw string into a valid, unused display username."""
    base = re.sub(r'[^A-Za-z0-9_.\-]', '', base or '')[:20] or 'player'
    if len(base) < 3:
        base = (base + 'player')[:20]
    candidate, n = base, 1
    while _name_taken(candidate):
        n += 1
        suffix = str(n)
        candidate = f"{base[:20 - len(suffix)]}{suffix}"
    return candidate


def get_or_create_social_user(email, balance=5000):
    """Look up (or create) a user by their immutable social identity (email).

    The account is anchored on `auth_email`, so the user can later rename their
    display `username` without a social re-login creating a duplicate account.
    Social-auth users never log in with a password, so we store an unusable
    random hash to satisfy the not-null column without enabling password login.
    """
    email = (email or '').strip()
    user = User.query.filter_by(auth_email=email).first()
    if user:
        return user
    # Legacy social users were keyed by username == email — backfill auth_email.
    legacy = User.query.filter_by(username=email).first()
    if legacy:
        if not legacy.auth_email:
            legacy.auth_email = email
            db.session.commit()
        return legacy
    # New social account: friendly default display name from the email handle.
    username = _unique_username(email.split('@')[0])
    user = User(username=username, auth_email=email,
                password_hash=hash_password(secrets.token_urlsafe(24)))
    db.session.add(user)
    db.session.commit()
    db.session.add(PlayerStats(user_id=user.id))
    db.session.commit()
    return user


def generate_room_code():
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        if code not in ACTIVE_ROOMS and not db.session.get(GameRoom, code):
            return code


with app.app_context():
    try:
        db.create_all()
    except Exception as e:
        print(f"DB init warning: {e}")
    # Self-migrate: add the auth_email column to pre-existing tables (no Alembic).
    # Idempotent — safe to run on every boot.
    try:
        if 'auth_email' not in {c['name'] for c in inspect(db.engine).get_columns('users')}:
            db.session.execute(text("ALTER TABLE users ADD COLUMN auth_email VARCHAR(255)"))
        db.session.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_auth_email ON users (auth_email)"))
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"auth_email migration note: {e}")


# =====================================================================
# REST: AUTH
# =====================================================================

@app.route('/api/register', methods=['POST'])
def register():
    if not register_limit.allow(request.remote_addr):
        return jsonify({"error": "Too many attempts. Try again in a minute."}), 429
    data = _body()
    username, password = _text(data, 'username'), _text(data, 'password')

    if not username or not password:
        return jsonify({"error": "Fields cannot be blank."}), 400
    if not USERNAME_RE.match(username):
        return jsonify({"error": "Username: 3–20 characters: letters, numbers, spaces, . _ -"}), 400
    if len(password) < PASSWORD_MIN:
        return jsonify({"error": f"Password: at least {PASSWORD_MIN} characters."}), 400
    if len(password.encode('utf-8')) > PASSWORD_MAX_BYTES:
        return jsonify({"error": "That password is too long."}), 400
    if _name_taken(username):
        return jsonify({"error": "Username already taken."}), 400

    try:
        new_user = User(username=username, password_hash=hash_password(password))
        db.session.add(new_user)
        db.session.flush()
        db.session.add(PlayerStats(user_id=new_user.id))
        db.session.commit()
    except IntegrityError:                       # two sign-ups at the same moment
        db.session.rollback()
        return jsonify({"error": "Username already taken."}), 400

    return jsonify({"success": "Account created. Please log in."}), 201


@app.route('/api/login', methods=['POST'])
def login():
    if not login_limit.allow(request.remote_addr):
        return jsonify({"error": "Too many attempts. Try again in a minute."}), 429
    data = _body()
    username, password = _text(data, 'username'), _text(data, 'password')

    user = User.query.filter_by(username=username).first()
    if not user or not check_password(password, user.password_hash):
        return jsonify({"error": "Invalid credentials."}), 401
    return jsonify(_signed_in(user)), 200


@app.route('/api/auth/exchange', methods=['POST'])
def exchange_login_code():
    """Swap the one-time code from an OAuth redirect for a session."""
    if not login_limit.allow(request.remote_addr):
        return jsonify({"error": "Too many attempts. Try again in a minute."}), 429
    uid = login_codes.redeem(_body().get('code'))
    user = db.session.get(User, uid) if uid is not None else None
    if not user:
        return jsonify({"error": "That sign-in link has expired. Try again."}), 401
    return jsonify(_signed_in(user)), 200


# =====================================================================
# REST: SOCIAL AUTH (Google / Discord / Apple)
# =====================================================================

@app.route('/api/auth/config', methods=['GET'])
def auth_config():
    """Tells the front-end which social providers are configured."""
    return jsonify({
        "google": bool(GOOGLE_CLIENT_ID),
        "discord": bool(DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET),
        "apple": bool(APPLE_CLIENT_ID),
        "googleClientId": GOOGLE_CLIENT_ID,
    }), 200


@app.route('/api/auth/google', methods=['POST'])
def auth_google():
    """Verify a Google Identity Services ID token and log the user in."""
    if not GOOGLE_CLIENT_ID:
        return jsonify({"error": "Google sign-in is not configured."}), 503

    if not login_limit.allow(request.remote_addr):
        return jsonify({"error": "Too many attempts. Try again in a minute."}), 429
    credential = _text(_body(), 'credential')
    if not credential:
        return jsonify({"error": "Missing Google credential."}), 400

    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests
        info = id_token.verify_oauth2_token(
            credential, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except Exception as e:
        print(f"Google token verify failed: {e}")
        return jsonify({"error": "Invalid Google credential."}), 401

    email = info.get('email')
    if not email or not info.get('email_verified'):
        return jsonify({"error": "Google account has no verified email."}), 400

    return jsonify(_signed_in(get_or_create_social_user(email))), 200


@app.route('/api/auth/discord/login', methods=['GET'])
def auth_discord_login():
    if not (DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET):
        return redirect(f"{FRONTEND_URL}/?auth_error=discord_not_configured")
    redirect_uri = f"{BACKEND_URL}/api/auth/discord/callback"
    # Ties the callback to this browser, so nobody can be signed in to
    # someone else's account by a crafted link.
    state = session['oauth_state'] = secrets.token_urlsafe(24)
    params = urllib.parse.urlencode({
        "client_id": DISCORD_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "identify email",
        "state": state,
    })
    return redirect(f"https://discord.com/api/oauth2/authorize?{params}")


@app.route('/api/auth/discord/callback', methods=['GET'])
def auth_discord_callback():
    import requests as http
    code = request.args.get('code')
    expected = session.pop('oauth_state', None)
    if not code or not expected or \
            not secrets.compare_digest(expected, request.args.get('state', '')):
        return redirect(f"{FRONTEND_URL}/?auth_error=discord_denied")
    redirect_uri = f"{BACKEND_URL}/api/auth/discord/callback"
    try:
        token_res = http.post("https://discord.com/api/oauth2/token", data={
            "client_id": DISCORD_CLIENT_ID,
            "client_secret": DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
        }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=10)
        token_res.raise_for_status()
        access = token_res.json()["access_token"]
        me = http.get("https://discord.com/api/users/@me",
                      headers={"Authorization": f"Bearer {access}"}, timeout=10).json()
    except Exception as e:
        print(f"Discord OAuth failed: {e}")
        return redirect(f"{FRONTEND_URL}/?auth_error=discord_failed")

    # An unverified email proves nothing: it could be someone else's.
    handle = (me.get('email') if me.get('verified') else None) \
        or f"{me.get('username','player')}#{me.get('id','')}"
    user = get_or_create_social_user(handle)
    qs = urllib.parse.urlencode({"login_code": login_codes.create(user.id)})
    return redirect(f"{FRONTEND_URL}/?{qs}")


@app.route('/api/auth/apple/login', methods=['GET', 'POST'])
def auth_apple_login():
    # Apple Sign In requires an Apple Developer account, a Services ID, and a
    # signed client-secret JWT. Scaffolded here; returns a clear status until
    # APPLE_CLIENT_ID (+ key material) are configured.
    if not APPLE_CLIENT_ID:
        return redirect(f"{FRONTEND_URL}/?auth_error=apple_not_configured")
    return redirect(f"{FRONTEND_URL}/?auth_error=apple_pending_setup")


@app.route('/api/account/rename', methods=['POST'])
@require_session
def rename_account():
    """Change your display username. Stats, settings and sessions are keyed by
    user id and social login by auth_email, so a rename is safe. Tables know
    players by name, so it has to wait until you are not seated."""
    new = _text(_body(), 'new_username')
    user = g.user
    if new == user.username:
        return jsonify({"username": new}), 200
    if not USERNAME_RE.match(new):
        return jsonify({"error": "3–20 characters: letters, numbers, spaces, . _ -"}), 400

    with SEAT_LOCK:
        if _rooms_seating(user.username):
            return jsonify({"error": "Leave your table first, then change your name."}), 409
        if _name_taken(new, except_id=user.id):
            return jsonify({"error": "That username is already taken."}), 409
        try:
            user.username = new
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "That username is already taken."}), 409
        for sid, conn in list(CONNECTIONS.items()):
            if conn.user_id == user.id:
                conn.name = new
                for room in list(ACTIVE_ROOMS.values()):
                    with room.lock:
                        if sid in room.members:
                            room.members[sid] = new
    return jsonify({"username": new}), 200


@app.route('/api/me', methods=['GET'])
@require_session
def get_me():
    return jsonify({"username": g.user.username, "balance": g.user.balance}), 200


STAT_COUNTERS = ("hands_won", "hands_lost", "hands_push", "blackjacks",
                 "total_earned", "mistakes_count", "lucky_mistakes_count")


@app.route('/api/me/stats', methods=['GET'])
@require_session
def get_stats():
    stats = PlayerStats.query.filter_by(user_id=g.user.id).first()
    body = {k: getattr(stats, k) or 0 if stats else 0 for k in STAT_COUNTERS}
    body["mistakes_history"] = (stats.mistakes_history if stats else None) or []
    return jsonify(body), 200


@app.route('/api/me/settings', methods=['GET'])
@require_session
def get_settings():
    record = UserSettings.query.filter_by(user_id=g.user.id).first()
    return jsonify(Table._normalize_settings(record.settings if record else {})), 200


@app.route('/api/me/settings', methods=['PUT'])
@require_session
def update_settings():
    next_settings = Table._normalize_settings(_body())
    record = UserSettings.query.filter_by(user_id=g.user.id).first()
    if not record:
        db.session.add(UserSettings(user_id=g.user.id, settings=next_settings))
    else:
        record.settings = next_settings
    db.session.commit()
    return jsonify(next_settings), 200


@app.route('/api/rooms/public', methods=['GET'])
def get_public_rooms():
    """List joinable public rooms (active in the last 3 hours) with live counts."""
    cutoff = datetime.utcnow() - timedelta(hours=3)
    rooms = GameRoom.query.order_by(GameRoom.updated_at.desc()).limit(60).all()
    result = []
    for room in rooms:
        state = room.state or {}
        if not state.get("isPublic"):
            continue
        if room.updated_at and room.updated_at < cutoff:
            continue
        players = state.get("players", [])
        bots = state.get("botNames", []) or []
        seats_taken = sum(1 for s in state.get("seats", []) if s.get("isOccupied"))
        result.append({
            "id": room.id,
            "name": state.get("roomName") or f"Table {room.id}",
            "host": state.get("hostName"),
            "playerCount": len([p for p in players if p.get("name") not in bots]),
            "botCount": len(bots),
            "seatsTaken": seats_taken,
            "theme": (state.get("settings") or {}).get("tableTheme", "green"),
            "decks": (state.get("settings") or {}).get("numDecks", 6),
            "variant": (state.get("settings") or {}).get("variant", "classic"),
            "gameState": state.get("gameState", "betting"),
            "updated_at": room.updated_at.isoformat() if room.updated_at else None,
        })
    return jsonify({"rooms": result}), 200


# =====================================================================
# BOTS — computer players driven entirely through the Table's public
# methods (add_player / execute_action / buy_insurance). The engine's
# rules and math are untouched; bots are just automated seat-holders.
# =====================================================================

BOT_POOL = ['Vegas Vic', 'Lucky Lou', 'Monte', 'Duchess', 'Ace Malone',
            'Ruby Diamond', 'Slick Eddie', 'Countess']
BOT_SEAT_ORDER = [1, 7, 2, 6, 3, 5, 4]  # outer seats first, center kept for humans
BOT_BET_CHOICES = [10, 25, 25, 50, 50, 100]


def _seed_bots(table, count):
    """Seat `count` bots (max 3) on a fresh table and place their first bets."""
    count = max(0, min(3, int(count or 0)))
    if count == 0:
        return
    names = random.sample(BOT_POOL, count)
    free = [n for n in BOT_SEAT_ORDER if not table.seats[n - 1].occupied]
    for name in names:
        if not free:
            break
        seat_num = free.pop(0)
        table.bot_names.append(name)
        table.add_player(name, [seat_num], random.choice(BOT_BET_CHOICES),
                         random.choice([0, 0, 0, 10]), random.choice([0, 0, 0, 10]),
                         current_balance=5000)


def _bot_rebet(table):
    """During betting, refresh every bot's wager (keeps the table lively)."""
    for name in table.bot_names:
        held = [s.number for s in table.seats if s.occupied and s.player.name == name]
        if not held:
            continue
        player = next((p for p in table.get_unique_players() if p.name == name), None)
        bal = player.balance if player else 5000
        if bal < 500:
            table.reload_player_bankroll(name)
            bal = table.RELOAD_TO
        if name in table.ready_players:
            continue  # already re-bet this round
        bet = random.choice([b for b in BOT_BET_CHOICES if b <= bal] or [10])
        table.add_player(name, held, bet,
                         random.choice([0, 0, 0, 10]), random.choice([0, 0, 0, 10]),
                         current_balance=bal)


def _active_seat_is_bot(table):
    if table.game_state != 'playing':
        return False
    if table.current_seat_turn_idx >= len(table.active_seat_numbers):
        return False
    seat = table.seats[table.active_seat_numbers[table.current_seat_turn_idx] - 1]
    return seat.occupied and seat.player.name in table.bot_names


def _bots_act(table):
    """Answer insurance and play out bot turns until a human is up (or over)."""
    guard = 0
    while guard < 80:
        guard += 1
        if table.game_state == 'insurance':
            pending = [n for n in table.active_seat_numbers
                       if str(n) not in table.insurance_responses
                       and table.seats[n - 1].occupied
                       and table.seats[n - 1].player.name in table.bot_names]
            if not pending:
                return  # waiting on human decisions
            for n in pending:
                table.buy_insurance(n, False)  # bots always decline
            continue
        if not _active_seat_is_bot(table):
            return
        seat = table.seats[table.active_seat_numbers[table.current_seat_turn_idx] - 1]
        hand = seat.hands[table.current_hand_idx]
        action = table._recommended_action(seat, hand, table.dealer_hand.cards[0])
        table.execute_action(seat.player.name, action)


def _run_bots(table):
    """Advance all bot behavior appropriate to the current phase."""
    if not getattr(table, 'bot_names', None):
        return
    if table.game_state == 'betting':
        _bot_rebet(table)
    else:
        _bots_act(table)


# =====================================================================
# WEBSOCKET: CONNECTIONS
# =====================================================================

class Connection:
    def __init__(self, user):
        self.user_id = user.id
        self.name = user.username


CONNECTIONS = {}    # socket id -> Connection


@socketio.on('connect')
def on_connect(auth=None):
    user = _user_from_token(auth.get('token')) if isinstance(auth, dict) else None
    if user is None:
        raise ConnectionRefusedError('auth')
    CONNECTIONS[request.sid] = Connection(user)
    _start_ticker()


@socketio.on('disconnect')
def on_disconnect(*_reason):
    CONNECTIONS.pop(request.sid, None)
    for room in list(ACTIVE_ROOMS.values()):
        with room.lock:
            if request.sid in room.members:
                room.disconnect(request.sid, time.monotonic())
                _sync(room)


def _user_event(event):
    """A socket event from a signed-in user: handler(me, data)."""
    def wrap(fn):
        @wraps(fn)
        def handler(data=None):
            me = CONNECTIONS.get(request.sid)
            if me is None or not isinstance(data, dict):
                return
            if not event_limit.allow(request.sid):
                emit('error', {"message": "Too fast. Give it a second."})
                return
            fn(me, data)
        socketio.on_event(event, handler)
        return handler
    return wrap


def _room_code(data):
    code = data.get('room')
    return code.upper().strip() if isinstance(code, str) else ''


def _room_event(event, seated=False):
    """An event for a room the caller has joined: handler(me, room, data), run
    under the room's lock, after which everyone gets the new state."""
    def wrap(fn):
        @_user_event(event)
        def handler(me, data):
            room = ACTIVE_ROOMS.get(_room_code(data))
            if room is None:
                emit('room_gone', {"room": _room_code(data)})
                return
            with room.lock:
                if request.sid not in room.members:
                    emit('error', {"message": "You are not at that table."})
                    return
                if seated and me.name not in room.seated_humans():
                    emit('error', {"message": "Take a seat first."})
                    return
                fn(me, room, data)
                _sync(room)
        return handler
    return wrap


# =====================================================================
# WEBSOCKET: ROOM MANAGEMENT
# =====================================================================

def _sync(room):
    """After any change: let the table run on, then send everyone their view."""
    now = time.monotonic()
    room.advance(now)
    room.dirty = True
    _broadcast(room, now)


def _broadcast(room, now):
    if not room.members:
        return
    state = room.table.to_json()
    views = {name: room.view(name, now, state) for name in set(room.members.values())}
    for sid, name in list(room.members.items()):
        socketio.emit('state_update', views[name], to=sid)


def _send_profile(name, balance):
    """Tell every connection of this user their new balance."""
    for sid, conn in list(CONNECTIONS.items()):
        if conn.name == name:
            socketio.emit('profile', {"username": name, "balance": balance}, to=sid)


def _rooms_seating(name):
    return [r for r in list(ACTIVE_ROOMS.values()) if name in r.seated_humans()]


def _new_room(code, table):
    return Room(code, table, time.monotonic(), run_bots=_run_bots,
                on_round_over=_flush_round_to_db)


def _enter(room, me):
    room.join(request.sid, me.name)
    if request.sid not in CONNECTIONS:          # hung up while joining
        room.disconnect(request.sid, time.monotonic())


def _open_room(code):
    """The live room, rebuilt from the database after a restart if needed."""
    if code in ACTIVE_ROOMS:
        return ACTIVE_ROOMS[code]
    record = db.session.get(GameRoom, code) if code else None
    if record is None:
        return None
    with SEAT_LOCK:
        if code not in ACTIVE_ROOMS:
            table = restore_table(record.state)
            _make_restored_table_safe(table)
            ACTIVE_ROOMS[code] = _new_room(code, table)
        return ACTIVE_ROOMS[code]


def _make_restored_table_safe(table):
    """A saved table holds the balances of the moment it was saved. Accounts
    are only debited when a round ends, so an interrupted round may carry on
    only if every player's account is still where the round started.
    Otherwise it is void, which leaves the bets where they were."""
    humans = [p.name for p in table.get_unique_players() if p.name not in table.bot_names]
    if table.game_state in ("insurance", "playing"):
        balances = {u.username: u.balance
                    for u in User.query.filter(User.username.in_(humans)).all()}
        if all(n in balances and balances[n] == table.opening_balances.get(n)
               and not _rooms_seating(n) for n in humans):
            return
        table.log("The server restarted: that round is void and bets are returned.")
    if table.game_state != "betting":
        table.game_state = "game_over"
        table.player_stats = {}
        table.round_mistakes = []
        table.reset_round()
    for name in humans:
        table.leave_player(name)


@_user_event('create_room')
def on_create_room(me, data):
    if not new_room_limit.allow(me.user_id):
        emit('error', {"message": "Too many new tables. Try again in a minute."})
        return
    overrides = data.get('settings')
    overrides = overrides if isinstance(overrides, dict) else {}
    record = UserSettings.query.filter_by(user_id=me.user_id).first()
    # Saved account settings are the base; the create screen overrides them.
    settings = {**((record.settings if record else None) or {}), **overrides}
    is_solo = bool(data.get('solo', False))

    table = make_table(settings, is_public=bool(data.get('is_public', False)),
                  is_solo=is_solo, host_name=me.name,
                  room_name=_text(data, 'room_name')[:40] or None)
    if not is_solo:
        bots = data.get('bots')
        _seed_bots(table, bots if isinstance(bots, int) else 0)

    code = generate_room_code()
    db.session.add(GameRoom(id=code, state=table.to_snapshot()))
    db.session.commit()
    room = _new_room(code, table)
    with room.lock:
        ACTIVE_ROOMS[code] = room
        _enter(room, me)
        emit('room_created', {"room": code, "state": room.view(me.name, time.monotonic())})


@_user_event('join_room')
def on_join_room(me, data):
    code = _room_code(data)
    while True:
        room = _open_room(code)
        if room is None:
            if data.get('rejoin'):
                emit('room_gone', {"room": code})
            else:
                emit('error', {"message": f"Room {code[:6]} not found."})
            return
        with room.lock:
            if ACTIVE_ROOMS.get(code) is not room:
                continue                # dropped as idle just now: open it again
            _enter(room, me)
            room.advance(time.monotonic())
            emit('room_joined', {"room": code, "state": room.view(me.name, time.monotonic())})
            _sync(room)
            return


@_room_event('leave_room')
def on_leave_room(me, room, data):
    """Walk away. Hands still in play stand; the seats go when the round ends."""
    room.leave(me.name)
    room.disconnect(request.sid, time.monotonic())


# =====================================================================
# WEBSOCKET: GAME ACTIONS
# =====================================================================

@_user_event('sit_player')
def on_sit_player(me, data):
    with SEAT_LOCK:
        room = ACTIVE_ROOMS.get(_room_code(data))
        if room is None:
            emit('room_gone', {"room": _room_code(data)})
            return
        # One table at a time: two tables would each keep their own balance.
        for other in _rooms_seating(me.name):
            if other is room:
                continue
            with other.lock:
                other.leave(me.name)
                _sync(other)
                if me.name in other.seated_humans():
                    emit('error', {"message": "Your last hand at another table is still "
                                              "being played. Try again in a moment."})
                    return
        with room.lock:
            if request.sid not in room.members:
                emit('error', {"message": "You are not at that table."})
                return
            table = room.table
            if me.name in table.bot_names:
                emit('error', {"message": "A bot here has your name. Change yours to sit down."})
                return
            if table.game_state != 'betting':
                emit('error', {"message": "Wait for this round to finish."})
                return
            seats = data.get('seats')
            user = db.session.get(User, me.user_id)
            before = len(table.logs)
            table.add_player(me.name, seats if isinstance(seats, list) else [],
                             data.get('main_bet'), data.get('pp_bet', 0), data.get('t3_bet', 0),
                             current_balance=user.balance)
            room.away.pop(me.name, None)
            if me.name not in table.ready_players and len(table.logs) > before:
                emit('error', {"message": table.logs[-1]})
            _sync(room)


@_room_event('leave_table')
def on_leave_table(me, room, data):
    """Give up your seats but stay in the room (used to change a bet)."""
    room.table.leave_player(me.name)


@_room_event('execute_deal', seated=True)
def on_execute_deal(me, room, data):
    cut = data.get('cut')
    try:
        cut = float(cut) if cut is not None else None
    except (TypeError, ValueError):
        cut = None
    if cut is not None and not 0 <= cut <= 1:    # also rejects NaN
        cut = None
    room.table.deal_initial(cut_fraction=cut)


@_room_event('submit_action', seated=True)
def on_submit_action(me, room, data):
    room.table.execute_action(me.name, data.get('action'))


@_room_event('buy_insurance', seated=True)
def on_buy_insurance(me, room, data):
    try:
        number = int(data.get('seat_number'))
    except (TypeError, ValueError):
        return
    held = {s.number for s in room.table.seats if s.occupied and s.player.name == me.name}
    if number in held:
        room.table.buy_insurance(number, data.get('wants_insurance') is True)


@_room_event('clear_round', seated=True)
def on_clear_round(me, room, data):
    room.table.reset_round()


@_user_event('reload_bankroll')
def on_reload_bankroll(me, data):
    """Free chips back up to RELOAD_TO, between rounds, seated or not."""
    with SEAT_LOCK:
        for room in _rooms_seating(me.name):
            with room.lock:
                if room.table.game_state != 'betting':
                    emit('error', {"message": "Finish the round first."})
                    return
                room.table.reload_player_bankroll(me.name)
                _sync(room)
        user = db.session.get(User, me.user_id)
        if user.balance < Table.RELOAD_TO:
            user.balance = Table.RELOAD_TO
            db.session.commit()
        _send_profile(me.name, user.balance)


# =====================================================================
# THE CLOCK: one background thread runs turn timers, seats left behind,
# saving, and dropping empty rooms from memory.
# =====================================================================

TICK_SECONDS = 0.5
SAVE_SECONDS = 1.0
_ticker_started = threading.Event()


def _start_ticker():
    if not _ticker_started.is_set():
        _ticker_started.set()
        socketio.start_background_task(_ticker)


def _ticker():
    while True:
        socketio.sleep(TICK_SECONDS)
        with app.app_context():
            for room in list(ACTIVE_ROOMS.values()):
                try:
                    _tick(room, time.monotonic())
                except Exception as e:          # one bad room must not stop the rest
                    print(f"Room {room.code} tick error: {e!r}")


def _tick(room, now):
    snapshot = None
    with room.lock:
        if room.advance(now):
            _broadcast(room, now)
        if room.dirty and now - room.saved_at >= SAVE_SECONDS:
            snapshot = room.table.to_snapshot()
            room.dirty, room.saved_at = False, now
        elif not room.dirty and room.is_idle(now):
            ACTIVE_ROOMS.pop(room.code, None)
    if snapshot is not None and not _save(room.code, snapshot):
        room.dirty = True                        # try again next time


def _save(code, snapshot):
    """Store a room (incl. the private shoe block). Runs outside the room lock,
    so a slow database never holds up play."""
    try:
        record = db.session.get(GameRoom, code)
        if record:
            record.state = snapshot
            db.session.commit()
        return True
    except Exception as e:
        db.session.rollback()
        print(f"State persist error: {e}")
        return False


def _flush_round_to_db(room):
    """Write balances and stats once a round is over."""
    table = room.table
    updated = []
    try:
        for player in table.get_unique_players():
            if player.name in table.bot_names:
                continue
            user = User.query.filter_by(username=player.name).first()
            if not user:
                continue
            user.balance = player.balance
            updated.append((player.name, player.balance))

            stats = PlayerStats.query.filter_by(user_id=user.id).first()
            ps = table.player_stats.get(player.name)
            if stats and ps:
                for key in STAT_COUNTERS:
                    setattr(stats, key, (getattr(stats, key) or 0) + ps.get(key, 0))
                if ps.get("mistakes_history"):
                    stats.mistakes_history = list(stats.mistakes_history or []) + ps["mistakes_history"]
        db.session.commit()
        table.player_stats.clear()
        # round_mistakes is kept: the review reads it from the game_over state.
    except Exception as e:
        db.session.rollback()
        print(f"DB flush error: {e}")
        return
    for name, balance in updated:
        _send_profile(name, balance)


if __name__ == '__main__':
    # Local development server. The debugger lets anyone who can reach the
    # port run code, so it is opt-in.
    socketio.run(app, debug=os.environ.get('FLASK_DEBUG') == '1', port=5000,
                 allow_unsafe_werkzeug=True)
