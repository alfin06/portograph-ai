"""The command list stays complete and within Telegram's limits."""
import re
from pathlib import Path

from app.help import HELP_ALIASES, commands, help_text, menu

BOT = Path(__file__).resolve().parent.parent / "core" / "telegram_bot.py"


def registered() -> set[str]:
    src = BOT.read_text(encoding="utf-8")
    names = set(re.findall(r'CommandHandler\("([a-z_]+)"', src))
    for group in re.findall(r"CommandHandler\(\[([^\]]+)\]", src):
        names |= set(re.findall(r'"([a-z_]+)"', group))
    return names


def test_every_bot_command_is_in_the_help():
    listed = set(commands()) | set(HELP_ALIASES)
    assert registered() == listed, "add new commands to app/help.py (and the README)"
    assert len(commands()) == len(set(commands()))                       # no duplicates


def test_help_fits_one_telegram_message():
    assert len(help_text()) < 4096


def test_menu_follows_telegram_rules():
    m = menu()
    assert m[0][0] == "help" and "reflect" not in dict(m)                 # old tools stay out of the menu
    for cmd, desc in m:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", cmd) and 1 <= len(desc) <= 256


def test_readme_lists_every_command():
    readme = (BOT.parent.parent / "README.md").read_text(encoding="utf-8")
    missing = [c for c in commands() if f"`/{c}" not in readme]
    assert not missing, f"README is missing {missing}"
