import time
import tiktoken

def current_time_ms() -> float:
    return time.time() * 1000

def count_tokens(text: str, model: str = "gpt-3.5-turbo") -> int:
    try:
        encoding = tiktoken.encoding_for_model(model)
        return len(encoding.encode(text))
    except Exception:
        # Fallback approximation: ~4 chars per token
        return len(text) // 4

class Timer:
    def __init__(self):
        self._start_time = None
        self._end_time = None

    def start(self):
        self._start_time = current_time_ms()
        return self

    def stop(self):
        self._end_time = current_time_ms()
        return self.duration

    @property
    def duration(self) -> float:
        if self._start_time is None:
            return 0.0
        end = self._end_time if self._end_time else current_time_ms()
        return end - self._start_time
