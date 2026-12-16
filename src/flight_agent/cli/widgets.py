import sys

from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.formatted_text import StyleAndTextTuples
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout.containers import HSplit, Window
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.layout import Layout
from prompt_toolkit.styles import Style

_PICKER_STYLE = Style.from_dict(
    {
        "border": "#565f89",
        "title": "#7aa2f7 bold",
        "hint": "#787c99",
        "search": "#c0caf5",
        "item": "#c0caf5",
        "item.selected": "bg:#3b4261 #ffffff bold",
        "item.current": "#9ece6a",
        "meta": "#787c99",
    }
)


def fuzzy_match(query: str, text: str) -> tuple[bool, int]:
    """Score-based subsequence and substring matcher (lower score is better)."""
    q = query.strip().lower()
    t = text.lower()
    if not q:
        return True, 0
    if q in t:
        idx = t.find(q)
        return True, idx
    qi = 0
    gaps = 0
    last_pos = -1
    for pos, ch in enumerate(t):
        if qi < len(q) and ch == q[qi]:
            if last_pos != -1:
                gaps += pos - last_pos - 1
            last_pos = pos
            qi += 1
    if qi == len(q):
        return True, 100 + gaps
    return False, 0


def can_use_tui_picker() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def pick_model_searchable(
    models: list[str],
    current_model: str,
    manual_choice: str,
) -> str | None:
    """Pi-style interactive searchable model selector backed by prompt_toolkit."""
    items = [*models, manual_choice]
    state: dict[str, int] = {"index": 0, "offset": 0}
    filtered: list[str] = list(items)
    if current_model in filtered:
        state["index"] = filtered.index(current_model)

    def _refilter(query: str) -> None:
        if not query.strip():
            filtered[:] = items
        else:
            scored: list[tuple[int, str]] = []
            for model in models:
                ok, score = fuzzy_match(query, model)
                if ok:
                    scored.append((score, model))
            scored.sort(key=lambda pair: (pair[0], pair[1]))
            filtered[:] = [name for _, name in scored]
            filtered.append(manual_choice)
        state["index"] = min(state["index"], max(0, len(filtered) - 1))
        if query.strip() and filtered:
            state["index"] = 0
        _sync_scroll()

    max_visible = 10

    def _sync_scroll() -> None:
        idx = state["index"]
        offset = state["offset"]
        if idx < offset:
            state["offset"] = idx
        elif idx >= offset + max_visible:
            state["offset"] = idx - max_visible + 1

    search_buffer = Buffer(on_text_changed=lambda buf: _refilter(buf.text))

    def _render_list() -> StyleAndTextTuples:
        fragments: StyleAndTextTuples = []
        if not filtered:
            fragments.append(("class:meta", "  No matching models\n"))
            return fragments
        start = state["offset"]
        end = min(len(filtered), start + max_visible)
        for idx in range(start, end):
            name = filtered[idx]
            selected = idx == state["index"]
            style = "class:item.selected" if selected else "class:item"
            prefix = " > " if selected else "   "
            suffix = "  (current)" if name == current_model else ""
            fragments.append((style, f"{prefix}{name}"))
            if suffix:
                fragments.append(
                    ("class:item.current" if not selected else style, suffix)
                )
            fragments.append(("", "\n"))
        return fragments

    def _render_footer() -> StyleAndTextTuples:
        matched_models = max(0, len(filtered) - 1)
        return [
            (
                "class:meta",
                f"  {matched_models}/{len(models)} models  |  Up/Down move  |  Enter select  |  Esc cancel",
            )
        ]

    kb = KeyBindings()

    @kb.add("up")
    @kb.add("c-p")
    def _up(_event: object) -> None:
        if filtered:
            state["index"] = (state["index"] - 1) % len(filtered)
            _sync_scroll()

    @kb.add("down")
    @kb.add("c-n")
    def _down(_event: object) -> None:
        if filtered:
            state["index"] = (state["index"] + 1) % len(filtered)
            _sync_scroll()

    @kb.add("pageup")
    def _page_up(_event: object) -> None:
        if filtered:
            state["index"] = max(0, state["index"] - max_visible)
            _sync_scroll()

    @kb.add("pagedown")
    def _page_down(_event: object) -> None:
        if filtered:
            state["index"] = min(len(filtered) - 1, state["index"] + max_visible)
            _sync_scroll()

    @kb.add("enter")
    def _select(event: object) -> None:
        app = event.app  # type: ignore[attr-defined]
        chosen = filtered[state["index"]] if filtered else None
        app.exit(result=chosen)

    @kb.add("escape")
    @kb.add("c-c")
    def _cancel(event: object) -> None:
        event.app.exit(result=None)  # type: ignore[attr-defined]

    layout = Layout(
        HSplit(
            [
                Window(
                    content=FormattedTextControl(
                        [
                            ("class:title", "Select Model "),
                            ("class:hint", "(type to filter)"),
                        ]
                    ),
                    height=1,
                ),
                Window(
                    content=BufferControl(buffer=search_buffer),
                    height=1,
                    style="class:search",
                ),
                Window(height=1, char="-", style="class:border"),
                Window(
                    content=FormattedTextControl(_render_list),
                    height=max_visible,
                    dont_extend_height=True,
                ),
                Window(height=1, char="-", style="class:border"),
                Window(content=FormattedTextControl(_render_footer), height=1),
            ]
        )
    )

    app: Application[str | None] = Application(
        layout=layout,
        key_bindings=kb,
        style=_PICKER_STYLE,
        full_screen=False,
        erase_when_done=True,
    )
    return app.run()
