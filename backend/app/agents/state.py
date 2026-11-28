from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class BOSState(TypedDict, total=False):
    # input
    text: str
    channel: str
    preferred_language: str
    confirmed: bool
    command_id: str
    pre: dict                        # understanding done before the lock (runner._pre_understand)
    # understanding
    language: str
    normalized: str
    engine: str
    understanding: dict
    nlu_info: dict
    # plan + policy
    plan: list[dict]
    status: str                      # executed | answered | needs_confirmation | not_understood | not_allowed
    confirm: dict                    # {"reason":..., "missing": [...], "prompt_key": ...}
    # outputs (lists accumulate across agents)
    trace: Annotated[list, operator.add]
    cards: Annotated[list, operator.add]
    effects: Annotated[list, operator.add]
    replies: Annotated[list, operator.add]   # [(key, params)]
    kpis: dict
    reply_text: str
    reply_language: str
    extra: Any
