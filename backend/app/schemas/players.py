from __future__ import annotations

from pydantic import BaseModel


class PlayerResponse(BaseModel):
    player_id: str
    source_names: list[str]


class PlayerDirectoryResponse(BaseModel):
    items: list[PlayerResponse]
    total_items: int
    limit: int
    offset: int
