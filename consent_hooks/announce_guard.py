#!/usr/bin/env python3
"""Stop hook (light set): send the turn back once when the reply only announces work.

Purpose: beginners often see a reply such as "これから確認します。" that ends the turn
without doing anything. When the final reply ends with that kind of announcement, or prints a
tool call as text, the agent is asked once per turn to do the work and report the result.
No model is called and no configuration is needed.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
from typing import Any, Dict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common  # noqa: E402

PREFIX = "[announce-check]"
CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
LEAKED_TOOL_CALL_RE = re.compile(r"<\s*/?\s*tool_call\s*>|<\s*function\s*=|<\s*parameter\s*=")
# The last sentence promises work the agent could have done in this turn.
ANNOUNCE_RE = re.compile(
    r"(?:確認|調査|修正|実行|作成|対応|検証|導入|インストール|再試行|取りかかり|取り掛かり|進め|調べ|試し|直し|見て?み|始め)"
    r"(?:し)?(?:てみ|てい|ていき|て参り)?ます[。！!]?$"
    r"|少々お待ちください[。！!]?$|お待ちください[。！!]?$"
)


def last_sentence(text: str) -> str:
    body = CODE_BLOCK_RE.sub("", text).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[。！!？?])|\n", body) if s.strip()]
    return sentences[-1] if sentences else ""


def decide(event: Dict[str, Any], final: str) -> Dict[str, Any]:
    if event.get("agent_id") or event.get("agent_type"):
        return {}
    if LEAKED_TOOL_CALL_RE.search(CODE_BLOCK_RE.sub("", final)):
        return {"decision": "block", "reason": PREFIX + " ツール呼び出しが本文として出力され、実行されていません。"
                "同じ操作をツールとして実行し、結果を確かめてから答えてください。"}
    if ANNOUNCE_RE.search(last_sentence(final)):
        return {"decision": "block", "reason": PREFIX + " 最終応答が、これから行う作業の予告で終わっています。"
                "予告した作業を今のターンで実行し、結果を確かめてから答えてください。"
                "本人の判断が必要で止まっている場合は、何を決めてほしいかをはっきり書いて終えてください。"}
    return {}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        print("{}")
        return
    if os.environ.get(common.ACTIVE_ENV) or not isinstance(event, dict):
        print("{}")
        return
    final = event.get("last_assistant_message") or ""
    if not final.strip():
        final = common.read_transcript(common.find_transcript(event), event.get("turn_id"))["turn_final"]
    output = decide(event, final)
    session, turn = str(event.get("session_id") or ""), str(event.get("turn_id") or "")
    if output and not common.take_budget(session, "announce:" + turn, 1):
        output = {}
    if output:
        common.log_event("announce_resumed", session)
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
