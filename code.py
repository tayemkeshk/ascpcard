import random
from itertools import combinations
from collections import Counter

ranks = "23456789TJQKA"
suits = "shdc"
rank_value = {r: i + 2 for i, r in enumerate(ranks)}
streets = ["preflop", "flop", "turn", "river"]
DIVIDER = "-" * 52


def make_deck():
    return [r + s for r in ranks for s in suits]

def clean_card(c):
    return c[0].upper() + c[1].lower()

def parse_cards(text):
    return [clean_card(p) for p in text.strip().split()]

def ask_cards(prompt):
    return parse_cards(input(f"  {prompt}: ").strip())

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


def ai_decide(hole, board, num_opponents, pot, to_call, our_stack, street):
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

    if street == "preflop":
        if top_card == 14:   bonus += 0.07 * discount; notes.append("Ace high")
        elif top_card == 13: bonus += 0.05 * discount; notes.append("King high")
        elif top_card == 12: bonus += 0.03 * discount; notes.append("Queen high")
        elif top_card == 11: bonus += 0.02 * discount; notes.append("Jack high")
        if is_suited:        bonus += 0.02 * discount; notes.append("Suited")
        if is_pair:          bonus += 0.05 * discount; notes.append("Pocket pair")
        if is_connected:     bonus += 0.01 * discount; notes.append("Connected")
    else:
        if is_pair:  bonus += 0.02 * discount; notes.append("Pocket pair")
        if is_suited: bonus += 0.01 * discount; notes.append("Suited")

    if board:
        notes.append(f"Have: {hand_name(best_of_7(hole + board))}")

    adj   = min(1.0, win + bonus)
    gap   = adj - pot_odds
    cheap = to_call > 0 and to_call <= our_stack * 0.06

    if to_call == 0:
        if adj > 0.65:
            amt = max(1, round(min(max(pot * 0.75, our_stack * 0.12), our_stack)))
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - betting for value"
        if adj > 0.48:
            amt = max(1, round(min(max(pot * 0.50, our_stack * 0.07), our_stack)))
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - solid hand, value bet"
        if adj > 0.38 and num_opponents <= 3:
            amt = max(1, round(min(max(pot * 0.35, our_stack * 0.05), our_stack)))
            return "RAISE", amt, notes, f"Win {int(adj*100)}% - applying pressure"
        return "CHECK", 0, notes, f"Win {int(adj*100)}% - weak hand vs {num_opponents} players, check"

    to_call_int = max(1, round(to_call))

    if our_stack <= to_call_int:
        if adj >= pot_odds - 0.03 or adj > 0.60:
            return "ALL-IN", int(our_stack), notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - worth going all-in"
        return "FOLD", 0, notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - not worth the stack"

    if cheap:
        if adj > 0.60:
            amt = max(1, round(min(to_call * 3, our_stack)))
            return "RAISE", amt, notes, f"Win {int(adj*100)}% and it's cheap - re-raise to {amt}"
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% - small bet, just call"

    if gap > 0.18 and adj > 0.60:
        amt = max(1, round(min(to_call * 3, our_stack)))
        return "RAISE", amt, notes, f"Win {int(adj*100)}% well above pot odds {int(pot_odds*100)}% - raise"
    if gap > -0.02:
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% >= pot odds {int(pot_odds*100)}% - call"
    if gap > -0.10 and is_pair and num_opponents <= 4:
        return "CALL", to_call_int, notes, f"Win {int(adj*100)}% vs pot odds {int(pot_odds*100)}% - pocket pair, call"
    return "FOLD", 0, notes, f"Win {int(adj*100)}% below pot odds {int(pot_odds*100)}% - fold"


def new_state(stack=25, num_opponents=2, small_blind=1, big_blind=2):
    return {
        "hole": [], "board": [], "street": "preflop",
        "pot": 0, "our_stack": int(stack),
        "num_opponents": num_opponents, "active_opponents": num_opponents,
        "folded": False, "all_in": False, "action_log": [],
        "hand_number": 0, "small_blind": int(small_blind),
        "big_blind": int(big_blind), "position": "OTHER",
    }


