import random
from itertools import combinations
from collections import Counter

ranks = "23456789TJQKA"
suits = "shdc"
rank_value = {r: i + 2 for i, r in enumerate(ranks)}
streets = ["preflop", "flop", "turn", "river"]
DIVIDER = "-" * 52
VALID_RANKS = set(ranks)
VALID_SUITS = set(suits)


def wrap_seat(seat, table_size):
    if table_size < 1:
        return 1
    seat = int(seat)
    return ((seat - 1) % table_size) + 1


def ordered_opponent_seats(table_size, hero_seat, first_to_act_seat):
    seats = []
    for offset in range(table_size):
        seat = wrap_seat(first_to_act_seat + offset, table_size)
        if seat != hero_seat:
            seats.append(seat)
    return seats


def start_betting_round(state):
    state["current_bet"] = 0
    state["our_committed"] = 0
    state["opponent_committed"] = [0] * len(state.get("opponent_seats", []))


def make_deck():
    return [r + s for r in ranks for s in suits]

def clean_card(c):
    c = c.strip()
    if len(c) != 2:
        raise ValueError(f"Invalid card '{c}'")
    rank = c[0].upper()
    suit = c[1].lower()
    if rank not in VALID_RANKS or suit not in VALID_SUITS:
        raise ValueError(f"Invalid card '{c}'")
    return rank + suit

def parse_cards(text):
    cards = [clean_card(p) for p in text.strip().split()]
    if not cards:
        raise ValueError("Enter at least one card")
    return cards

def ask_cards(prompt):
    while True:
        raw = input(f"  {prompt}: ").strip()
        try:
            return parse_cards(raw)
        except ValueError as exc:
            print(f"    {exc}. Try again.")

def log(state, msg):
    state["action_log"].append(msg)


def score_5(cards):
    vals = sorted([rank_value[c[0]] for c in cards], reverse=True)
    card_suits = [c[1] for c in cards]
    counts = Counter(vals)
    grouped = sorted(counts.items(), key=lambda x: (-x[1], -x[0]))
    flush = len(set(card_suits)) == 1
    uniq = sorted(set(vals), reverse=True)
    straight, straight_top = False, 0
    if len(uniq) == 5:
        if uniq[0] - uniq[4] == 4:
            straight, straight_top = True, uniq[0]
        elif uniq == [14, 5, 4, 3, 2]:
            straight, straight_top = True, 5
    if straight and flush:
        return (8, straight_top)
    if grouped[0][1] == 4:
        return (7, grouped[0][0], grouped[1][0])
    if grouped[0][1] == 3 and grouped[1][1] == 2:
        return (6, grouped[0][0], grouped[1][0])
    if flush:
        return (5, *vals)
    if straight:
        return (4, straight_top)
    if grouped[0][1] == 3:
        trips = grouped[0][0]
        kickers = [v for v in vals if v != trips]
        return (3, trips, kickers[0], kickers[1])
    if grouped[0][1] == 2 and grouped[1][1] == 2:
        hi = max(grouped[0][0], grouped[1][0])
        lo = min(grouped[0][0], grouped[1][0])
        kicker = [v for v in vals if v != hi and v != lo][0]
        return (2, hi, lo, kicker)
    if grouped[0][1] == 2:
        pair = grouped[0][0]
        kickers = [v for v in vals if v != pair]
        return (1, pair, kickers[0], kickers[1], kickers[2])
    return (0, *vals)


def best_of_7(seven_cards):
    best = (-1,)
    for combo in combinations(seven_cards, 5):
        s = score_5(combo)
        if s > best:
            best = s
    return best


def hand_name(score):
    names = {
        8: "Straight Flush", 7: "Four of a Kind", 6: "Full House",
        5: "Flush", 4: "Straight", 3: "Three of a Kind",
        2: "Two Pair", 1: "Pair", 0: "High Card",
    }
    return names.get(score[0], "Unknown")


