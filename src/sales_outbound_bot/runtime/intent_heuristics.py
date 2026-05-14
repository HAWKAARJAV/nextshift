"""Keyword-first intent routing. Only returns labels present in ``allowed`` for the current node."""

from __future__ import annotations

import re


def heuristic_intent(text: str, allowed: list[str]) -> str:
    lowered = text.lower()
    a = set(allowed)
    if not a:
        return "unclear"

    def want(label: str) -> bool:
        return label in a

    # --- time / availability (intro-style gates) ---
    if any(w in lowered for w in ("later", "busy", "bad time", "not a good time", "in a meeting")):
        if want("busy"):
            return "busy"
        if want("reschedule"):
            return "reschedule"

    # --- hard no ---
    if any(w in lowered for w in ("no thanks", "not interested", "remove me", "stop calling", "don't call")):
        if want("no"):
            return "no"
        if want("not_fit"):
            return "not_fit"
    if re.search(r"\bno\b", lowered) and len(lowered) < 80:
        if want("no"):
            return "no"
        if want("not_fit"):
            return "not_fit"

    # --- meeting commitment (offer / booking nodes) ---
    day_tokens = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "next week",
        "this week",
        "tomorrow",
    )
    has_day = any(d in lowered for d in day_tokens)
    booking_verbs = ("book it", "book this", "schedule it", "lock it in", "send the invite", "put it on", "calendar")
    if want("meeting_accept") and (
        any(v in lowered for v in booking_verbs)
        or (
            has_day
            and any(w in lowered for w in ("works", "work for me", "work for us", "perfect", "yes for", "do it"))
        )
    ):
        return "meeting_accept"
    if want("accept_slot") and (
        "@" in text
        or any(w in lowered for w in ("tuesday", "wednesday", "thursday", "invite", "calendar", "book"))
        or (has_day and any(w in lowered for w in ("works", "morning", "afternoon")))
    ):
        return "accept_slot"

    # --- competitor / existing stack ---
    vendor_names = (
        "hubspot",
        "salesforce",
        "pipedrive",
        "zoho",
        "dynamics",
        "microsoft crm",
        "sfdc",
    )
    if any(v in lowered for v in vendor_names) or ("crm" in lowered and any(
        p in lowered for p in ("already", "we use", "using", "have", "internally", "migrated")
    )):
        if want("competitor_stack"):
            return "competitor_stack"
        if want("already_using_crm"):
            return "already_using_crm"

    # --- pricing / budget / timing objections ---
    if any(w in lowered for w in ("pricing", "price point", "expensive", "too much money", "cost is")) or (
        "cost" in lowered and any(x in lowered for x in ("high", "lot", "steep"))
    ):
        if want("pricing_objection"):
            return "pricing_objection"
        if want("budget_objection") and any(w in lowered for w in ("budget", "afford", "cfo")):
            return "budget_objection"
    if any(w in lowered for w in ("budget", "can't afford", "no budget", "tight budget", "capex")):
        if want("budget_objection"):
            return "budget_objection"
    if any(w in lowered for w in ("timing", "wrong quarter", "next quarter", "not this year", "too early", "too late")):
        if want("timing_objection"):
            return "timing_objection"

    # --- procurement / not DM ---
    if any(w in lowered for w in ("procurement", "purchase order", "po ", "vendor portal", "rfp", "legal review")):
        if want("procurement_flow"):
            return "procurement_flow"
    if any(w in lowered for w in ("not the decision", "not my decision", "my manager", "run it by", "boss", "committee")):
        if want("not_decision_maker"):
            return "not_decision_maker"

    # --- callback ---
    if any(w in lowered for w in ("call me back", "callback", "ring me", "call later", "try me tomorrow")):
        if want("callback_request"):
            return "callback_request"

    # --- compliance / feature questions ---
    if any(w in lowered for w in ("soc 2", "soc2", "hipaa", "gdpr", "compliance", "security review", "infosec")):
        if want("compliance_question"):
            return "compliance_question"
    if any(w in lowered for w in ("integration", "api", "feature", "does it support", "connect to")):
        if want("feature_question"):
            return "feature_question"

    # --- hesitant / soft interest (before generic need_info) ---
    if any(w in lowered for w in ("maybe", "depends", "not sure", "could be", "tell me more about you", "what is this about")):
        if want("hesitant"):
            return "hesitant"

    # --- positive gates ---
    if any(w in lowered for w in ("yes", "sure", "okay", "go ahead", "have a minute", "quick minute")):
        if want("yes"):
            return "yes"
        if want("interested"):
            return "interested"

    # --- thanks / fit ---
    if any(w in lowered for w in ("thanks", "thank you", "great", "perfect", "appreciate")):
        if want("thanks"):
            return "thanks"
    if any(w in lowered for w in ("not a fit", "not for us", "wrong person", "bad fit")):
        if want("not_fit"):
            return "not_fit"

    # --- discovery ---
    if any(w in lowered for w in ("tell me more", "how does", "what does", "explain", "pricing page")):
        if want("need_info"):
            return "need_info"
    if want("interested") and any(w in lowered for w in ("interested", "looking", "evaluate", "pilot", "rollout")):
        return "interested"

    if any(w in lowered for w in ("talk to a human", "human agent", "real person", "speak to someone", "get me a person")):
        if want("escalate_request"):
            return "escalate_request"

    if want("unclear"):
        return "unclear"
    return sorted(a)[0]
