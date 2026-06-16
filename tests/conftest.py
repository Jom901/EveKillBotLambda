import os

# Set placeholder env vars before any module imports read them at module level.
os.environ.setdefault("DISCORD_PUBLIC_KEY", "a" * 64)
os.environ.setdefault("DISCORD_APP_ID", "123456789012345678")