def preflop_hand_profile(hole):
    vals = sorted([rank_value[c[0]] for c in hole], reverse=True)
    high, low = vals
    suited = hole[0][1] == hole[1][1]
    pair = high == low
    connected = abs(high - low) == 1
    broadway = high >= 10 and low >= 10
    has_ace = 14 in vals

    if pair:
        if high >= 10:
            return "premium"
        if high >= 7:
            return "strong"
        return "playable"

    if has_ace and low >= 10:
        return "premium"
    if has_ace and (suited or connected or low >= 7):
        return "strong"
    if suited and broadway:
        return "strong"
    if suited and connected and high >= 8:
        return "strong"
    if broadway:
        return "playable"
    if has_ace:
        return "playable"
    if suited and high >= 9:
        return "playable"
    if connected and high >= 7:
        return "playable"
    return "trash"


def simulate(hole, board, num_opponents, trials=2500):
    if num_opponents < 1:
        return 1.0
    full_deck = make_deck()
    known = set(hole) | set(board)
    deck = [c for c in full_deck if c not in known]
    cards_needed_board = 5 - len(board)
    cards_needed_opp = 2 * num_opponents
    total_needed = cards_needed_board + cards_needed_opp
    if total_needed > len(deck):
        return 0.0
    wins = ties = 0
    for _ in range(trials):
        picks = random.sample(deck, total_needed)
        sim_board = board + picks[:cards_needed_board]
        idx = cards_needed_board
        opp_hands = []
        for _ in range(num_opponents):
            opp_hands.append([picks[idx], picks[idx + 1]])
            idx += 2
        our_score = best_of_7(hole + sim_board)
        best_opp = max(best_of_7(h + sim_board) for h in opp_hands)
        if our_score > best_opp:
            wins += 1
        elif our_score == best_opp:
            ties += 1
    return (wins + ties / 2.0) / trials


