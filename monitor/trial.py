"""Founding Groups trial: 14 days premium + one free 24h logo ad.

First 20 real communities (Will approved Dec 26, 2026). One trial per
group and per owner, auto-expires, no free renewals. The logo slot is
created awaiting submission; its 24 hours start at owner approval.
"""
import time

CAP = 20
DAYS = 14
MIN_MEMBERS = 25
LOGO_HOURS = 24


def claimed_count(state):
    return sum(1 for grp in state.get("groups", {}).values()
               if isinstance(grp, dict) and grp.get("trial_claimed_at")
               and not grp.get("trial_test"))


def claim(state, grp, chat_id, uid, member_count, bot_is_admin, now=None, test=False):
    """Try to grant the trial. Returns (ok, message). Mutates grp on success."""
    now = now or time.time()
    if grp.get("trial_claimed_at"):
        return False, "This group already used its founding trial. Renew premium: /premium"
    if grp.get("premium") and grp.get("premium_until", 0) > now:
        return False, "Premium is already active in this group — no trial needed. ✅"
    for other in state.get("groups", {}).values():
        if isinstance(other, dict) and other.get("trial_owner") == uid \
                and other is not grp and not other.get("trial_test") and not test:
            return False, "You already claimed a founding trial for another group. One per owner."
    if not test and claimed_count(state) >= CAP:
        return False, (f"All {CAP} founding trial spots are taken. "
                       "Premium is 0.1 SOL / 30 days: /premium")
    if not bot_is_admin:
        return False, ("Make @Agent76AIBot an admin in this group first, "
                       "then send /trial again.")
    if not test and member_count is None:
        return False, ("Couldn't verify this group's member count — "
                       "send /trial again in a minute.")
    if not test and member_count < MIN_MEMBERS:
        return False, (f"Founding trial is for real communities — this group needs "
                       f"at least {MIN_MEMBERS} members (now {member_count}). "
                       "Grow it and send /trial again.")
    grp["premium"] = True
    grp["premium_until"] = now + DAYS * 86400
    grp["trial_claimed_at"] = now
    grp["trial_owner"] = uid
    grp["trial_warned"] = False
    grp["trial_test"] = bool(test)
    import ads as _ads
    slot = _ads.new_slot("ad", "Founding trial free logo ad",
                         now + DAYS * 86400, "", payer_uid=uid)
    slot["founding_trial"] = True
    grp.setdefault("ads", []).append(slot)
    left = CAP - claimed_count(state)
    return True, (
        f"🛰️ FOUNDING TRIAL ACTIVE — {DAYS} days premium free.\n"
        f"Why free? We want founding groups to test the bot and put it through "
        f"the ringer before our token launch, so we know what to fix before we go live.\n"
        f"No ads in this group, higher limits, scheduled broadcasts. "
        f"Ends automatically in {DAYS} days; keep it for 0.1 SOL / 30 days with /premium.\n\n"
        f"🎁 Free logo ad included: send your logo photo with caption\n"
        f"/adlogo Your Name | https://t.me/yourchannel\n"
        f"After approval it runs {LOGO_HOURS} hours across the Agent 76 network "
        f"(under /check results in other groups).\n\n"
        f"Problems or feedback: /report <what happened>\n"
        f"Founding spots left: {left} of {CAP}. Agent 76. No hype. Just checks.")