def print_header(state):
    print()
    print(DIVIDER)
    print(f"  Hand {state['hand_number']} | {state['street'].upper()}")
    print(f"  Hole:  {' '.join(state['hole']) or 'none'}")
    print(f"  Board: {' '.join(state['board']) or 'none'}")
    print(f"  Pot: {state['pot']}   Stack: {state['our_stack']}   Opponents left: {state['active_opponents']}")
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


def collect_opponent_actions(state, big_blind):
    active = state["active_opponents"]
    if active == 0:
        return 0

    status = ["active"] * active
    current_raise = 0
    min_raise = big_blind

    while True:
        to_act = [i for i, s in enumerate(status) if s == "active"]
        if not to_act:
            break
        raised_this_round = False

        for i in to_act:
            label = f"Opp {i+1}" if active > 1 else "Opponent"
            print()
            print(f"  {label}  (fold / call / check / raise / all-in)")
            if current_raise > 0:
                print(f"  Bet to match: {current_raise}")
            raw = input(f"  {label} [call]: ").strip().lower() or "call"

            if raw in ("fold", "f"):
                status[i] = "folded"
                log(state, f"[{state['street'].upper()}] {label}: FOLD")
                print(f"  {label} folds.")

            elif raw.startswith("all") or raw == "a":
                default = str(current_raise) if current_raise else "?"
                amt_str = input(f"  {label} all-in for how many chips? [{default}]: ").strip()
                amt = int(amt_str) if amt_str else (current_raise or 1)
                amt = max(amt, 1)
                if amt > current_raise:
                    current_raise = amt
                    raised_this_round = True
                state["pot"] += amt
                status[i] = "all-in"
                log(state, f"[{state['street'].upper()}] {label}: ALL-IN {amt}")
                print(f"  {label} all-in for {amt}.")

            elif raw.startswith("r"):
                default_to = max(current_raise + min_raise, min_raise)
                amt_str = input(f"  {label} raised TO how many chips? [{default_to}]: ").strip()
                amt = int(amt_str) if amt_str else default_to
                amt = max(amt, current_raise + min_raise)
                current_raise = amt
                state["pot"] += amt
                raised_this_round = True
                log(state, f"[{state['street'].upper()}] {label}: RAISE to {amt}")
                print(f"  {label} raises to {amt}  (pot now {state['pot']}).")

            elif raw in ("check", "ch"):
                log(state, f"[{state['street'].upper()}] {label}: CHECK")
                print(f"  {label} checks.")

            else:
                call_amt = current_raise if current_raise > 0 else 0
                if call_amt > 0:
                    state["pot"] += call_amt
                log(state, f"[{state['street'].upper()}] {label}: CALL {call_amt}")
                print(f"  {label} calls{f' {call_amt}' if call_amt else ''}.")

        if not raised_this_round:
            break

    folded = sum(1 for s in status if s == "folded")
    remaining = sum(1 for s in status if s != "folded")
    state["active_opponents"] = remaining
    if folded:
        print(f"\n  {folded} opponent(s) folded. {remaining} still in.")

    return current_raise