def ai_decide(state, hole, board, num_opponents, pot, to_call, our_stack, street):
    trials = {"preflop": 1500, "flop": 2500, "turn": 2200, "river": 2000}.get(street, 2000)
    win = simulate(hole, board, num_opponents, trials)

    pot_odds = (to_call / (pot + to_call)) if to_call > 0 else 0.0

    hole_vals    = [rank_value[c[0]] for c in hole]
    top_card     = max(hole_vals)
    is_pair      = hole_vals[0] == hole_vals[1]
    is_suited    = hole[0][1] == hole[1][1]
    is_connected = abs(hole_vals[0] - hole_vals[1]) == 1
    discount     = 1.0 / max(1, num_opponents ** 0.6)

    notes, bonus = [], 0.0
    made_score = best_of_7(hole + board) if len(hole) + len(board) >= 5 else None
    made_rank = made_score[0] if made_score else -1
    made_name = hand_name(made_score) if made_score else None
    can_bluff = (
        street in ("flop", "turn", "river")
        and not state.get("bluff_used_this_hand", False)
        and state["hand_number"] - state.get("last_bluff_hand", -999) >= 3
        and made_rank <= 1
        and num_opponents <= 3
    )

    to_call_int = max(1, round(to_call))

    if street == "preflop":
        profile = preflop_hand_profile(hole)
        notes.append(f"Preflop: {profile.title()}")
        if profile == "trash":
            if to_call == 0:
                return "CHECK", 0, notes, "Trash starting hand - check"
            return "FOLD", 0, notes, "Trash starting hand - fold to pressure"
        if to_call == 0:
            return "CHECK", 0, notes, f"{profile.title()} starting hand - no action yet"
        return "CALL", to_call_int, notes, f"{profile.title()} starting hand - call"

    if is_pair:
        bonus += 0.02 * discount
        notes.append("Pocket pair")
    if is_suited:
        bonus += 0.01 * discount
        notes.append("Suited")

    if made_name:
        notes.append(f"Have: {made_name}")

    adj   = min(1.0, win + bonus)
    gap   = adj - pot_odds
    cheap = to_call > 0 and to_call <= our_stack * 0.06

    def conservative_raise(max_from_pot, min_chips=1, max_chips=None):
        target = max(min_chips, round(max_from_pot))
        if max_chips is not None:
            target = min(target, max_chips)
        return max(1, min(target, our_stack))

    def small_raise_cap():
        return max(1, min(2, our_stack))

    premium_made = made_rank >= 6   # full house or better
    strong_made = made_rank >= 4     # straight or better
    medium_made = made_rank >= 2     # trips or two pair
    weak_made = made_rank >= 0       # pair or high card

    if to_call == 0:
        if premium_made and adj > 0.60:
            amt = conservative_raise(max(pot * 0.70, our_stack * 0.15), min_chips=2)
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - premium made hand, value bet"
        if strong_made and adj > 0.58:
            amt = conservative_raise(max(pot * 0.35, 2), min_chips=2, max_chips=max(4, small_raise_cap()))
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - strong hand, modest value bet"
        if medium_made and adj > 0.55:
            amt = small_raise_cap()
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - medium made hand, small value bet"
        if made_rank == 1 and adj > 0.40:
            amt = 1 if pot <= 1 else small_raise_cap()
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - pair, tiny value bet"
        if can_bluff and random.random() < 0.05:
            bluff_amt = conservative_raise(
                max(pot * 2.0, our_stack * 0.30, 3),
                min_chips=3,
                max_chips=our_stack,
            )
            state["bluff_used_this_hand"] = True
            state["last_bluff_hand"] = state["hand_number"]
            return "RAISE", bluff_amt, notes, f"Win {int(adj*100)}% - bluffing big"
        return "CHECK", 0, notes, f"Win {int(adj*100)}% - conservative check"

    if our_stack <= to_call_int:
        if premium_made and (adj >= pot_odds - 0.03 or adj > 0.60):
            return "ALL-IN", int(our_stack), notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - worth going all-in"
        if strong_made and adj >= pot_odds - 0.02:
            return "ALL-IN", int(our_stack), notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - strong made hand"
        if medium_made and adj >= pot_odds - 0.04:
            return "CALL", int(our_stack), notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - medium made hand, call it off"
        if weak_made and made_rank == 1 and adj >= pot_odds - 0.01:
            return "CALL", int(our_stack), notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - pair, call it off"
        return "FOLD", 0, notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - not worth the stack"

    if to_call_int >= max(our_stack * 0.40, pot * 0.90) and not premium_made:
        return "FOLD", 0, notes, f"Win {int(adj*100)}% vs a very large raise - fold"

    if to_call_int >= max(our_stack * 0.28, pot * 0.65) and made_rank < 2:
        return "FOLD", 0, notes, f"Win {int(adj*100)}% vs a big raise - too risky"

    if cheap:
        if premium_made and adj > 0.58:
            amt = conservative_raise(max(to_call * 2, 2), min_chips=2)
            return "RAISE", amt, notes, f"Win {int(adj*100)}% and it's cheap - premium hand, re-raise"
        if strong_made and adj > 0.60:
            amt = small_raise_cap()
            return "RAISE", amt, notes, f"Win {int(adj*100)}% and it's cheap - small re-raise"
        if medium_made:
            return "CALL", to_call_int, notes, f"Win {int(adj*100)}% - medium made hand, call"
        if weak_made and made_rank == 1:
            return "CALL", to_call_int, notes, f"Win {int(adj*100)}% - top pair or pair, call"
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% - small bet, just call"

    if premium_made and gap > 0.12 and adj > 0.62:
        amt = conservative_raise(max(to_call * 2, pot * 0.60), min_chips=3)
        return "RAISE", amt, notes, f"Win {int(adj*100)}% well above pot odds {int(pot_odds*100)}% - premium raise"
    if strong_made and gap > 0.05:
        amt = small_raise_cap()
        return "RAISE", amt, notes, f"Win {int(adj*100)}% above pot odds {int(pot_odds*100)}% - small raise"
    if medium_made and gap > -0.06:
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% - medium made hand, call"
    if weak_made and made_rank == 1 and gap > -0.04:
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% - pair, call"
    if gap > -0.02:
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - medium strength hand, call"
    if can_bluff and random.random() < 0.05:
        bluff_amt = conservative_raise(
            max(pot * 2.0, our_stack * 0.30, 3),
            min_chips=3,
            max_chips=our_stack,
        )
        state["bluff_used_this_hand"] = True
        state["last_bluff_hand"] = state["hand_number"]
        return "RAISE", bluff_amt, notes, f"Win {int(adj*100)}% - bluffing big"
    return "FOLD", 0, notes, f"Win {int(adj*100)}% below pot odds {int(pot_odds*100)}% - fold"


