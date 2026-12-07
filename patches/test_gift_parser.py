#!/usr/bin/env python3
import re

COMMAND = re.compile(
    r"^\s*/?gift\s+([A-Za-z0-9][A-Za-z0-9_.-]{0,79})(?:\s+([\s\S]*))?\s*$",
    re.IGNORECASE,
)

valid = {
    "gift PlushPepe-1 С любовью ❤️": ("PlushPepe-1", "С любовью ❤️"),
    "/gift Teddy Привет": ("Teddy", "Привет"),
    "gift Bear-1": ("Bear-1", None),
    "gift Ring-1 Для тебя": ("Ring-1", "Для тебя"),
    "gift Heart-1 ❤️": ("Heart-1", "❤️"),
    "GIFT Crown-1  Для тебя": ("Crown-1", "Для тебя"),
    "gift Bear-1 первая строка\nвторая строка": ("Bear-1", "первая строка\nвторая строка"),
}
invalid = ["gift", "gift  С любовью", "hello gift Bear-1", "/gift"]

for command, expected in valid.items():
    match = COMMAND.fullmatch(command)
    assert match, command
    assert (match.group(1), match.group(2)) == expected, (command, match.groups())
for command in invalid:
    assert not COMMAND.fullmatch(command), command

print(f"OK: {len(valid)} valid and {len(invalid)} invalid gift commands")
