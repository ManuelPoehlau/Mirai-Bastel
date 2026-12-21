"""AD-049: the skin program keys of the `AREA_SPEC` default. Tests written before it name a key by its short form
(5 / 8 / 9 / 10 / 11 / 12 / 14 / 15 values, `LookdevPass.program_key`); `area(key)` is the same configuration's key with
the LTC highlight - the full 15 values (the short key padded with False), `KEY_SPEC_SET` False, `AREA_SPEC` True."""

from __future__ import annotations

FULL = 15


def area(key) -> tuple:
    key = tuple(key)
    assert len(key) <= FULL, key
    return key + (False,) * (FULL - len(key)) + (False, True)


def short(key) -> tuple:
    """The inverse of `area` for a 17-value AREA_SPEC key: the full 15 values without their trailing False. An
    18- or 19-value key (AD-040 §15.17 / §15.18: a Stage-3 sample's `OCCLUSION` variant) names its frame's configuration."""
    key = tuple(key)
    if len(key) in (FULL + 3, FULL + 4) and key[FULL + 2]:  # OCCLUSION (§15.17), OCC_THICKNESS (§15.18)
        key = key[:FULL + 2]
    assert len(key) == FULL + 2 and key[-1] and not key[-2], key
    key = key[:FULL]
    while len(key) > 5 and not key[-1]:
        key = key[:-1]
    return key
