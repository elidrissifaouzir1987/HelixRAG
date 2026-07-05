"""Fixture code Python — 2 fonctions top-level + 1 classe (test extracteur code)."""

import os
import sys


def add(a: int, b: int) -> int:
    """Somme deux entiers."""
    return a + b


def greet(name: str) -> str:
    return f"Bonjour {name}, cwd={os.getcwd()}, argv={sys.argv}"


class Calculator:
    """Additionneur cumulatif minimal."""

    def __init__(self) -> None:
        self.total = 0

    def add(self, value: int) -> int:
        self.total += value
        return self.total
