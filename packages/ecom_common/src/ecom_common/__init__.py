"""Thư viện nội bộ dùng chung cho các service.

Mỗi module tự import dependency của nó, nên service chỉ cần cài dependency
của đúng module nó dùng (ví dụ consumer chỉ dùng `redis_client`).
"""

__version__ = "0.1.0"
