"""Match a name read off the score bar to a player on the scorecard.

The bar shortens names (VIJAY C., SIDDHARTHA.) and the card spells them out.
"""
import re


def norm(text):
    text = (text or "").upper().replace("_", " ")
    text = re.sub(r"[^A-Z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _edit(a, b):
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _score(query, candidate):
    q, c = norm(query), norm(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    qt, ct = q.split(), c.split()
    first = _edit(qt[0], ct[0])
    if first > 1 and not (ct[0].startswith(qt[0]) or qt[0].startswith(ct[0])):
        return 0.0
    if len(qt) == 1:
        return 0.75 if first <= 1 or c.startswith(q) or ct[0].startswith(q) else 0.0
    rest = 0
    for tok in qt[1:]:
        if any(other.startswith(tok) or tok.startswith(other) or _edit(tok, other) <= 1 for other in ct[1:]):
            rest += 1
        else:
            return 0.3
    return 0.95 if rest == len(qt) - 1 else 0.3


def match_player(text, people, margin=0.15):
    """The person this bar text names, or None when two players fit it equally."""
    ranked = sorted((( _score(text, p.name), p) for p in people), key=lambda row: row[0], reverse=True)
    if not ranked or ranked[0][0] < 0.7:
        return None
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < margin:
        return None
    return ranked[0][1]
