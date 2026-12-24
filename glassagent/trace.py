"""概念 4：事件账本（Event Ledger）。

Agent 的每一步都记成结构化事件：既能实时打印给人看，
也能落盘成 JSONL 事后复盘，这是「让黑盒变透明」的关键。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class Event:
    """一条不可变的运行记录。"""

    step: int
    kind: str
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EventLedger:
    """按时间顺序收集事件，并支持文本回放与 JSONL 导出。"""

    def __init__(self) -> None:
        self.events: list[Event] = []

    def record(self, step: int, kind: str, message: str, **data: Any) -> Event:
        event = Event(step=step, kind=kind, message=message, data=data)
        self.events.append(event)
        return event

    def replay(self) -> str:
        """输出人类可读的完整执行时间线。"""
        lines = [
            f"[{e.step:02d}] {e.kind.upper():<14} {e.message}" for e in self.events
        ]
        return "\n".join(lines) if lines else "(暂无事件)"

    def save_jsonl(self, path: str | Path) -> Path:
        """落盘为 JSON Lines，每行一条事件，方便用 jq 或脚本分析。"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            for event in self.events:
                handle.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")
        return target

    @classmethod
    def load_jsonl(cls, path: str | Path) -> EventLedger:
        """从 JSONL 文件还原账本，用于回放。"""
        ledger = cls()
        for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            data = json.loads(line)
            ledger.events.append(
                Event(
                    step=int(data["step"]),
                    kind=str(data["kind"]),
                    message=str(data["message"]),
                    data=data.get("data", {}),
                    timestamp=str(data.get("timestamp", "")),
                )
            )
        return ledger
