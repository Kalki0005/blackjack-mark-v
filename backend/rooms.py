"""
Live rooms: who is connected, whose clock is running, and what each may see.

A Room wraps one Table. Everything that touches the table holds `room.lock`.
No Flask or database code here, and `now` is always passed in, so the clock
rules can be tested without waiting.
"""

import threading

TURN_SECONDS = 30       # what the player sees
LATENCY_GRACE = 1.5     # extra time before the server acts, for slow networks
AWAY_GRACE = 20         # how long a dropped player keeps their seat and turn
IDLE_ROOM_SECONDS = 600  # empty rooms are dropped from memory after this

LEFT = float("-inf")    # "away since forever": the player chose to leave


class Room:
    def __init__(self, code, table, now, run_bots=None, on_round_over=None):
        self.code = code
        self.table = table
        self.lock = threading.RLock()
        self.members = {}        # connection id -> username
        self.dirty = True        # needs saving
        self.saved_at = LEFT
        self.empty_since = now
        self._run_bots = run_bots or (lambda table: None)
        self._on_round_over = on_round_over or (lambda room: None)
        self._settled = table.game_state == "game_over"
        self._turn_key = None
        self._deadline = None
        # A room rebuilt after a restart has seats but no connections yet.
        self.away = {name: now for name in self.seated_humans()}

    # -- people ------------------------------------------------------

    def seated_humans(self):
        return [p.name for p in self.table.get_unique_players()
                if p.name not in self.table.bot_names]

    def join(self, sid, name):
        self.members[sid] = name
        self.away.pop(name, None)

    def disconnect(self, sid, now):
        """A connection dropped. The seat is kept for AWAY_GRACE seconds."""
        name = self.members.pop(sid, None)
        if name and name not in self.members.values() and name in self.seated_humans():
            self.away.setdefault(name, now)
        if not self.members:
            self.empty_since = now

    def leave(self, name):
        """The player gives up their seats: any hands in play stand at once,
        and the seats are freed as soon as the round is over."""
        if name in self.seated_humans():
            self.away[name] = LEFT

    def _gone(self, name, now):
        return name in self.away and now - self.away[name] >= AWAY_GRACE

    # -- the clock ---------------------------------------------------

    def _current_turn(self):
        t = self.table
        if t.game_state == "insurance":
            return ("insurance",)
        if t.game_state == "playing" and t.current_seat_turn_idx < len(t.active_seat_numbers):
            seat = t.seats[t.active_seat_numbers[t.current_seat_turn_idx] - 1]
            hand = seat.hands[t.current_hand_idx]
            return ("playing", seat.number, t.current_hand_idx, len(seat.hands), len(hand.cards))
        return None

    def _arm(self, now):
        key = self._current_turn()
        if key != self._turn_key:
            self._turn_key = key
            self._deadline = now + TURN_SECONDS + LATENCY_GRACE if key else None

    def seconds_left(self, now):
        if self._deadline is None:
            return None
        return round(max(0.0, self._deadline - LATENCY_GRACE - now), 1)

    def advance(self, now):
        """Do everything the table can do without waiting for a person.
        Returns True if anything changed."""
        changed = False
        for _ in range(300):                      # far above any real round
            before = (self.table.game_state, self._current_turn())
            self._run_bots(self.table)
            if (self.table.game_state, self._current_turn()) != before:
                changed = True
            self._arm(now)
            if not self._step(now):
                break
            changed = True
        self._arm(now)
        self.dirty = self.dirty or changed
        return changed

    def _step(self, now):
        t = self.table
        expired = self._deadline is not None and now >= self._deadline

        if t.game_state != "game_over":
            self._settled = False

        if t.game_state == "betting":
            gone = [n for n in self.seated_humans() if self._gone(n, now)]
            for name in gone:
                t.leave_player(name)
                self.away.pop(name, None)
            return bool(gone)

        if t.game_state == "insurance":
            for num in t.active_seat_numbers:
                if str(num) in t.insurance_responses:
                    continue
                if expired or self._gone(t.seats[num - 1].player.name, now):
                    t.buy_insurance(num, False)
                    return True
            return False

        if t.game_state == "playing":
            seat = t.seats[t.active_seat_numbers[t.current_seat_turn_idx] - 1]
            if expired or self._gone(seat.player.name, now):
                # Running out of time is not a strategy choice: do not grade it.
                t.execute_action(seat.player.name, t.default_action(), grade=False)
                return True
            return False

        if t.game_state == "game_over":
            if not self._settled:
                self._settled = True
                self._on_round_over(self)
                return True
            humans = self.seated_humans()
            if all(self._gone(n, now) for n in humans):
                t.reset_round()
                return True
        return False

    # -- what each player may see --------------------------------------

    def view(self, name, now, state=None):
        view = self.table.view_for(name, state)
        view["turnSecondsLeft"] = self.seconds_left(now)
        view["awayPlayers"] = [n for n in self.away if n not in self.members.values()]
        return view

    def is_idle(self, now):
        return (not self.members and self.table.game_state == "betting"
                and not self.seated_humans() and now - self.empty_since >= IDLE_ROOM_SECONDS)
