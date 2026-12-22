"""`operator send` and `operator inbox`: mail along one parent and child edge.

A person is the parent of each operator they start. The recipient's own
supervisor types its mail into its session. A person, who has no session,
reads theirs with `operator inbox`, and an operator may too.
"""
from __future__ import annotations

import os
import sys

from . import family

SEND_USAGE = 'Usage: operator send NAME "message"'
INBOX_USAGE = "Usage: operator inbox"


def send(rest: list[str]) -> int:
    from .entry import _bootstrap
    _bootstrap()
    import lineage
    import mail
    from custody import Agent
    from operators import HUMAN, all_operators, find
    from probes import utcnow
    if rest[:1] in (["-h"], ["--help"]):
        print(SEND_USAGE)
        return 0
    target, body = (rest[0].strip(), rest[1:]) if rest else ("", [])
    text = " ".join(body[1:] if body[:1] == ["--"] else body).strip()
    if not target or target.startswith("-") or not text:
        print(SEND_USAGE, file=sys.stderr)
        return 2
    if len(text) > mail.LIMIT:
        return family.refuse("send", f"a message may hold {mail.LIMIT} characters, "
                                     f"and this one holds {len(text)}.")
    record = None if target.casefold() == HUMAN else find(target)
    if record is None and target.casefold() != HUMAN:
        print(f"No operator '{target}'.", file=sys.stderr)
        return 1
    who = family.caller("send")
    if who is None:
        return 1
    me, my_name = ((who.record.id, who.record.name) if isinstance(who, Agent)
                   else (HUMAN, HUMAN))
    to, name = (record.id, record.name) if record else (HUMAN, HUMAN)
    records = all_operators() or []
    # A process the agent started may tell its own session something, and the
    # message names that process, since it is not the agent.
    own = isinstance(who, Agent) and to == me
    if not own and not lineage.may_message(me, to, records):
        return family.refuse("send", f"{name} is not your parent or your child, "
                                     "and mail goes only between those two.")
    relation = ("a process you started" if own else "an operator you started" if to == HUMAN
                else "your parent" if lineage.parents(records)[to] == me else "your child")
    try:
        sender = {}
        if own:
            import process_tree
            pid = process_tree.shell(process_tree.ancestry(os.getpid()) or [])
            sender = {"pid": pid, "image": process_tree.image(pid)}
        mail.post(to, {"from": me, "from_name": my_name, "to": to, "relation": relation,
                       "text": text, "sent": utcnow(), **sender})
    except OSError as exc:
        print(f"could not send: {exc}", file=sys.stderr)
        return 1
    print(f"sent to {name}")
    return 0


def inbox(rest: list[str]) -> int:
    from .entry import _bootstrap
    _bootstrap()
    import mail
    from custody import Agent
    from operators import HUMAN
    for arg in rest:
        if arg in ("-h", "--help"):
            print(INBOX_USAGE)
            return 0
        print(INBOX_USAGE, file=sys.stderr)
        return 2
    who = family.caller("inbox")
    if who is None:
        return 1
    me = who.record.id if isinstance(who, Agent) else HUMAN
    if me == HUMAN:
        # No supervisor puts back what a person's interrupted inbox claimed. A
        # claim under a minute old may be another inbox, still printing it.
        mail.requeue_stale(me, older_than=60)
    read = 0
    while (claimed := mail.take(me)) is not None:
        path, message = claimed
        print(f"{message['sent']}  {mail.line(message)}")
        mail.filed(path)
        read += 1
    if not read:
        print("No messages.")
    return 0


#: What the Message Log calls each state a message can be in.
STATUS = {"pending": "waiting", "delivering": "delivering", "delivered": "delivered"}


def log_rows() -> list:
    """Every message in this home, oldest first, as (row, detail): one line for
    the Message Log, and the whole message for when it is opened."""
    from .entry import _bootstrap
    _bootstrap()
    import mail
    from operators import all_operators
    names = {op.id: op.name for op in all_operators() or []}
    rows = []
    for recipient, state, message in mail.history():
        sender, to = names.get(message["from"], message["from"]), names.get(recipient, recipient)
        head = [f"From: {sender}", f"To: {to}", f"Sent: {message['sent']}",
                f"Status: {STATUS[state]}", ""]
        rows.append((f"{message['sent']}  {sender} -> {to}  {STATUS[state]}  "
                     f"{mail.flat(message['text'])}",
                     "\n".join([*head, *map(mail.flat, message["text"].splitlines())])))
    return rows
