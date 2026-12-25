"""Damages a saved page in small ways and reports when a parser returns wrong data without failing."""

from brokenpage.checking import BaselineError, Report, Silent, SilentErrors, check
from brokenpage.damage import ALL, Damage, amounts, json_values, structure

__all__ = [
    "ALL",
    "BaselineError",
    "Damage",
    "Report",
    "Silent",
    "SilentErrors",
    "amounts",
    "check",
    "json_values",
    "structure",
]