def new_state(stack=25, num_opponents=2, small_blind=1, big_blind=2):
    return {
        "hole": [], "board": [], "street": "preflop",
        "pot": 0, "our_stack": int(stack),
        "num_opponents": num_opponents, "active_opponents": num_opponents,
        "folded": False, "all_in": False, "action_log": [],
        "hand_number": 0, "small_blind": int(small_blind),
        "big_blind": int(big_blind), "position": "OTHER",
        "table_size": num_opponents + 1,
        "hero_seat": 1,
        "small_blind_seat": 2,
        "big_blind_seat": 3,
        "first_to_act_seat": 1,
        "opponent_seats": [],
        "current_bet": 0,
        "our_committed": 0,
        "opponent_committed": [],
        "opponent_status": [],
        "hand_start_stack": int(stack),
        "last_bluff_hand": -999,
        "bluff_used_this_hand": False,
    }


def print_header(state):
    print()
    print(DIVIDER)
    print(f"  Hand {state['hand_number']} | {state['street'].upper()}")
    print(f"  Seats: You {state['hero_seat']} | SB {state['small_blind_seat']} | BB {state['big_blind_seat']} | First to act {state['first_to_act_seat']}")
    print(f"  Hole:  {' '.join(state['hole']) or 'none'}")
    print(f"  Board: {' '.join(state['board']) or 'none'}")
    print(f"  Pot: {state['pot']}   Stack: {state['our_stack']}   To call: {max(0, state['current_bet'] - state['our_committed'])}   Opponents left: {state['active_opponents']}")
    print(DIVIDER)


def print_decision(action, amount, notes, why):
    print()
    labels = {"FOLD": "FOLD", "CHECK": "CHECK",
              "CALL": f"CALL  {amount} chips",
              "RAISE": f"RAISE {amount} chips",
              "ALL-IN": f"ALL-IN  {amount} chips"}
    print(f"  >> {labels[action]}")
    print(f"     {why}")
    if notes:
        print(f"     {' / '.join(notes)}")
    print(DIVIDER)


def commit_hero(state, desired_total):
    desired_total = max(desired_total, state["our_committed"])
    delta = min(desired_total - state["our_committed"], state["our_stack"])
    state["our_stack"] -= delta
    state["pot"] += delta
    state["our_committed"] += delta
    return delta, state["our_committed"]


def commit_opponent(state, opp_index, desired_total):
    desired_total = max(desired_total, state["opponent_committed"][opp_index])
    delta = desired_total - state["opponent_committed"][opp_index]
    state["pot"] += delta
    state["opponent_committed"][opp_index] += delta
    return delta, state["opponent_committed"][opp_index]


def apply_blinds(state):
    state["pot"] = 0
    state["our_committed"] = 0
    state["opponent_committed"] = [0] * len(state["opponent_seats"])

    if state["hero_seat"] == state["small_blind_seat"]:
        commit_hero(state, state["small_blind"])
    elif state["hero_seat"] != state["small_blind_seat"]:
        sb_idx = state["opponent_seats"].index(state["small_blind_seat"]) if state["small_blind_seat"] in state["opponent_seats"] else None
        if sb_idx is not None:
            commit_opponent(state, sb_idx, state["small_blind"])

    if state["hero_seat"] == state["big_blind_seat"]:
        commit_hero(state, state["big_blind"])
    elif state["hero_seat"] != state["big_blind_seat"]:
        bb_idx = state["opponent_seats"].index(state["big_blind_seat"]) if state["big_blind_seat"] in state["opponent_seats"] else None
        if bb_idx is not None:
            commit_opponent(state, bb_idx, state["big_blind"])

    state["current_bet"] = state["big_blind"]


