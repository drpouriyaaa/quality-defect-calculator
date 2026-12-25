"""Acceptance sampling plans: ISO 2859-1 / ANSI-ASQ Z1.4.

Single sampling, normal inspection. Table I maps lot size + inspection
level to a code letter; Table II-A maps code letter + AQL to sample size
and accept/reject numbers, with the standard arrow rule.
"""

from __future__ import annotations

# Table I: (lot_min, lot_max, {level: code letter}); lot_max None = unbounded.
_CODE_LETTER_TABLE = [
    (2, 8,       {"I": "A", "II": "A", "III": "B", "S1": "A", "S2": "A", "S3": "A", "S4": "A"}),
    (9, 15,      {"I": "A", "II": "B", "III": "C", "S1": "A", "S2": "A", "S3": "A", "S4": "A"}),
    (16, 25,     {"I": "B", "II": "C", "III": "D", "S1": "A", "S2": "A", "S3": "B", "S4": "B"}),
    (26, 50,     {"I": "C", "II": "D", "III": "E", "S1": "A", "S2": "B", "S3": "B", "S4": "C"}),
    (51, 90,     {"I": "C", "II": "E", "III": "F", "S1": "B", "S2": "B", "S3": "C", "S4": "C"}),
    (91, 150,    {"I": "D", "II": "F", "III": "G", "S1": "B", "S2": "B", "S3": "C", "S4": "D"}),
    (151, 280,   {"I": "E", "II": "G", "III": "H", "S1": "B", "S2": "C", "S3": "D", "S4": "E"}),
    (281, 500,   {"I": "F", "II": "H", "III": "J", "S1": "B", "S2": "C", "S3": "D", "S4": "E"}),
    (501, 1200,  {"I": "G", "II": "J", "III": "K", "S1": "C", "S2": "C", "S3": "E", "S4": "F"}),
    (1201, 3200, {"I": "H", "II": "K", "III": "L", "S1": "C", "S2": "D", "S3": "E", "S4": "G"}),
    (3201, 10000,   {"I": "J", "II": "L", "III": "M", "S1": "C", "S2": "D", "S3": "F", "S4": "G"}),
    (10001, 35000,  {"I": "K", "II": "M", "III": "N", "S1": "C", "S2": "D", "S3": "F", "S4": "H"}),
    (35001, 150000, {"I": "L", "II": "N", "III": "P", "S1": "D", "S2": "E", "S3": "G", "S4": "J"}),
    (150001, 500000, {"I": "M", "II": "P", "III": "Q", "S1": "D", "S2": "E", "S3": "G", "S4": "J"}),
    (500001, None,  {"I": "N", "II": "Q", "III": "R", "S1": "D", "S2": "E", "S3": "H", "S4": "K"}),
]

SAMPLE_SIZES = {
    "A": 2, "B": 3, "C": 5, "D": 8, "E": 13, "F": 20, "G": 32, "H": 50,
    "J": 80, "K": 125, "L": 200, "M": 315, "N": 500, "P": 800,
    "Q": 1250, "R": 2000,
}
_CODE_ORDER = list(SAMPLE_SIZES)

AQL_VALUES = [0.065, 0.10, 0.15, 0.25, 0.40, 0.65, 1.0, 1.5, 2.5, 4.0, 6.5]

