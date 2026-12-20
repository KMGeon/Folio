class StoreUnavailable(Exception):
    """DB에 닿을 수 없다 (연결 실패·시간 초과)."""


class StoreConflict(Exception):
    """유일·외래 키 규칙이 쓰기를 막았다."""