def collect_opponent_actions(state, big_blind):
    active = state["active_opponents"]
    if active == 0:
        return state["current_bet"], False

    status = state.get("opponent_status") or ["active"] * active
    if len(status) != active:
        status = ["active"] * active
    min_raise = big_blind
    starting_bet = state["current_bet"]
    did_raise = False
    pending = [i for i, s in enumerate(status) if s == "active"]

    while pending:
        i = pending.pop(0)
        if status[i] != "active":
            continue

        seat = state["opponent_seats"][i] if i < len(state["opponent_seats"]) else i + 1
        label = f"Opp {seat}" if active > 1 else f"Opponent {seat}"
        print()
        print(f"  {label}  (fold / call / check / raise / all-in)")
        if state["current_bet"] > 0:
            print(f"  Bet to match: {state['current_bet']}")
        raw = input(f"  {label} [call]: ").strip().lower() or "call"

        if raw in ("fold", "f"):
            status[i] = "folded"
            log(state, f"[{state['street'].upper()}] {label}: FOLD")
            print(f"  {label} folds.")
            continue

        if raw.startswith("all") or raw == "a":
            if state["all_in"] or state["our_stack"] <= 0:
                delta, _ = commit_opponent(state, i, state["current_bet"])
                print(f"  {label} calls{f' {delta}' if delta else ''}.")
            else:
                default = str(state["current_bet"]) if state["current_bet"] else "?"
                amt_str = input(f"  {label} all-in for how many chips? [{default}]: ").strip()
                amt = int(amt_str) if amt_str else (state["current_bet"] or 1)
                amt = max(amt, 1)
                _, total_committed = commit_opponent(state, i, amt)
                if total_committed > state["current_bet"]:
                    state["current_bet"] = total_committed
                    did_raise = True
                status[i] = "all-in"
                log(state, f"[{state['street'].upper()}] {label}: ALL-IN {amt}")
                print(f"  {label} all-in for {amt}.")
                if total_committed > state["current_bet"]:
                    pending = [j for j, s in enumerate(status) if s == "active" and j != i]
            continue

        if raw.startswith("r"):
            if state["all_in"] or state["our_stack"] <= 0:
                delta, _ = commit_opponent(state, i, state["current_bet"])
                log(state, f"[{state['street'].upper()}] {label}: CALL {delta}")
                print(f"  {label} calls{f' {delta}' if delta else ''}.")
            else:
                default_to = max(state["current_bet"] + min_raise, min_raise)
                amt_str = input(f"  {label} raised TO how many chips? [{default_to}]: ").strip()
                amt = int(amt_str) if amt_str else default_to
                amt = max(amt, state["current_bet"] + min_raise)
                _, total_committed = commit_opponent(state, i, amt)
                state["current_bet"] = total_committed
                did_raise = True
                log(state, f"[{state['street'].upper()}] {label}: RAISE to {amt}")
                print(f"  {label} raises to {amt}  (pot now {state['pot']}).")
                pending = [j for j, s in enumerate(status) if s == "active" and j != i]
            continue

        if raw in ("check", "ch"):
            if state["current_bet"] > state["opponent_committed"][i]:
                delta, _ = commit_opponent(state, i, state["current_bet"])
                log(state, f"[{state['street'].upper()}] {label}: CALL {delta}")
                print(f"  {label} calls{f' {delta}' if delta else ''}.")
            else:
                log(state, f"[{state['street'].upper()}] {label}: CHECK")
                print(f"  {label} checks.")
            continue

        delta, _ = commit_opponent(state, i, state["current_bet"])
        log(state, f"[{state['street'].upper()}] {label}: CALL {delta}")
        print(f"  {label} calls{f' {delta}' if delta else ''}.")

    folded = sum(1 for s in status if s == "folded")
    remaining = sum(1 for s in status if s != "folded")
    state["active_opponents"] = remaining
    state["opponent_status"] = status
    if folded:
        print(f"\n  {folded} opponent(s) folded. {remaining} still in.")

    return state["current_bet"], did_raise or state["current_bet"] > starting_bet


