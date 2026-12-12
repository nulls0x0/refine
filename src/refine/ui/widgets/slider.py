# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 nulls0x0
"""A slider with a value box. Textual has no slider.

Left/Right move one step, PageUp/PageDown five, Home/End to the ends; a click
or drag sets the nearest step. The value box beside it takes an exact value
between the steps, checked as it's typed: a valid value moves the slider (which
then sits between steps until moved); an invalid one is marked and never kept,
and leaving the box puts back the last valid value.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from decimal import Decimal

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Input


def snap(value: float, low: float, step: float) -> float:
    """``value`` on the step grid starting at ``low``, rounded to the step's decimals."""
    places = max(0, -Decimal(repr(step)).normalize().as_tuple().exponent)  # type: ignore[operator]
    return round(low + round((value - low) / step) * step, places + 2)


def step_from(value: float, low: float, high: float, step: float, steps: int) -> float:
    """``steps`` steps on from ``value`` (negative: back). A value between steps counts its next step as the first."""
    index = (value - low) / step
    on_a_step = abs(index - round(index)) < 1e-9
    base = round(index) if on_a_step else math.floor(index) if steps > 0 else math.ceil(index)
    return min(high, max(low, snap(low + (base + steps) * step, low, step)))


class Slider(Widget, can_focus=True):
    DEFAULT_CSS = """
    Slider { height: 1; width: 1fr; min-width: 8; }
    Slider:focus { background: $boost; }
    Slider:disabled { color: $text-disabled; }
    """
    BINDINGS = [
        Binding("left", "move(-1)", "Less", show=False), Binding("right", "move(1)", "More", show=False),
        Binding("pageup", "move(5)", show=False), Binding("pagedown", "move(-5)", show=False),
        Binding("home", "end(0)", show=False), Binding("end", "end(1)", show=False),
    ]
    value: reactive[float] = reactive(0.0)

    class Changed(Message):
        def __init__(self, slider: Slider, value: float) -> None:
            super().__init__()
            self.slider = slider
            self.value = value

        @property
        def control(self) -> Slider:
            return self.slider

    def __init__(self, low: float, high: float, step: float, value: float, *, id: str | None = None,  # noqa: A002
                 disabled: bool = False) -> None:
        super().__init__(id=id, disabled=disabled)
        self.low, self.high, self.step = low, high, step
        self.set_reactive(Slider.value, value)
        self._dragging = False

    def render(self) -> Text:
        width = max(2, self.size.width)
        span = self.high - self.low
        position = 0 if span <= 0 else round((self.value - self.low) / span * (width - 1))
        position = min(width - 1, max(0, position))
        text = Text()
        text.append("━" * position, style="bold" if self.has_focus else "")
        text.append("●", style="bold reverse" if self.has_focus else "bold")
        text.append("─" * (width - 1 - position), style="dim")
        return text

    def set_value(self, value: float, announce: bool = True) -> None:
        value = min(self.high, max(self.low, value))
        if value != self.value:
            self.value = value
            if announce:
                self.post_message(self.Changed(self, value))

    def action_move(self, steps: int) -> None:
        self.set_value(step_from(self.value, self.low, self.high, self.step, steps))

    def action_end(self, which: int) -> None:
        self.set_value(self.high if which else self.low)

    def _value_at(self, x: int) -> float:
        width = max(2, self.size.width)
        fraction = min(1.0, max(0.0, x / (width - 1)))
        return min(self.high, max(self.low, snap(self.low + fraction * (self.high - self.low), self.low, self.step)))

    def on_mouse_down(self, event: events.MouseDown) -> None:
        if self.disabled:
            return
        self.focus()
        self._dragging = True
        self.capture_mouse()
        self.set_value(self._value_at(event.x))

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self._dragging:
            self.set_value(self._value_at(event.x))

    def on_mouse_up(self, _event: events.MouseUp) -> None:
        if self._dragging:
            self._dragging = False
            self.release_mouse()


class SliderField(Horizontal):
    """A slider and its value box. ``check(text) -> (value, None) | (None, message)`` decides what's valid."""

    DEFAULT_CSS = """
    SliderField { height: 1; width: 1fr; }
    SliderField Input { width: 8; height: 1; border: none; padding: 0 1; margin: 0 0 0 1; }
    SliderField Input.-refused { color: $error; }
    """

    class Changed(Message):
        def __init__(self, field: SliderField, value: float) -> None:
            super().__init__()
            self.field = field
            self.value = value

        @property
        def control(self) -> SliderField:
            return self.field

    class Problem(Message):
        """The box holds something invalid (``message``), or nothing wrong any more (``""``)."""

        def __init__(self, field: SliderField, message: str) -> None:
            super().__init__()
            self.field = field
            self.message = message

        @property
        def control(self) -> SliderField:
            return self.field

    def __init__(self, low: float, high: float, step: float, precision: int, value: float,
                 check: Callable[[str], tuple[float | None, str | None]], *, id: str | None = None,  # noqa: A002
                 disabled: bool = False) -> None:
        super().__init__(id=id, disabled=disabled)
        self.low, self.high, self.step, self.precision = low, high, step, precision
        self.value = value
        self.check = check
        self._echo = False

    def text(self, value: float) -> str:
        return f"{value:.{self.precision}f}"

    def compose(self) -> ComposeResult:
        yield Slider(self.low, self.high, self.step, self.value)
        yield Input(self.text(self.value), restrict=r"[-0-9.]*", select_on_focus=False)

    @property
    def slider(self) -> Slider:
        return self.query_one(Slider)

    @property
    def box(self) -> Input:
        return self.query_one(Input)

    def on_slider_changed(self, event: Slider.Changed) -> None:
        event.stop()
        self.value = event.value
        self._echo = True
        self.box.value = self.text(event.value)
        self.box.remove_class("-refused")
        self.post_message(self.Problem(self, ""))
        self.post_message(self.Changed(self, event.value))

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()
        if self._echo:
            self._echo = False
            return
        value, message = self.check(event.value)
        if value is None:
            self.box.add_class("-refused")
            self.post_message(self.Problem(self, message or "not a number"))
            return
        self.box.remove_class("-refused")
        self.post_message(self.Problem(self, ""))
        if value != self.value:
            self.value = value
            self.slider.set_value(value, announce=False)
            self.post_message(self.Changed(self, value))

    def on_descendant_blur(self, event: events.DescendantBlur) -> None:
        if event.widget is self.box and self.box.has_class("-refused"):
            self._echo = True
            self.box.value = self.text(self.value)
            self.box.remove_class("-refused")
            self.post_message(self.Problem(self, ""))
