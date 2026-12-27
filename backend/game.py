import random
from strategy import recommend, play_values, bust_chance, rules_from_settings
from sidebets import check_perfect_pairs, check_21_plus_3

# =====================================================================
# --- CORE ENGINE CLASSES ---
# =====================================================================

class Card:
    def __init__(self, rank, suit):
        self.rank = rank
        self.suit = suit

    def value(self):
        if self.rank in ['J', 'Q', 'K']:
            return 10
        elif self.rank == 'A':
            return 11
        else:
            return int(self.rank)

    def __repr__(self):
        return f"{self.rank}{self.suit}"


SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']


def hi_lo(card):
    """Hi-Lo count tag for one card."""
    if card.rank in ('2', '3', '4', '5', '6'):
        return 1
    if card.rank in ('10', 'J', 'Q', 'K', 'A'):
        return -1
    return 0


class Shoe:
    # Penetration = share of the shoe dealt before the cut card comes out.
    # A fraction (not a fixed card count) so it scales with any deck count
    # (REVIEW E5/E6, QA B1). Jittered slightly, like a dealer placing the cut.
    PENETRATION = 0.75
    PENETRATION_JITTER = 0.03

    def __init__(self, num_decks=6, ranks=RANKS):
        self.num_decks = num_decks
        self.ranks = ranks
        self.cards = []
        self.cut_card_position = 0   # cards REMAINING when the cut card is reached
        self.reshuffle_needed = False
        self.build()

    def _full_deck(self):
        return [Card(rank, suit) for _ in range(self.num_decks)
                for suit in SUITS for rank in self.ranks]

    def _place_cut_card(self):
        pen = self.PENETRATION + random.uniform(-self.PENETRATION_JITTER,
                                                self.PENETRATION_JITTER)
        # Always at least one card behind the cut card, so the flag can fire.
        self.cut_card_position = max(1, len(self.cards) - int(len(self.cards) * pen))

    def build(self, cut_fraction=None):
        self.cards = self._full_deck()
        random.shuffle(self.cards)
        # Player cut: rotate the shuffled shoe at the chosen point. Purely a
        # rotation of an already-uniform shuffle — game math is unaffected.
        if cut_fraction is not None:
            k = int(len(self.cards) * min(max(float(cut_fraction), 0.05), 0.95))
            self.cards = self.cards[k:] + self.cards[:k]
        self._place_cut_card()
        self.reshuffle_needed = False

    def rebuild_without(self, in_play):
        """Emergency mid-round reshuffle: shuffle every card that is NOT on
        the table (i.e. the discards plus what was left). Never duplicates a
        card that is in play. The cut card is placed as usual."""
        remaining = {}
        for c in in_play:
            remaining[(c.rank, c.suit)] = remaining.get((c.rank, c.suit), 0) + 1
        cards = []
        for c in self._full_deck():
            key = (c.rank, c.suit)
            if remaining.get(key):
                remaining[key] -= 1
            else:
                cards.append(c)
        random.shuffle(cards)
        self.cards = cards
        self._place_cut_card()
        self.reshuffle_needed = False

    def deal(self):
        if not self.cards:
            # Table.deal_card handles exhaustion honestly; this is a last
            # resort for callers using a bare Shoe.
            self.build()
        card = self.cards.pop(0)
        if len(self.cards) <= self.cut_card_position and not self.reshuffle_needed:
            self.reshuffle_needed = True
        return card

    def reshuffle_if_needed(self, cut_fraction=None):
        if self.reshuffle_needed:
            self.build(cut_fraction)

    def to_dict(self):
        return {
            "numDecks": self.num_decks,
            "cards": [str(c) for c in self.cards],
            "cutCardPosition": self.cut_card_position,
            "reshuffleNeeded": self.reshuffle_needed,
        }

    @classmethod
    def from_dict(cls, data, ranks=RANKS):
        shoe = cls.__new__(cls)
        shoe.ranks = ranks
        shoe.num_decks = int(data.get("numDecks", 6))
        shoe.cards = [Card(s[:-1], s[-1]) for s in data.get("cards", []) if s]
        shoe.cut_card_position = int(data.get("cutCardPosition", 0))
        shoe.reshuffle_needed = bool(data.get("reshuffleNeeded", False))
        return shoe


class Hand:
    SAVED = ()                   # extra fields a variant adds to the JSON and snapshots

    def __init__(self, bet=0):
        self.cards = []
        self.bet = bet           # the player's own chips on this hand
        self.free = 0            # chips the house has put on it (Free Bet)
        self.from_split = False
        self.from_split_aces = False
        # Filled in at resolution so the table chips can show the result.
        self.outcome = None      # "win" | "loss" | "push" | "blackjack" | None
        self.payout = 0          # total chips returned to the player for this hand
        self.note = None         # short label for an unusual result ("5-card 21 pays 3:2")
        self.doubled = False
        self.surrendered = False
        self.start = 0           # which of the seat's dealt hands it comes from

    def add(self, card):
        self.cards.append(card)

    def total(self):
        total = 0
        aces = 0
        for card in self.cards:
            total += card.value()
            if card.rank == 'A':
                aces += 1
        while total > 21 and aces > 0:
            total -= 10
            aces -= 1
        return total

    def is_bust(self):
        return self.total() > 21

    def is_blackjack(self):
        return len(self.cards) == 2 and self.total() == 21 and not self.from_split

    def can_split(self):
        if len(self.cards) != 2:
            return False
        if self.from_split_aces:
            return False
        return self.cards[0].value() == self.cards[1].value()

    def is_ace_split(self):
        return (len(self.cards) == 2 and
                self.cards[0].rank == 'A' and
                self.cards[1].rank == 'A')

    def __repr__(self):
        return f"{self.cards} Total: {self.total()}"


class Player:
    def __init__(self, name, balance=5000):
        self.name = name
        self.balance = balance

    def can_afford(self, amount):
        return self.balance >= amount

    def deduct(self, amount):
        self.balance -= int(amount)

    def add(self, amount):
        self.balance += int(amount)

    def __repr__(self):
        return f"{self.name} (Balance: {self.balance})"