def play_street(state):
    bb = state["big_blind"]

    if state["street"] == "preflop" and state["pot"] == 0:
        print()
        print(DIVIDER)
        print(f"  Blinds:  SB = {state['small_blind']}   BB = {bb}")
        print(f"  Player order starts with seat {state['first_to_act_seat']}")
        if state["hero_seat"] == state["small_blind_seat"]:
            state["position"] = "SB"
        elif state["hero_seat"] == state["big_blind_seat"]:
            state["position"] = "BB"
        else:
            state["position"] = "OTHER"

        apply_blinds(state)

        if state["position"] == "SB":
            print(f"  You are the Small Blind. Already in for {state['small_blind']} chips.")
        elif state["position"] == "BB":
            print(f"  You are the Big Blind. Already in for {state['big_blind']} chips.")
        else:
            print(f"  You are not in the blinds. Min call = {bb}.")

        ans = input("  Did anyone raise before your turn? (y/n) [n]: ").strip().lower() or "n"
        if ans in ("y", "yes"):
            default_rt = bb * 3
            raised_to = int(input(f"  They raised TO how many chips? [{default_rt}]: ").strip() or default_rt)
            state["current_bet"] = max(state["current_bet"], raised_to)
            already_in = state["our_committed"]
            to_call = max(0, state["current_bet"] - already_in)
            log(state, f"[PREFLOP] Opponent raised to {raised_to}")
            print(f"  Facing raise. Costs you {to_call} to call.")
        print(DIVIDER)

    while True:
        to_call = max(0, state["current_bet"] - state["our_committed"])
        if state["active_opponents"] == 0:
            print(f"\n{DIVIDER}\n  All opponents folded - pot is yours!\n{DIVIDER}")
            return "end"

        if state["our_stack"] <= 0:
            state["all_in"] = True
            return "all-in"

        print_header(state)

        action, amount, notes, why = ai_decide(
            state,
            state["hole"], state["board"], state["active_opponents"],
            state["pot"], to_call, state["our_stack"], state["street"],
        )
        print_decision(action, amount, notes, why)

        slabel = state["street"].upper()

        if action == "FOLD":
            state["folded"] = True
            log(state, f"[{slabel}] FOLD")
            print("  Hand over - folded.\n")
            return "folded"

        elif action == "CHECK":
            log(state, f"[{slabel}] CHECK")
            to_call = max(0, state["current_bet"] - state["our_committed"])

        elif action == "CALL":
            delta, total_committed = commit_hero(state, state["current_bet"])
            log(state, f"[{slabel}] CALL {delta}")
            state["current_bet"] = max(state["current_bet"], total_committed)
            if state["our_stack"] <= 0:
                state["all_in"] = True
            to_call = max(0, state["current_bet"] - state["our_committed"])

        elif action == "RAISE":
            amount = max(amount, bb)
            delta, total_committed = commit_hero(state, amount)
            log(state, f"[{slabel}] RAISE {delta}")
            state["current_bet"] = max(state["current_bet"], total_committed)
            if state["our_stack"] <= 0:
                state["all_in"] = True
            to_call = max(0, state["current_bet"] - state["our_committed"])

        elif action == "ALL-IN":
            spent = state["our_stack"]
            state["pot"] += spent
            state["our_stack"] = 0
            state["our_committed"] += spent
            state["current_bet"] = max(state["current_bet"], state["our_committed"])
            state["all_in"] = True
            log(state, f"[{slabel}] ALL-IN {spent}")
            to_call = 0

        if state["active_opponents"] > 0:
            opp_raise, did_raise = collect_opponent_actions(state, bb)
            if did_raise:
                to_call = max(0, state["current_bet"] - state["our_committed"])
                if to_call > 0 and not state["all_in"]:
                    print(f"\n  Opponents raised to {opp_raise}. We owe {to_call} more.")
                    continue

        if state["all_in"]:
            return "all-in"

        if state["active_opponents"] == 0:
            print(f"\n{DIVIDER}\n  All opponents folded - pot is yours!\n{DIVIDER}")
            return "end"

        return "next"