def play_street(state):
    to_call = 0
    bb = state["big_blind"]

    if state["street"] == "preflop" and state["pot"] == 0:
        sb = state["small_blind"]
        print()
        print(DIVIDER)
        print(f"  Blinds:  SB = {sb}   BB = {bb}")
        print("  Position:  1) Small Blind   2) Big Blind   3) Other")
        pos_choice = input("  > [3]: ").strip() or "3"

        if pos_choice == "1":
            state["position"] = "SB"
            state["our_stack"] -= sb
            state["pot"] = sb + bb
            to_call = bb - sb
            log(state, f"[PREFLOP] Posted SB {sb}")
            print(f"  Posted SB {sb}. Need {to_call} more to call BB.")
        elif pos_choice == "2":
            state["position"] = "BB"
            state["our_stack"] -= bb
            state["pot"] = sb + bb
            to_call = 0
            log(state, f"[PREFLOP] Posted BB {bb}")
            print(f"  Posted BB {bb}. Check unless someone raised.")
        else:
            state["position"] = "OTHER"
            state["pot"] = sb + bb
            to_call = bb
            log(state, f"[PREFLOP] Opponents posted blinds {sb}+{bb}")
            print(f"  Min call = {bb}.")

        ans = input("  Did anyone raise before your turn? (y/n) [n]: ").strip().lower() or "n"
        if ans in ("y", "yes"):
            default_rt = bb * 3
            raised_to = int(input(f"  They raised TO how many chips? [{default_rt}]: ").strip() or default_rt)
            already_in = sb if pos_choice == "1" else (bb if pos_choice == "2" else 0)
            to_call = max(0, raised_to - already_in)
            state["pot"] += raised_to
            log(state, f"[PREFLOP] Opponent raised to {raised_to}")
            print(f"  Facing raise. Costs you {to_call} to call.")
        print(DIVIDER)

    while True:
        if state["active_opponents"] == 0:
            print(f"\n{DIVIDER}\n  All opponents folded - pot is yours!\n{DIVIDER}")
            return "end"

        if state["our_stack"] <= 0:
            state["all_in"] = True
            return "all-in"

        print_header(state)

        action, amount, notes, why = ai_decide(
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
            to_call = 0

        elif action == "CALL":
            spent = min(amount, state["our_stack"])
            state["pot"] += spent
            state["our_stack"] -= spent
            log(state, f"[{slabel}] CALL {spent}")
            to_call = 0

        elif action == "RAISE":
            amount = max(amount, bb)
            spent = min(amount, state["our_stack"])
            state["pot"] += spent
            state["our_stack"] -= spent
            log(state, f"[{slabel}] RAISE {spent}")
            to_call = spent

        elif action == "ALL-IN":
            spent = state["our_stack"]
            state["pot"] += spent
            state["our_stack"] = 0
            state["all_in"] = True
            log(state, f"[{slabel}] ALL-IN {spent}")
            to_call = 0

        if state["all_in"]:
            return "all-in"

        if state["active_opponents"] > 0:
            opp_raise = collect_opponent_actions(state, bb)
            if opp_raise > 0:
                already_in = amount if action == "RAISE" else 0
                to_call = max(0, opp_raise - already_in)
                if to_call > 0:
                    print(f"\n  Opponents raised to {opp_raise}. We owe {to_call} more.")
                    continue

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
    gs["action_log"] = []
    gs["pot"] = 0
    gs["position"] = "OTHER"

    print()
    print(DIVIDER)
    print(f"  Hand {gs['hand_number']}   Stack: {gs['our_stack']} chips")
    print(DIVIDER)

    num_opp = input(f"  Opponents at table [{gs['num_opponents']}]: ").strip()
    gs["num_opponents"] = int(num_opp) if num_opp else gs["num_opponents"]
    gs["active_opponents"] = gs["num_opponents"]

    print()
    print("  Card format:  rank + suit    e.g.  Ah  Td  9c  Ks  2h")
    gs["hole"] = ask_cards("Your 2 hole cards")

    street_idx = 0
    result = play_street(gs)

    while result == "next":
        street_idx += 1
        if street_idx >= len(streets):
            break
        gs["street"] = streets[street_idx]
        need = {1: 3, 2: 1, 3: 1}[street_idx]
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
        print("  Result: Folded")
    else:
        if len(gs["hole"]) == 2 and len(gs["board"]) >= 3:
            print(f"  Final hand: {hand_name(best_of_7(gs['hole'] + gs['board']))}")
        won = (input("  Did we win the pot? (y/n) [n]: ").strip() or "n").lower() in ("y", "yes")
        if won:
            gs["our_stack"] += gs["pot"]
            print(f"  Won {gs['pot']} chips!  Stack: {gs['our_stack']}")
        else:
            print(f"  Stack: {gs['our_stack']}")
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
