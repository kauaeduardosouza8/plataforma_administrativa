from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WindowRect:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class NormalizedWindowRect:
    x: float
    y: float
    width: float
    height: float

    def serialize(self) -> str:
        return ",".join(f"{value:.8f}" for value in (self.x, self.y, self.width, self.height))

    @classmethod
    def parse(cls, value: object) -> "NormalizedWindowRect | None":
        try:
            parts = [float(part) for part in str(value).split(",")]
        except (TypeError, ValueError):
            return None
        if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
            return None
        return cls(*parts)


def normalize_window_rect(rect: WindowRect, screen: WindowRect) -> NormalizedWindowRect:
    if screen.width <= 0 or screen.height <= 0:
        raise ValueError("A área disponível do monitor deve ser positiva")
    return NormalizedWindowRect(
        x=(rect.x - screen.x) / screen.width,
        y=(rect.y - screen.y) / screen.height,
        width=rect.width / screen.width,
        height=rect.height / screen.height,
    )


def fit_window_rect(
    rect: WindowRect,
    screen: WindowRect,
    *,
    minimum_width: int,
    minimum_height: int,
    margin: int = 12,
) -> WindowRect:
    usable_width = max(1, screen.width - (margin * 2))
    usable_height = max(1, screen.height - (margin * 2))
    effective_min_width = min(max(1, minimum_width), usable_width)
    effective_min_height = min(max(1, minimum_height), usable_height)
    width = min(max(rect.width, effective_min_width), usable_width)
    height = min(max(rect.height, effective_min_height), usable_height)
    minimum_x = screen.x + margin
    minimum_y = screen.y + margin
    maximum_x = screen.x + screen.width - width - margin
    maximum_y = screen.y + screen.height - height - margin
    x = min(max(rect.x, minimum_x), maximum_x)
    y = min(max(rect.y, minimum_y), maximum_y)
    return WindowRect(x=x, y=y, width=width, height=height)


def restore_window_rect(
    normalized: NormalizedWindowRect,
    screen: WindowRect,
    *,
    minimum_width: int,
    minimum_height: int,
    margin: int = 12,
) -> WindowRect:
    candidate = WindowRect(
        x=screen.x + round(normalized.x * screen.width),
        y=screen.y + round(normalized.y * screen.height),
        width=round(normalized.width * screen.width),
        height=round(normalized.height * screen.height),
    )
    return fit_window_rect(
        candidate,
        screen,
        minimum_width=minimum_width,
        minimum_height=minimum_height,
        margin=margin,
    )