# Table II-A accept numbers; "down"/"up" are the standard arrows.
# Re is always Ac + 1 in this table.
_DOWN, _UP = "down", "up"
_ACCEPT_TABLE = {
    #          0.065 0.10  0.15  0.25  0.40  0.65  1.0   1.5   2.5   4.0   6.5
    "A": [_DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, 0],
    "B": [_DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, 0, _DOWN],
    "C": [_DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, 0, _DOWN, _DOWN],
    "D": [_DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, 0, _DOWN, _DOWN, 1],
    "E": [_DOWN, _DOWN, _DOWN, _DOWN, _DOWN, _DOWN, 0, _DOWN, _DOWN, 1, 2],
    "F": [_DOWN, _DOWN, _DOWN, _DOWN, _DOWN, 0, _DOWN, _DOWN, 1, 2, 3],
    "G": [_DOWN, _DOWN, _DOWN, _DOWN, 0, _DOWN, _DOWN, 1, 2, 3, 5],
    "H": [_DOWN, _DOWN, _DOWN, 0, _DOWN, _DOWN, 1, 2, 3, 5, 7],
    "J": [_DOWN, _DOWN, 0, _DOWN, _DOWN, 1, 2, 3, 5, 7, 10],
    "K": [_DOWN, 0, _DOWN, _DOWN, 1, 2, 3, 5, 7, 10, 14],
    "L": [0, _DOWN, _DOWN, 1, 2, 3, 5, 7, 10, 14, 21],
    "M": [_DOWN, _DOWN, 1, 2, 3, 5, 7, 10, 14, 21, _UP],
    "N": [_DOWN, 1, 2, 3, 5, 7, 10, 14, 21, _UP, _UP],
    "P": [1, 2, 3, 5, 7, 10, 14, 21, _UP, _UP, _UP],
    "Q": [2, 3, 5, 7, 10, 14, 21, _UP, _UP, _UP, _UP],
    "R": [3, 5, 7, 10, 14, 21, _UP, _UP, _UP, _UP, _UP],
}

LEVELS = ("I", "II", "III", "S1", "S2", "S3", "S4")


def code_letter(lot_size: int, level: str = "II") -> str:
    """Sample-size code letter for a lot size and inspection level."""
    if lot_size < 2:
        raise ValueError("lot_size must be at least 2")
    level = level.upper().replace("-", "")
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}")
    for lot_min, lot_max, letters in _CODE_LETTER_TABLE:
        if lot_min <= lot_size and (lot_max is None or lot_size <= lot_max):
            return letters[level]
    raise ValueError(f"no code letter for lot size {lot_size}")  # unreachable


def sampling_plan(lot_size: int, aql: float, level: str = "II") -> dict:
    """Single-sampling normal-inspection plan for a lot.

    Returns code letter, sample size, Ac and Re. Arrow cells resolve to
    the first plan in the arrow direction, adopting its sample size.
    If the sample size reaches the lot size, inspect 100% of the lot.
    """
    if aql not in AQL_VALUES:
        raise ValueError(f"aql must be one of {AQL_VALUES}")
    letter = code_letter(lot_size, level)
    column = AQL_VALUES.index(aql)
    index = _CODE_ORDER.index(letter)

    cell = _ACCEPT_TABLE[letter][column]
    resolved = letter
    if cell == _DOWN:
        for j in range(index + 1, len(_CODE_ORDER)):
            if isinstance(_ACCEPT_TABLE[_CODE_ORDER[j]][column], int):
                resolved = _CODE_ORDER[j]
                cell = _ACCEPT_TABLE[resolved][column]
                break
    elif cell == _UP:
        for j in range(index - 1, -1, -1):
            if isinstance(_ACCEPT_TABLE[_CODE_ORDER[j]][column], int):
                resolved = _CODE_ORDER[j]
                cell = _ACCEPT_TABLE[resolved][column]
                break
    if not isinstance(cell, int):
        raise ValueError("no sampling plan exists for this combination")

    sample_size = SAMPLE_SIZES[resolved]
    inspect_all = sample_size >= lot_size
    return {
        "lot_size": lot_size,
        "level": level.upper().replace("-", ""),
        "aql": aql,
        "code_letter": letter,
        "resolved_code_letter": resolved,
        "sample_size": lot_size if inspect_all else sample_size,
        "accept": cell,
        "reject": cell + 1,
        "inspect_all": inspect_all,
    }


def decide(plan: dict, defectives_found: int) -> str:
    """ACCEPT or REJECT a lot from the defectives found in the sample."""
    if defectives_found < 0:
        raise ValueError("defectives_found must not be negative")
    return "ACCEPT" if defectives_found <= plan["accept"] else "REJECT"
