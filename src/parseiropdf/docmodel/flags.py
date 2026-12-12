"""What verification reports: one doubtful spot in a document."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Flag:
    check: str                  # "accounting", "region", "second-reading", "correction-stale", ...
    document: str               # the file's name
    page: int | None            # 0-based page index, None when not on one page
    detail: str
    text: str = ""
    anchor: dict = field(default_factory=dict)   # {"table", "row", "cell"} where known

    def to_json(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in ("", {}, None) or k == "page"}

    @classmethod
    def from_json(cls, data: dict) -> "Flag":
        return cls(data["check"], data["document"], data.get("page"), data["detail"],
                   data.get("text", ""), data.get("anchor", {}))
