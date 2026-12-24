"""Chạy trước service (container agent-migrate): bảng của mình bằng Alembic, bảng checkpoint bằng LangGraph."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from agent_api.db import get_checkpointer


def main() -> None:
    command.upgrade(Config(str(Path("alembic.ini").resolve())), "head")
    get_checkpointer().setup()


if __name__ == "__main__":
    main()
