from typing import Callable, Dict, List

EventCallback = Callable[..., None]


class InternalEventBus:
    def __init__(self):
        self._subscribers: Dict[str, List[EventCallback]] = {}

    def on(self, event_name: str, callback: EventCallback) -> None:
        self._subscribers.setdefault(event_name, []).append(callback)

    async def emit(self, event_name: str, *args, **kwargs) -> None:
        for cb in self._subscribers.get(event_name, []):
            res = cb(*args, **kwargs)
            if hasattr(res, "__await__"):
                await res
