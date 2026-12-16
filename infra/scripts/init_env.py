"""Create .env from .env.example with random secrets. Never overwrites an existing .env."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[2]
target = root / ".env"

if target.exists():
    print(".env already exists, leaving it unchanged")
else:
    lines = (root / ".env.example").read_text(encoding="utf-8").splitlines()
    filled = [
        line.replace("__GENERATE__", secrets.token_hex(24)) if not line.startswith("#") else line
        for line in lines
    ]
    target.write_text("\n".join(filled) + "\n", encoding="utf-8")
    print("Created .env with random secrets")
