from __future__ import annotations

import uuid


class UuidRequestIdGenerator:
    def new_id(self) -> str:
        return uuid.uuid4().hex[:12]
