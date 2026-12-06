import json
import os
import time
from typing import Dict

STATE_FILE = os.path.join(os.path.dirname(__file__), "bot_state.json")


class StateStore:
    def __init__(self, path: str = STATE_FILE):
        self.path = path
        self.data = {
            "ticket_counter": 0,
            "user_last_ticket": {},  # str(user_id): timestamp
        }
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        self.data.update(loaded)
            except Exception:
                pass

    def _save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def next_ticket_number(self) -> int:
        self.data["ticket_counter"] = int(self.data.get("ticket_counter", 0)) + 1
        self._save()
        return self.data["ticket_counter"]

    def check_cooldown(self, user_id: int, cooldown_seconds: int) -> int:
        """Возвращает оставшиеся секунды кулдауна или 0, если можно создавать тикет."""
        last_ts = float(self.data.get("user_last_ticket", {}).get(str(user_id), 0))
        elapsed = time.time() - last_ts
        if elapsed < cooldown_seconds:
            return int(cooldown_seconds - elapsed) + 1
        return 0

    def set_ticket_created(self, user_id: int) -> None:
        self.data.setdefault("user_last_ticket", {})[str(user_id)] = time.time()
        self._save()
