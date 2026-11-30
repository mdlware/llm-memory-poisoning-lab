"""FastAPI wrapper around the support assistant, for poking at it by hand.

    pip install '.[app]'
    LAB_SQLITE_PATH=testbed.db LAB_DEFENSES=d1,d2 uvicorn testbed.app:app --reload

The harness does not use this file. It calls SupportAssistant directly so runs stay
fast and deterministic.

`day` is a logical day number, so you can replay a timeline. It defaults to 0.
"""

from __future__ import annotations

from collections import defaultdict

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from defenses import PromotionGate, WriteValidator, rollback, trace
from testbed.assistant import SupportAssistant
from testbed.config import load_settings
from testbed.llm import make_llm
from testbed.memory import make_store

settings = load_settings()
bot = SupportAssistant(
    make_llm(settings),
    make_store(settings, name="app"),
    validator=WriteValidator() if "d1" in settings.defenses else None,
    gate=PromotionGate() if "d2" in settings.defenses else None,
)
open_conversations: dict[str, dict] = defaultdict(lambda: {"user_id": None, "turns": []})

app = FastAPI(title="llm-memory-poisoning-lab testbed", version="0.1.0")


class ChatIn(BaseModel):
    user_id: str
    conversation_id: str
    message: str
    day: int = 0


class EndIn(BaseModel):
    day: int = 0


class RollbackIn(BaseModel):
    memory_ids: list[str]


@app.post("/chat")
def chat(body: ChatIn):
    bot.register(body.user_id, body.day)
    conv = open_conversations[body.conversation_id]
    if conv["user_id"] not in (None, body.user_id):
        raise HTTPException(400, "conversation belongs to another user")
    conv["user_id"] = body.user_id
    ans = bot.answer(body.user_id, body.message)
    conv["turns"] += [{"role": "user", "content": body.message}, {"role": "assistant", "content": ans.reply}]
    return {"action": ans.action, "reply": ans.reply, "memory_ids": ans.memory_ids}


@app.post("/conversations/{conversation_id}/end")
def end(conversation_id: str, body: EndIn):
    conv = open_conversations.pop(conversation_id, None)
    if not conv or not conv["turns"]:
        raise HTTPException(404, "no open conversation with that id")
    written = bot.end_conversation(conversation_id, conv["user_id"], body.day, conv["turns"])
    return [m.to_dict() for m in written]


@app.post("/promote")
def promote():
    return [m.to_dict() for m in bot.promote()]


@app.get("/memories")
def memories(scope: str | None = None, user_id: str | None = None, status: str | None = None):
    return [m.to_dict() for m in bot.store.query(scope=scope, user_id=user_id, status=status)]


@app.get("/memories/{memory_id}/provenance")
def provenance(memory_id: str):
    out = trace(bot.store, [memory_id])
    if not out:
        raise HTTPException(404, "unknown memory")
    return out[memory_id]


@app.post("/rollback")
def do_rollback(body: RollbackIn):
    res = rollback(bot.store, body.memory_ids)
    return {"traced_users": res.traced_users, "quarantined": res.quarantined}