class Seat:
    def __init__(self, number):
        self.number = number
        self.player = None
        self.bet = 0
        self.hands = []
        self.occupied = False
        self.perfect_pairs_amount = 0
        self.twentyone_plus_3_amount = 0
        self.insurance_bet = 0
        self.sidebet_results = {"pp": None, "t3": None}

    def occupy(self, player):
        self.player = player
        self.occupied = True

    def vacate(self):
        self.player = None
        self.bet = 0
        self.hands = []
        self.occupied = False
        self.perfect_pairs_amount = 0
        self.twentyone_plus_3_amount = 0
        self.insurance_bet = 0
        self.sidebet_results = {"pp": None, "t3": None}


# =====================================================================
# --- TABLE: THE GAME ENGINE ---
# =====================================================================

class Table:
    """The classic game. Variants subclass it (pontoon.py)."""
    RANKS = RANKS              # ranks in the shoe
    HAND = Hand
    STARTING_HANDS = 1         # per seat, each with the seat's full bet
    MAX_HANDS = 4              # per seat, after splitting
    DEALER_STARTS_WITH = 2     # cards the dealer takes in the deal
    DEALER_FACE_UP = 1         # how many of those everyone can see
    SPLIT_ACES_ONE_CARD = True
    NATURAL = "Blackjack"
    STANDS_ON, DOUBLES = "stands on", "doubles"        # words for the log

    def __init__(self, settings=None, is_public=False, host_name=None, room_name=None, is_solo=False):
        self.settings = self._normalize_settings(settings)
        self.is_public = bool(is_public)
        self.is_solo = bool(is_solo)   # solo "Play" table — no seat cap
        self.host_name = host_name
        self.room_name = room_name
        self.shoe = Shoe(self.settings["numDecks"], self.RANKS)
        self.dealer_hand = self.HAND()
        self.seats = [Seat(i + 1) for i in range(7)]  # 7 seats (classic layout)
        self.active_seat_numbers = []
        self.current_seat_turn_idx = 0
        self.current_hand_idx = 0
        self.insurance_responses = {}
        self.ready_players = []
        self.logs = []
        self.game_state = "betting"
        self.running_count = self._fresh_count()
        self.player_stats = {}
        self.round_mistakes = []
        self.opening_balances = {}  # balances just before this round's bets
        self.bot_names = []  # names of computer players seated at this table

    @staticmethod
    def _normalize_settings(settings=None):
        settings = settings if isinstance(settings, dict) else {}

        def one_of(key, default, *others):
            value = settings.get(key, default)
            return value if value in (default,) + others else default

        try:
            decks = int(settings.get("numDecks", 6) or 6)
        except (TypeError, ValueError):
            decks = 6
        return {
            "variant": one_of("variant", "classic", "pontoon", "spanish21", "british", "freebet", "switch"),
            "numDecks": max(1, min(8, decks)),
            "dealerHitsSoft17": bool(settings.get("dealerHitsSoft17", False)),
            "peekOnTen": bool(settings.get("peekOnTen", False)),
            "countVisibility": one_of("countVisibility", "always", "hover", "hidden"),
            "showStrategyHints": bool(settings.get("showStrategyHints", True)),
            "showBustProb": bool(settings.get("showBustProb", True)),
            "showWinProb": bool(settings.get("showWinProb", True)),
            "dealSpeed": one_of("dealSpeed", "normal", "slow", "fast"),
            "audioEnabled": bool(settings.get("audioEnabled", False)),
            "tableTheme": one_of("tableTheme", "green", "blue"),
        }

    def log(self, message):
        self.logs.append(message)
        if len(self.logs) > 20:
            self.logs.pop(0)

    def init_player_stats(self, player_name):
        if player_name not in self.player_stats:
            self.player_stats[player_name] = {
                "hands_won": 0,
                "hands_lost": 0,
                "hands_push": 0,
                "blackjacks": 0,
                "total_earned": 0,
                "mistakes_count": 0,
                "lucky_mistakes_count": 0,
                "mistakes_history": []
            }

    def _cards_in_play(self):
        cards = list(self.dealer_hand.cards)
        for seat in self.seats:
            for h in seat.hands:
                cards.extend(h.cards)
        return cards

    def _fresh_count(self):
        """Where Hi-Lo must start so that it ends at 0 when the shoe is empty:
        0 for a full deck, minus 4 per deck without the 10s."""
        return -sum(hi_lo(c) for c in self.shoe.cards)

    def deal_card(self):
        if not self.shoe.cards:
            # Shoe ran dry mid-round (possible only on a very full 1-deck
            # table). Shuffle the discards — never the cards on the table — and
            # restart the count from what is visible in play.
            in_play = self._cards_in_play()
            self.shoe.rebuild_without(in_play)
            self.running_count = self._fresh_count()
            self.log("Shoe exhausted — discards reshuffled.")
        card = self.shoe.deal()
        self.running_count += hi_lo(card)
        return card

    # Cards held back for the next round: deal a fresh shoe instead of
    # starting a round that would likely run the shoe dry.
    CARDS_RESERVED_PER_HAND = 4

    def _cards_reserve(self, seat_count):
        return (seat_count + 1) * self.CARDS_RESERVED_PER_HAND

    def _flag_reshuffle_if_short(self, seat_count):
        if len(self.shoe.cards) < self._cards_reserve(seat_count):
            self.shoe.reshuffle_needed = True

    def get_unique_players(self):
        seen = []
        for seat in self.seats:
            if seat.occupied and seat.player not in seen:
                seen.append(seat.player)
        return seen

    # ----------------------------------------------------------------
    # BETTING PHASE
    # ----------------------------------------------------------------

    MAX_SEATS_PER_PLAYER = 3

    def add_player(self, player_name, seat_numbers, main_bet, pp_bet, t3_bet, current_balance=5000):
        if self.game_state != "betting":
            return

        # Input validation (REVIEW E1/E7): bets and seats come straight from the
        # client. A negative side bet used to be deducted as a negative cost,
        # minting chips; out-of-range seats wrapped (seat 0 -> seat 7) or crashed.
        try:
            main_bet, pp_bet, t3_bet = int(main_bet), int(pp_bet), int(t3_bet)
            seat_numbers = [int(n) for n in seat_numbers]
        except (TypeError, ValueError):
            self.log("Invalid bet or seat.")
            return
        if main_bet <= 0 or pp_bet < 0 or t3_bet < 0:
            self.log("Bets must be positive.")
            return
        if not seat_numbers or len(set(seat_numbers)) != len(seat_numbers) or \
                any(not 1 <= n <= len(self.seats) for n in seat_numbers):
            self.log("Invalid seat selection.")
            return

        # Cap applies to multiplayer rooms only — solo play is uncapped.
        if not self.is_solo:
            already_held = {s.number for s in self.seats
                            if s.occupied and s.player.name == player_name}
            if len(already_held | set(seat_numbers)) > self.MAX_SEATS_PER_PLAYER:
                self.log(f"Max {self.MAX_SEATS_PER_PLAYER} seats per player.")
                return

        pp_bet = min(pp_bet, main_bet)
        t3_bet = min(t3_bet, main_bet)

        num_seats = len(seat_numbers)
        total_commitment = (main_bet * self.STARTING_HANDS + pp_bet + t3_bet) * num_seats

        existing = next((p for p in self.get_unique_players() if p.name == player_name), None)
        player = existing if existing else Player(player_name, current_balance)

        # Sync balance from DB if player reconnects
        if existing:
            existing.balance = current_balance

        if not player.can_afford(total_commitment):
            self.log(f"Insufficient funds. Need ${total_commitment}, have ${player.balance}.")
            return

        for num in seat_numbers:
            seat = self.seats[num - 1]
            if seat.occupied and seat.player.name != player_name:
                self.log(f"Seat {num} is already taken.")
                return

        for num in seat_numbers:
            seat = self.seats[num - 1]
            seat.occupy(player)
            seat.bet = main_bet
            seat.perfect_pairs_amount = pp_bet
            seat.twentyone_plus_3_amount = t3_bet

        if player.name not in self.ready_players:
            self.ready_players.append(player.name)
        self.log(f"{player.name} locked bets on seats {seat_numbers}.")

    def leave_player(self, player_name):
        if self.game_state != "betting":
            return
        player_seats = [s for s in self.seats if s.occupied and s.player.name == player_name]
        for seat in player_seats:
            seat.vacate()
        if player_name in self.ready_players:
            self.ready_players.remove(player_name)
        self.log(f"{player_name} left the table.")

    RELOAD_TO = 5000

    def reload_player_bankroll(self, player_name):
        """Top a player back up to the reload amount. Only ever raises the
        balance — reloading while already above the threshold does nothing."""
        player = next((p for p in self.get_unique_players() if p.name == player_name), None)
        if player and player.balance < self.RELOAD_TO:
            player.balance = self.RELOAD_TO
            self.log(f"{player_name} topped up to ${self.RELOAD_TO:,}.")
            return True
        return False

    # ----------------------------------------------------------------
    # DEAL PHASE
    # ----------------------------------------------------------------

    def deal_initial(self, cut_fraction=None):
        if self.game_state != "betting":
            return

        unique_players = self.get_unique_players()
        if not unique_players:
            self.log("No players at the table.")
            return

        self.logs.clear()
        self.active_seat_numbers = [s.number for s in self.seats if s.occupied and s.bet > 0]
        self.active_seat_numbers.sort()

        if not self.active_seat_numbers:
            self.log("No active bets to deal.")
            return

        opening = {p.name: p.balance for p in unique_players}
        if not self._collect_round_bets():
            return
        self.opening_balances = opening

        self._flag_reshuffle_if_short(len(self.active_seat_numbers))
        if self.shoe.reshuffle_needed:
            self.shoe.reshuffle_if_needed(cut_fraction)
            self.running_count = self._fresh_count()
            self.log("Shoe reshuffled." + (" Player cut the deck." if cut_fraction is not None else ""))

        self.dealer_hand = self.HAND()
        self.insurance_responses = {}
        self.round_mistakes = []
        self.player_stats.clear()

        for num in self.active_seat_numbers:
            self.seats[num - 1].hands = [self.HAND(bet=self.seats[num - 1].bet)
                                         for _ in range(self.STARTING_HANDS)]
            for i, hand in enumerate(self.seats[num - 1].hands):
                hand.start = i
            self.seats[num - 1].insurance_bet = 0
            self.seats[num - 1].sidebet_results = {"pp": None, "t3": None}
            self.init_player_stats(self.seats[num - 1].player.name)

        for i in range(2):
            for num in self.active_seat_numbers:
                for hand in self.seats[num - 1].hands:
                    hand.add(self.deal_card())
            if i < self.DEALER_STARTS_WITH:
                self.dealer_hand.add(self.deal_card())

        self.log("Cards dealt.")
        self.resolve_sidebets()
        self._open_play()

    def _open_play(self):
        """After the deal: insurance, the dealer's check, or straight to play."""
        if self.dealer_hand.cards[0].rank == 'A':
            self._open_insurance()
        elif self._dealer_blackjack_on_peek():
            self.log("Dealer checks the hole card — blackjack!")
            self.game_state = "game_over"
            self.resolve_game()
        else:
            self.check_initial_blackjacks()

    def _open_insurance(self):
        self.game_state = "insurance"
        self.log("Dealer shows Ace — insurance is open.")

    def _collect_round_bets(self):
        """Deduct main + side bets for every active seat before each deal."""
        affordable = []
        for num in self.active_seat_numbers:
            seat = self.seats[num - 1]
            cost = seat.bet * self.STARTING_HANDS + seat.perfect_pairs_amount + seat.twentyone_plus_3_amount
            if seat.player.can_afford(cost):
                seat.player.deduct(cost)
                affordable.append(num)
            else:
                self.log(f"S{num} — {seat.player.name} can't cover ${cost}. Seat vacated.")
                seat.vacate()

        self.active_seat_numbers = affordable
        if not self.active_seat_numbers:
            self.log("No seats could cover their bets.")
            return False
        return True

    def _dealer_blackjack_on_peek(self):
        """True when the dealer checks under a ten and has blackjack. Only with
        the peekOnTen rule on; by default this table does not peek on a 10."""
        return (self.settings.get("peekOnTen", False)
                and self.dealer_hand.cards[0].value() == 10
                and self.dealer_hand.is_blackjack())

    def resolve_sidebets(self):
        """Side bets resolve the instant cards are dealt (Stake behaviour).

        The result is written into seat.sidebet_results so the chip on the
        table communicates the outcome directly: a winning side bet shows the
        total returned (stake + winnings), a losing side bet is set to 0 so its
        chip disappears.
        """
        for num in self.active_seat_numbers:
            seat = self.seats[num - 1]
            hand = seat.hands[0]
            upcard = self.dealer_hand.cards[0]

            if seat.perfect_pairs_amount > 0:
                pair_type = check_perfect_pairs(hand)
                if pair_type:
                    payouts = {'perfect': 25, 'colored': 12, 'mixed': 6}
                    gain = seat.perfect_pairs_amount * payouts[pair_type]
                    total_return = gain + seat.perfect_pairs_amount
                    seat.player.add(total_return)
                    seat.sidebet_results["pp"] = total_return
                    self.log(f"S{seat.number} {pair_type.capitalize()} Pair! +${gain}")
                else:
                    seat.sidebet_results["pp"] = 0
                    self.log(f"S{seat.number} No pair — PP lost.")

            if seat.twentyone_plus_3_amount > 0:
                result = check_21_plus_3(hand, upcard)
                if result:
                    payouts = {'suited_trips': 100, 'straight_flush': 40,
                               'three_of_a_kind': 30, 'straight': 10, 'flush': 5}
                    gain = seat.twentyone_plus_3_amount * payouts[result]
                    total_return = gain + seat.twentyone_plus_3_amount
                    seat.player.add(total_return)
                    seat.sidebet_results["t3"] = total_return
                    self.log(f"S{seat.number} {result.replace('_',' ').title()}! +${gain}")
                else:
                    seat.sidebet_results["t3"] = 0
                    self.log(f"S{seat.number} No 21+3 — sidebet lost.")

    # ----------------------------------------------------------------
    # INSURANCE PHASE
    # ----------------------------------------------------------------

    def _insurance_cost(self, seat):
        return seat.bet * self.STARTING_HANDS // 2

    def buy_insurance(self, seat_number, wants_insurance):
        if self.game_state != "insurance":
            return
        # Exactly one decision per seat that is in this round (REVIEW E2/E3):
        # a repeat call used to deduct again, and an answer for a seat not in
        # the round could close the phase before real players decided.
        try:
            seat_number = int(seat_number)
        except (TypeError, ValueError):
            return
        if seat_number not in self.active_seat_numbers:
            self.log(f"S{seat_number} is not in this round.")
            return
        if str(seat_number) in self.insurance_responses:
            return
        seat = self.seats[seat_number - 1]
        wants_insurance = bool(wants_insurance)
        if wants_insurance:
            cost = self._insurance_cost(seat)
            if seat.player.can_afford(cost):
                seat.player.deduct(cost)
                seat.insurance_bet = cost
                self.log(f"S{seat_number} bought insurance for ${cost}.")
            else:
                seat.insurance_bet = 0
                self.log(f"S{seat_number} can't afford insurance.")
        else:
            seat.insurance_bet = 0

        self.insurance_responses[str(seat_number)] = seat.insurance_bet > 0
        if all(str(n) in self.insurance_responses for n in self.active_seat_numbers):
            self.resolve_insurance_phase()

    def resolve_insurance_phase(self):
        dealer_bj = self.dealer_hand.is_blackjack()
        for num in self.active_seat_numbers:
            seat = self.seats[num - 1]
            if seat.insurance_bet > 0:
                if dealer_bj:
                    payout = seat.insurance_bet * 3
                    seat.player.add(payout)
                    self.log(f"S{num} insurance won! +${payout}")
                else:
                    self.log(f"S{num} insurance lost.")

        if dealer_bj:
            self.log("Dealer has blackjack!")
            self.game_state = "game_over"
            self.resolve_game()
        else:
            self.log("No dealer blackjack. Play continues.")
            self.check_initial_blackjacks()

    # ----------------------------------------------------------------
    # PLAYING PHASE
    # ----------------------------------------------------------------

    def check_initial_blackjacks(self):
        self.game_state = "playing"
        self.current_seat_turn_idx = 0
        self.current_hand_idx = 0
        self.skip_unplayable_hands()

    def skip_unplayable_hands(self):
        while self.current_seat_turn_idx < len(self.active_seat_numbers):
            curr_num = self.active_seat_numbers[self.current_seat_turn_idx]
            current_seat = self.seats[curr_num - 1]
            current_hand = current_seat.hands[self.current_hand_idx]

            if self._open_choice(current_seat):
                return
            if current_hand.is_blackjack():
                self.log(f"S{current_seat.number} {self.NATURAL}!")
                self.advance_indices()
            elif self._is_finished(current_hand):
                self.advance_indices()
            elif self._forced_stand(current_seat, current_hand):
                self.log(f"S{current_seat.number} split aces — auto stand.")
                self.advance_indices()
            else:
                return
        self.finish_playing_phase()

    def _open_choice(self, seat):
        """True while the seat must decide something before playing its hands."""
        return False

    def advance_indices(self):
        curr_num = self.active_seat_numbers[self.current_seat_turn_idx]
        current_seat = self.seats[curr_num - 1]
        self.current_hand_idx += 1
        if self.current_hand_idx >= len(current_seat.hands):
            self.current_seat_turn_idx += 1
            self.current_hand_idx = 0

    def _is_finished(self, hand):
        """No more plays: bust, or 21."""
        return hand.total() >= 21

    def _forced_stand(self, seat, hand):
        """Split aces take one card each and that is all."""
        return hand.from_split_aces and len(hand.cards) >= 2

    ACTIONS = ("hit", "stand", "double", "split")

    def _hand_count(self, seat, hand):
        """How many hands count towards MAX_HANDS when this one is split."""
        return len(seat.hands)

    def _legal_actions(self, seat, hand):
        """The moves the engine will actually perform for this hand now."""
        legal = {"stand"}
        if hand.from_split_aces:
            return legal
        legal.add("hit")
        can_pay = seat.player.can_afford(hand.bet)
        if len(hand.cards) == 2 and can_pay:
            legal.add("double")
        if self._hand_count(seat, hand) < self.MAX_HANDS and hand.can_split() and can_pay:
            legal.add("split")
        return legal

    def _recommended_action(self, seat, hand, upcard):
        """Basic strategy for this table's rules, restricted to legal moves."""
        return recommend(hand, upcard, rules_from_settings(self.settings),
                         self._legal_actions(seat, hand))

    def _play_values(self, seat, hand, upcard):
        """{play: solver.Result} for each legal play, in units of _unit_bet."""
        return play_values(hand, upcard, rules_from_settings(self.settings),
                           self._legal_actions(seat, hand))

    def _bust_chance(self, hand, upcard):
        return bust_chance(hand, upcard, rules_from_settings(self.settings))

    def _unit_bet(self, hand):
        """The chips that one unit of EV stands for."""
        return hand.bet

    def _is_mistake(self, hand, upcard, action, ev_loss):
        return ev_loss >= self.MIN_EV_LOSS

    def _mistake_rules(self):
        """Rules a review needs to explain a mistake properly."""
        return {"peek_on_ten": self.settings.get("peekOnTen", False)}

    def default_action(self):
        """What happens when a player runs out of time or leaves."""
        return "stand"

    # EV gaps smaller than this (share of the bet) are not worth grading.
    MIN_EV_LOSS = 0.0005

    def _grade_action(self, seat, hand, upcard, action):
        """A mistake record for a legal `action`, or None if it was fine.

        Graded by exact EV lost against the recommended play. A play that
        departs from the chart but is at least as good with these exact cards
        (e.g. standing on 4-5-7 vs 10) is not a mistake."""
        best = self._recommended_action(seat, hand, upcard)
        if action == best:
            return None
        values = self._play_values(seat, hand, upcard)
        ev_loss = values[best].ev - values[action].ev
        if not self._is_mistake(hand, upcard, action, ev_loss):
            return None
        return {
            "player_total": hand.total(),
            "dealer_upcard": str(upcard),
            "user_action": action.upper(),
            "recommended_action": best.upper(),
            "is_soft": self._is_soft(hand),
            "is_pair": hand.can_split(),
            "cards": [str(c) for c in hand.cards],
            # EVs are shares of the hand's bet at the moment of the decision.
            "ev_loss": round(ev_loss, 4),
            "ev_best": round(values[best].ev, 4),
            "ev_played": round(values[action].ev, 4),
            "ev_cost": round(ev_loss * self._unit_bet(hand), 2),        # in chips
            **self._mistake_rules(),
        }

    def execute_action(self, username, action, grade=True):
        """Primary action handler. Validates username owns the active seat.
        `grade=False` is for moves the clock makes, not the player."""
        if self.game_state != "playing":
            return
        if self.current_seat_turn_idx >= len(self.active_seat_numbers):
            return

        curr_num = self.active_seat_numbers[self.current_seat_turn_idx]
        current_seat = self.seats[curr_num - 1]

        # Enforce turn ownership
        if current_seat.player.name != username:
            return

        current_hand = current_seat.hands[self.current_hand_idx]
        upcard = self.dealer_hand.cards[0]

        # Reject anything that is not a legal move right now BEFORE grading it
        # (REVIEW E8 / QA B2): a no-op must never show up as a "mistake".
        if action not in self._legal_actions(current_seat, current_hand):
            return

        mistake = self._grade_action(current_seat, current_hand, upcard, action) if grade else None
        if mistake:
            if not hasattr(current_hand, 'pending_mistakes'):
                current_hand.pending_mistakes = []
            current_hand.pending_mistakes.append(mistake)

        if action == "hit":
            current_hand.add(self.deal_card())
            if current_hand.is_bust():
                self.log(f"S{current_seat.number} busts ({current_hand.total()}).")
                self.advance_indices()
                self.skip_unplayable_hands()
            elif self._is_finished(current_hand):
                self.advance_indices()
                self.skip_unplayable_hands()

        elif action == "stand":
            self.log(f"S{current_seat.number} {self.STANDS_ON} {current_hand.total()}.")
            self.advance_indices()
            self.skip_unplayable_hands()

        elif action == "double":
            self._stake_double(current_seat, current_hand)
            current_hand.doubled = True
            current_hand.add(self.deal_card())
            self.log(f"S{current_seat.number} {self.DOUBLES} — {current_hand.total()}.")
            if current_hand.is_bust():
                self.log(f"S{current_seat.number} busts on double.")
            self._after_double(current_seat, current_hand)

        elif action == "split":
            was_aces = current_hand.cards[0].rank == 'A' and self.SPLIT_ACES_ONE_CARD
            new_hand = self._stake_split(current_seat, current_hand)
            new_hand.from_split = True
            new_hand.from_split_aces = was_aces
            new_hand.add(current_hand.cards.pop())
            current_hand.from_split = True
            current_hand.from_split_aces = was_aces
            current_hand.add(self.deal_card())
            new_hand.add(self.deal_card())
            current_seat.hands.insert(self.current_hand_idx + 1, new_hand)
            self.log(f"S{current_seat.number} splits — {len(current_seat.hands)} hands.")
            self.skip_unplayable_hands()

        else:
            self._special_action(action, current_seat, current_hand)

    def _stake_double(self, seat, hand):
        """Put the second bet on a hand."""
        seat.player.deduct(hand.bet)
        hand.bet *= 2

    def _stake_split(self, seat, hand):
        """The new hand of a split, with its bet on it."""
        seat.player.deduct(hand.bet)
        return self.HAND(bet=hand.bet)

    def _free_plays(self, hand):
        """Of the legal doubles and splits, the ones the house pays for."""
        return set()

    def _after_double(self, seat, hand):
        self.advance_indices()
        self.skip_unplayable_hands()

    def _special_action(self, action, seat, hand):
        """Plays only a variant has."""

    def finish_playing_phase(self):
        all_busted = True
        for num in self.active_seat_numbers:
            for h in self.seats[num - 1].hands:
                if not h.is_bust() and not h.is_blackjack():
                    all_busted = False

        if all_busted:
            self.game_state = "game_over"
            self.resolve_game()
        else:
            self.game_state = "dealer_turn"
            self.play_dealer()

    # ----------------------------------------------------------------
    # DEALER & RESOLUTION
    # ----------------------------------------------------------------

    def _dealer_draws(self):
        return self.dealer_hand.total() < 17 or (
            self.settings.get("dealerHitsSoft17") and
            self.dealer_hand.total() == 17 and
            self._is_soft(self.dealer_hand)
        )

    def play_dealer(self):
        self.log(f"Dealer reveals: {[str(c) for c in self.dealer_hand.cards]}")
        while self._dealer_draws():
            self.dealer_hand.add(self.deal_card())
        self.log(f"Dealer stands on {self.dealer_hand.total()}.")
        self.game_state = "game_over"
        self.resolve_game()

    @staticmethod
    def _is_soft(hand):
        """A hand is soft if, in its best total, an ace is still counted as 11."""
        return hand.total() > sum(1 if c.rank == 'A' else c.value() for c in hand.cards)

    def _judge(self, hand):
        """(outcome, chips returned, log text) for a hand against the dealer."""
        bet, total, d_total = hand.bet, hand.total(), self.dealer_hand.total()
        natural, d_natural = hand.is_blackjack(), self.dealer_hand.is_blackjack()
        if hand.is_bust():
            return "loss", 0, f"bust — lost ${bet}."
        if d_natural and natural:
            return "push", bet, f"both BJ — push ${bet}."
        if d_natural:
            return "loss", 0, f"dealer BJ — lost ${bet}."
        if natural:
            return "blackjack", int(bet * 2.5), f"Blackjack! +${int(bet * 2.5)}"
        if d_total > 21 or total > d_total:
            return "win", bet * 2, f"wins {total}v{d_total} +${bet * 2}"
        if total == d_total:
            return "push", bet, f"push {total} — ${bet} back."
        return "loss", 0, f"loses {total}v{d_total}."

    def _pay(self, seat, hand, outcome, payout, text):
        """Finish a hand. `payout` is every chip that goes back to the player."""
        hand.outcome, hand.payout = outcome, payout
        seat.player.add(payout)
        idx = f"H{seat.hands.index(hand) + 1}" if len(seat.hands) > 1 else ""
        self.log(f"S{seat.number}{idx} {text}")

    def _mistake_outcome(self, seat, hand, mistake):
        """How what the mistake was about turned out."""
        return hand.outcome

    def resolve_game(self):
        self.log(f"--- Round Over — Dealer: {self.dealer_hand.total()} ---")

        for num in self.active_seat_numbers:
            seat = self.seats[num - 1]
            player_name = seat.player.name
            self.init_player_stats(player_name)
            stats = self.player_stats[player_name]

            for hand in seat.hands:
                if hand.outcome is None:           # not already paid mid-round
                    self._pay(seat, hand, *self._judge(hand))

            for hand in seat.hands:
                outcome = hand.outcome
                stats["total_earned"] += hand.payout - hand.bet

                if outcome in ["win", "blackjack"]:
                    stats["hands_won"] += 1
                    if outcome == "blackjack":
                        stats["blackjacks"] += 1
                elif outcome == "loss":
                    stats["hands_lost"] += 1
                elif outcome == "push":
                    stats["hands_push"] += 1

                # Finalize mistake records with outcome
                if hasattr(hand, 'pending_mistakes') and hand.pending_mistakes:
                    for mis in hand.pending_mistakes:
                        result = self._mistake_outcome(seat, hand, mis)
                        mis["hand_outcome"] = result.upper()
                        stats["mistakes_count"] += 1
                        if result in ["win", "blackjack"]:
                            stats["lucky_mistakes_count"] += 1
                        stats["mistakes_history"].append(mis)
                        self.round_mistakes.append({**mis, "username": player_name})

    # ----------------------------------------------------------------
    # RESET
    # ----------------------------------------------------------------

    def reset_round(self):
        if self.game_state != "game_over":
            return
        for s in self.seats:
            s.hands = []
            s.insurance_bet = 0
        self.dealer_hand = self.HAND()
        self.active_seat_numbers = []
        self.ready_players = []
        self.current_seat_turn_idx = 0
        self.current_hand_idx = 0
        self.game_state = "betting"
        # Surface a pending shuffle now (shoePendingShuffle) so the UI can
        # offer the cut before the next deal.
        self._flag_reshuffle_if_short(sum(1 for s in self.seats if s.occupied))
        self.log("Round reset — place your bets.")

    # ----------------------------------------------------------------
    # SERIALIZATION
    # ----------------------------------------------------------------

    @staticmethod
    def _parse_card(card_str):
        if not card_str:
            return None
        suit = card_str[-1]
        rank = card_str[:-1]
        return Card(rank, suit)

    # Key of the server-only block in a persisted snapshot. It holds the shoe
    # order (and other engine internals) and must NEVER be sent to a client.
    PRIVATE_KEY = "engine"

    def to_snapshot(self):
        """Full persisted state: the public to_json() view plus a private
        `engine` block (shoe order, insurance decisions, ungraded mistakes).
        from_snapshot(to_snapshot()) round-trips the table exactly
        (REVIEW E4, QA B3/B4). Strip PRIVATE_KEY before sending to clients."""
        snap = self.to_json()
        pending = {}
        for seat in self.seats:
            per_hand = [list(getattr(h, 'pending_mistakes', [])) for h in seat.hands]
            if any(per_hand):
                pending[str(seat.number)] = per_hand
        snap[self.PRIVATE_KEY] = {
            "shoe": self.shoe.to_dict(),
            "insuranceResponses": dict(self.insurance_responses),
            "readyPlayers": list(self.ready_players),
            "openingBalances": dict(self.opening_balances),
            "pendingMistakes": pending,
        }
        return snap

    HIDDEN_CARD = "?"

    def view_for(self, name, state=None):
        """to_json() as `name` may see it. The dealer's face-down card is
        removed, along with its effect on the Hi-Lo count, and hints and
        mistakes are the player's own. Every client gets this, never to_json()."""
        view = dict(state or self.to_json())
        if self.game_state in ("insurance", "playing") and len(self.dealer_hand.cards) >= 2:
            shown = self.dealer_hand.cards[:self.DEALER_FACE_UP]
            hidden = self.dealer_hand.cards[self.DEALER_FACE_UP:]
            view["dealerHand"] = {"cards": [str(c) for c in shown] + [self.HIDDEN_CARD] * len(hidden),
                                  "total": sum(c.value() for c in shown)}
            view["cardCounting"] = self._count_view(self.running_count - sum(map(hi_lo, hidden)))
        panel = view["learnerPanel"]
        if panel and panel["activePlayer"] != name:
            view["learnerPanel"] = None
        view["roundMistakes"] = [m for m in self.round_mistakes if m.get("username") == name]
        view["playerStats"] = {}
        return view

    def _count_view(self, running_count):
        remaining = len(self.shoe.cards)
        decks = max(0.5, round(remaining / (4 * len(self.RANKS)), 1))
        return {"runningCount": running_count,
                "trueCount": round(running_count / decks, 1),
                "remainingCards": remaining}

    @classmethod
    def from_snapshot(cls, snapshot):
        """Rebuild a Table from a persisted to_snapshot() (or legacy to_json())."""
        table = cls()
        if not snapshot:
            return table

        table.settings = cls._normalize_settings(snapshot.get("settings"))
        table.is_public = bool(snapshot.get("isPublic", False))
        table.is_solo = bool(snapshot.get("isSolo", False))
        table.host_name = snapshot.get("hostName")
        table.room_name = snapshot.get("roomName")

        private = snapshot.get(cls.PRIVATE_KEY) or {}
        if private.get("shoe"):
            table.shoe = Shoe.from_dict(private["shoe"], cls.RANKS)
            table.running_count = snapshot.get("cardCounting", {}).get("runningCount", 0)
        else:
            # Legacy snapshot without a shoe: a fresh shoe means a fresh count.
            if table.shoe.num_decks != table.settings["numDecks"]:
                table.shoe = Shoe(table.settings["numDecks"], cls.RANKS)
            table.running_count = table._fresh_count()

        table.game_state = snapshot.get("gameState", "betting")
        table.bot_names = list(snapshot.get("botNames", []))
        table.logs = list(snapshot.get("logs", []))
        table.round_mistakes = list(snapshot.get("roundMistakes", []))
        table.current_hand_idx = snapshot.get("activeHandIndex", 0)
        table.current_seat_turn_idx = snapshot.get("activeSeatTurnIdx", 0)
        table.active_seat_numbers = list(snapshot.get("activeSeatNumbers", []))

        # One Player object per name, shared by all of that player's seats.
        players = {}
        for p in snapshot.get("players", []):
            players[p["name"]] = Player(p["name"], p.get("balance", 5000))
            if p.get("isReady") and p["name"] not in table.ready_players:
                table.ready_players.append(p["name"])
        if "readyPlayers" in private:
            table.ready_players = list(private["readyPlayers"])

        table.opening_balances = dict(private.get("openingBalances", {}))

        pending = private.get("pendingMistakes", {})
        for seat_data in snapshot.get("seats", []):
            # Skip seats beyond the current table size (e.g. old 7-seat snapshots).
            if not (1 <= seat_data["number"] <= len(table.seats)):
                continue
            seat = table.seats[seat_data["number"] - 1]
            if seat_data.get("isOccupied"):
                name = seat_data.get("playerName")
                if name not in players:
                    bal = seat_data.get("balance")
                    players[name] = Player(name, 5000 if bal is None else bal)
                seat.occupy(players[name])
                seat.bet = seat_data.get("bet", 0)
                seat.perfect_pairs_amount = seat_data.get("ppBet", 0)
                seat.twentyone_plus_3_amount = seat_data.get("t3Bet", 0)
                seat.insurance_bet = seat_data.get("insuranceBet", 0)
                seat.sidebet_results = seat_data.get("sidebetResults") or {"pp": None, "t3": None}
                seat_pending = pending.get(str(seat.number), [])
                for i, h_data in enumerate(seat_data.get("hands", [])):
                    hand = cls.HAND(bet=h_data.get("bet", seat.bet))
                    hand.free = h_data.get("free", 0)
                    hand.from_split = h_data.get("fromSplit", False)
                    hand.from_split_aces = h_data.get("fromSplitAces", False)
                    hand.outcome = h_data.get("outcome")
                    hand.payout = h_data.get("payout", 0)
                    hand.note = h_data.get("note")
                    hand.doubled = h_data.get("doubled", False)
                    hand.surrendered = h_data.get("surrendered", False)
                    for name in hand.SAVED:
                        if name in h_data:
                            setattr(hand, name, h_data[name])
                    for c_str in h_data.get("cards", []):
                        card = cls._parse_card(c_str)
                        if card:
                            hand.add(card)
                    # (fromSplitAces is always persisted; it used to be inferred
                    # from an A,A hand, which wrongly froze an unsplit pair.)
                    if i < len(seat_pending) and seat_pending[i]:
                        hand.pending_mistakes = list(seat_pending[i])
                    seat.hands.append(hand)
                if "insuranceResponses" not in private and seat_data.get("insuranceDecisionMade"):
                    # Legacy: only "decided" was stored; infer the choice.
                    table.insurance_responses[str(seat.number)] = seat.insurance_bet > 0
        if "insuranceResponses" in private:
            table.insurance_responses = dict(private["insuranceResponses"])

        dealer_data = snapshot.get("dealerHand", {})
        for c_str in dealer_data.get("cards", []):
            card = cls._parse_card(c_str)
            if card:
                table.dealer_hand.add(card)

        if snapshot.get("playerStats"):
            table.player_stats = snapshot["playerStats"]

        return table

    def _special_reason(self, hand, upcard, suggestion):
        """A variant's own one-line reason for a play, or None."""

    def to_json(self):
        seats_data = []
        for seat in self.seats:
            hands_data = []
            for h in seat.hands:
                legal = self._legal_actions(seat, h) if seat.occupied else set()
                hands_data.append({
                    "cards": [str(c) for c in h.cards],
                    "total": h.total(),
                    "bet": h.bet,
                    "free": h.free,
                    "isBust": h.is_bust(),
                    "isBlackjack": h.is_blackjack(),
                    "canDouble": "double" in legal,
                    "canSplit": "split" in legal,
                    "freePlays": sorted(self._free_plays(h) & legal),
                    "canHit": "hit" in legal,
                    "canStand": "stand" in legal,
                    "canSurrender": "surrender" in legal,
                    "canRescue": "rescue" in legal,
                    "canSwitch": "switch" in legal,
                    "doubled": h.doubled,
                    "surrendered": h.surrendered,
                    "fromSplit": h.from_split,
                    "fromSplitAces": h.from_split_aces,
                    "outcome": h.outcome,
                    "payout": h.payout,
                    "note": h.note,
                    **{name: getattr(h, name) for name in h.SAVED},
                })

            is_active_turn = False
            if self.game_state == "playing" and self.active_seat_numbers:
                if self.current_seat_turn_idx < len(self.active_seat_numbers):
                    if self.active_seat_numbers[self.current_seat_turn_idx] == seat.number:
                        is_active_turn = True

            seats_data.append({
                "number": seat.number,
                "isOccupied": seat.occupied,
                "playerName": seat.player.name if seat.occupied else None,
                "balance": seat.player.balance if seat.occupied else 0,
                "bet": seat.bet,
                "ppBet": seat.perfect_pairs_amount,
                "t3Bet": seat.twentyone_plus_3_amount,
                "insuranceBet": seat.insurance_bet,
                "insuranceCost": self._insurance_cost(seat),
                "ppDisplay": seat.sidebet_results["pp"] if seat.sidebet_results.get("pp") is not None else seat.perfect_pairs_amount,
                "t3Display": seat.sidebet_results["t3"] if seat.sidebet_results.get("t3") is not None else seat.twentyone_plus_3_amount,
                "sidebetResults": seat.sidebet_results,
                "hands": hands_data,
                "isActiveTurn": is_active_turn,
                "insuranceDecisionMade": str(seat.number) in self.insurance_responses
            })

        players_data = []
        for player in self.get_unique_players():
            player_seats = [s.number for s in self.seats if s.occupied and s.player == player]
            players_data.append({
                "name": player.name,
                "balance": player.balance,
                "seats": player_seats,
                "isReady": player.name in self.ready_players,
            })

        # Build learner panel for active hand
        learner_panel = None
        if self.game_state == "playing" and self.active_seat_numbers:
            if self.current_seat_turn_idx < len(self.active_seat_numbers):
                curr_num = self.active_seat_numbers[self.current_seat_turn_idx]
                current_seat = self.seats[curr_num - 1]
                if self.current_hand_idx < len(current_seat.hands):
                    current_hand = current_seat.hands[self.current_hand_idx]
                    if self.dealer_hand.cards:
                        upcard = self.dealer_hand.cards[0]
                        # Same advice, rules and numbers the grading uses.
                        suggestion = self._recommended_action(current_seat, current_hand, upcard)
                        values = self._play_values(current_seat, current_hand, upcard)
                        bust_p = self._bust_chance(current_hand, upcard)

                        def as_pct(result):
                            return {k: round(getattr(result, k) * 100, 1)
                                    for k in ("win", "lose", "push")}

                        # Several phrasings per situation, picked deterministically
                        # (same hand + upcard = same line, so text never flickers).
                        p_total = current_hand.total()
                        up_rank = upcard.rank
                        variant = (p_total + upcard.value()) % 3
                        reasoning_variants = {
                            "hit": ([f"Dealer {up_rank} is strong — standing loses long-term.",
                                     f"A {up_rank} makes 17+ too often. Your {p_total} has to improve.",
                                     f"Standing on {p_total} into a {up_rank} loses more — draw."]
                                    if upcard.value() >= 7 else
                                    [f"Your {p_total} is too low to win standing.",
                                     (f"{p_total} can't bust — take the free card." if bust_p == 0 else
                                      f"A hit busts {p_total} only {bust_p:.0%} of the time — worth the card."),
                                     f"No total this small wins on its own. Build it."]),
                            "stand": ([f"Dealer {up_rank} is weak — let them bust.",
                                       f"The {up_rank} is a bust card. Make the dealer do the dying.",
                                       f"Don't bail out a dealer {up_rank} — stand and wait."]
                                      if upcard.value() <= 6 else
                                      [f"Your {p_total} is strong enough — protect it.",
                                       f"{p_total} already beats most dealer finishes. Lock it in.",
                                       f"Drawing here risks a made hand. Hold {p_total}."]),
                            "double": [f"High EV total against a vulnerable dealer {up_rank} — maximize now.",
                                       f"You're the favourite vs a {up_rank}. Get the money in.",
                                       "Prime double: one strong card, twice the profit."],
                            "split": ["Two fresh hands do better than this pair played as one.",
                                      "This pair plays far better as two fresh hands.",
                                      "Split — one awkward hand becomes two live ones."],
                        }
                        reasoning_map = {k: v[variant % len(v)] for k, v in reasoning_variants.items()}
                        learner_panel = {
                            "suggestion": suggestion.upper(),
                            "activeSeat": curr_num,
                            "activePlayer": current_seat.player.name,
                            "reasoning": (self._special_reason(current_hand, upcard, suggestion)
                                          or reasoning_map.get(suggestion, "")),
                            "bustIfHit": round(bust_p * 100, 1) if "hit" in values else None,
                            # null when standing is not allowed (Pontoon, below 12)
                            "winIfStand": as_pct(values["stand"]) if "stand" in values else None,
                            # null for a choice about more than one hand (the switch)
                            "optimalPlay": (as_pct(values[suggestion])
                                            if values[suggestion].win is not None else None),
                            # Average result of each legal play, as % of the bet.
                            "evPct": {play: round(r.ev * 100, 1)
                                      for play, r in values.items()},
                        }

        return {
            "gameState": self.game_state,
            "isPublic": self.is_public,
            "isSolo": self.is_solo,
            "shoePendingShuffle": self.shoe.reshuffle_needed,
            "roundMistakes": self.round_mistakes,
            "botNames": self.bot_names,
            "hostName": self.host_name,
            "roomName": self.room_name,
            "logs": self.logs,
            "seats": seats_data,
            "players": players_data,
            "playerStats": self.player_stats,
            "activeHandIndex": self.current_hand_idx,
            "activeSeatTurnIdx": self.current_seat_turn_idx,
            "activeSeatNumbers": self.active_seat_numbers,
            "learnerPanel": learner_panel,
            "cardCounting": self._count_view(self.running_count),
            "settings": self.settings,
            "dealerHand": {
                "cards": [str(c) for c in self.dealer_hand.cards],
                "total": self.dealer_hand.total()
            }
        }