def run_hand(gs):
    gs["hand_number"] += 1
    gs["board"] = []
    gs["street"] = "preflop"
    gs["folded"] = False
    gs["all_in"] = False
    gs["bluff_used_this_hand"] = False
    gs["action_log"] = []
    gs["pot"] = 0
    gs["position"] = "OTHER"
    gs["hand_start_stack"] = gs["our_stack"]

    print()
    print(DIVIDER)
    print(f"  Hand {gs['hand_number']}   Stack: {gs['our_stack']} chips")
    print(DIVIDER)

    total_players_default = gs["num_opponents"] + 1
    total_players = input(f"  Total players at table [{total_players_default}]: ").strip()
    gs["table_size"] = int(total_players) if total_players else total_players_default
    gs["num_opponents"] = max(0, gs["table_size"] - 1)
    gs["active_opponents"] = gs["num_opponents"]
    gs["opponent_status"] = ["active"] * gs["num_opponents"]

    hero_default = 1
    hero_seat = input(f"  Your seat number [{hero_default}]: ").strip()
    gs["hero_seat"] = wrap_seat(int(hero_seat) if hero_seat else hero_default, gs["table_size"])

    sb_default = 2 if gs["table_size"] >= 2 else 1
    sb_seat = input(f"  Small blind seat number [{sb_default}]: ").strip()
    gs["small_blind_seat"] = wrap_seat(int(sb_seat) if sb_seat else sb_default, gs["table_size"])

    bb_default = 3 if gs["table_size"] >= 3 else 1
    bb_seat = input(f"  Big blind seat number [{bb_default}]: ").strip()
    gs["big_blind_seat"] = wrap_seat(int(bb_seat) if bb_seat else bb_default, gs["table_size"])

    first_default = 1 if gs["table_size"] == 1 else wrap_seat(gs["hero_seat"] + 1, gs["table_size"])
    first_seat = input(f"  First player to act preflop seat number [{first_default}]: ").strip()
    gs["first_to_act_seat"] = wrap_seat(int(first_seat) if first_seat else first_default, gs["table_size"])

    gs["opponent_seats"] = ordered_opponent_seats(gs["table_size"], gs["hero_seat"], gs["first_to_act_seat"])

    print()
    print("  Card format:  rank + suit    e.g.  Ah  Td  9c  Ks  2h")
    gs["hole"] = ask_cards("Your 2 hole cards")

    start_betting_round(gs)

    street_idx = 0
    result = play_street(gs)

    while result == "next":
        street_idx += 1
        if street_idx >= len(streets):
            break
        gs["street"] = streets[street_idx]
        need = {1: 3, 2: 1, 3: 1}[street_idx]
        start_betting_round(gs)
        print(f"\n{DIVIDER}\n  {gs['street'].upper()}")
        while True:
            new_cards = ask_cards(f"Enter {need} board card(s)")
            all_known = gs["hole"] + gs["board"] + new_cards
            if len(set(all_known)) != len(all_known):
                print("    Duplicate card - re-enter.")
                continue
            gs["board"].extend(new_cards)
            break
        result = play_street(gs)

    if result == "all-in":
        print(f"\n{DIVIDER}\n  All-in - running out the board...")
        for si in range(street_idx + 1, len(streets)):
            if len(gs["board"]) >= 5:
                break
            gs["street"] = streets[si]
            need = {1: 3, 2: 1, 3: 1}.get(si, 1)
            new_cards = ask_cards(f"{gs['street'].upper()}: enter {need} card(s)")
            gs["board"].extend(new_cards)

    print()
    print(DIVIDER)
    print("  HAND SUMMARY")
    print(DIVIDER)

    if gs["folded"]:
        net = gs["our_stack"] - gs["hand_start_stack"]
        print(f"  Result: Folded")
        print(f"  Net result: {net:+} chips")
    else:
        if len(gs["hole"]) == 2 and len(gs["board"]) >= 3:
            print(f"  Final hand: {hand_name(best_of_7(gs['hole'] + gs['board']))}")
        payout = input("  Chips won from the pot [0]: ").strip()
        payout = max(0, int(payout) if payout else 0)
        if payout > 0:
            gs["our_stack"] += payout
            print(f"  Won {payout} chips!")
        net = gs["our_stack"] - gs["hand_start_stack"]
        print(f"  Stack: {gs['our_stack']}")
        print(f"  Net result: {net:+} chips")
    print()


def main():
    print()
    print("  Texas Hold'em Advisor")
    print(DIVIDER)

    s = input("  Starting stack [25]: ").strip()
    start_stack = int(s) if s else 25

    o = input("  Opponents at table [10]: ").strip()
    num_opp = int(o) if o else 10

    sb_in = input("  Small blind [1]: ").strip()
    sb = int(sb_in) if sb_in else 1

    bb_in = input("  Big blind [2]: ").strip()
    bb = int(bb_in) if bb_in else 2

    gs = new_state(stack=start_stack, num_opponents=num_opp, small_blind=sb, big_blind=bb)

    while True:
        print(f"\n  Stack: {gs['our_stack']} chips")
        cmd = input("  Play a hand? (y/n) [y]: ").strip().lower() or "y"
        if cmd in ("y", "yes"):
            if gs["our_stack"] <= 0:
                print("\n  Out of chips - game over.\n")
                break
            run_hand(gs)
        else:
            print("  Good game.\n")
            break


main()
