"""Palettes, fonts and semantic colors (states, risk levels)."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication


@dataclass(frozen=True)
class Palette:
    name: str
    surface: QColor  # pill / panel background (alpha applied from opacity)
    surface_alt: QColor  # inner cards, inputs
    border: QColor
    text: QColor
    text_dim: QColor
    hover: QColor
    shadow: QColor
    accent: QColor
    states: dict[str, QColor]
    risks: dict[str, QColor]

    def state(self, name: str) -> QColor:
        return self.states.get(name, self.states["idle"])

    def risk(self, name: str) -> QColor:
        return self.risks.get(name, self.risks["moderate"])


def _c(hex_: str, alpha: int = 255) -> QColor:
    c = QColor(hex_)
    c.setAlpha(alpha)
    return c


DARK = Palette(
    name="dark",
    surface=_c("#12141B"),
    surface_alt=_c("#1C1F29"),
    border=_c("#FFFFFF", 22),
    text=_c("#E7E9EE"),
    text_dim=_c("#9AA1AE"),
    hover=_c("#FFFFFF", 20),
    shadow=_c("#000000", 90),
    accent=_c("#2DD4BF"),
    states={
        "idle": _c("#94A3B8"),
        "listening": _c("#22D3EE"),
        "thinking": _c("#818CF8"),
        "observing": _c("#38BDF8"),
        "planning": _c("#A78BFA"),
        "executing": _c("#FB923C"),
        "speaking": _c("#34D399"),
        "waiting": _c("#FBBF24"),
        "paused": _c("#A1A1AA"),
        "error": _c("#F87171"),
    },
    risks={"low": _c("#22C55E"), "moderate": _c("#EAB308"), "high": _c("#F97316"), "critical": _c("#EF4444")},
)

LIGHT = Palette(
    name="light",
    surface=_c("#FBFBFD"),
    surface_alt=_c("#F0F1F5"),
    border=_c("#0F172A", 26),
    text=_c("#111827"),
    text_dim=_c("#5B6474"),
    hover=_c("#0F172A", 14),
    shadow=_c("#0F172A", 50),
    accent=_c("#0D9488"),
    states={
        "idle": _c("#64748B"),
        "listening": _c("#0891B2"),
        "thinking": _c("#4F46E5"),
        "observing": _c("#0284C7"),
        "planning": _c("#7C3AED"),
        "executing": _c("#EA580C"),
        "speaking": _c("#059669"),
        "waiting": _c("#D97706"),
        "paused": _c("#71717A"),
        "error": _c("#DC2626"),
    },
    risks={"low": _c("#16A34A"), "moderate": _c("#CA8A04"), "high": _c("#EA580C"), "critical": _c("#DC2626")},
)


def system_is_dark() -> bool:
    app = QGuiApplication.instance()
    if app is None:
        return True
    try:
        return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light
    except Exception:
        return True


def resolve(theme: str) -> Palette:
    if theme == "light":
        return LIGHT
    if theme == "dark":
        return DARK
    return DARK if system_is_dark() else LIGHT


FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Arial"]


def font(point_size: float = 9.5, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont()
    f.setFamilies(FONT_FAMILIES)
    f.setPointSizeF(point_size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def rgba(c: QColor) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})"
