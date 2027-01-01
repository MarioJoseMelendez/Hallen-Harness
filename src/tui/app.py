"""Hallen TUI: animated menu, session cards, and a minimal chat with attachments."""

from __future__ import annotations

import asyncio
import argparse
import math
import os
import platform
import sys
import time
from pathlib import Path

from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Click
from textual.reactive import reactive
from textual.screen import ModalScreen, Screen
from textual.widget import Widget
from textual.widgets import Button, Input, ListItem, ListView, Markdown, OptionList, Select, Static
from textual.widgets.option_list import Option

from . import theme
from .clouds import FRAMES, FRAME_SECONDS, render_frame
from .logo import lockup
from .sessions import (
    WORK_ROOT,
    Session,
    attach_file,
    count_files,
    create_session,
    list_sessions,
    session_display_names,
)
from .settings import DEFAULT_MODE, TASKS_MODE, load_mode, runner_for_mode, save_mode
from .texture import (
    Canvas,
    card_wash,
    cover,
    gradient_text,
    mix,
    noise,
    ramp,
    shimmer_text,
    textured_rule,
)
from f003mm.utilities.providers import (
    ProviderConfig,
    provider_by_id,
    provider_options,
    save_provider,
    save_provider_api_key,
)
from f003mm.utilities.paths import setup_storage
from f003mm.utilities.settings import (
    configured_value,
    load_settings,
    onboarding_complete,
    save_secure_setting,
    save_settings,
)
from f003mm.utilities import updates as update_utilities
from f003mm.utilities.updates import UpdateInfo, check_for_update, installed_version

VERSION = installed_version()

NEW_PROVIDER_ID = "__new_provider__"


def fit(text: str, width: int) -> str:
    """Cut text to width, marking the cut with an ellipsis."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    return text[: max(0, width - 1)] + "…"


def plural(count: int, word: str) -> str:
    """'1 file' / '3 files'."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def workspace_label(session: Session) -> str:
    """Show the actual tools workspace without hiding custom locations."""
    if session.work_root != session.workspace:
        return str(session.work_root)
    return f"work/{session.id}"


class GradientRule(Widget):
    """A one-line gradient hairline with a moving grain."""

    DEFAULT_CSS = """
    GradientRule {
        height: 1;
    }
    """

    tick = reactive(0)

    def __init__(
        self,
        *,
        seed: int = 0,
        stops: tuple[str, ...] | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.seed = seed
        self.stops = stops or (
            theme.INK,
            theme.ROSE_DEEP,
            theme.ROSE,
            theme.ROSE_SOFT,
            theme.ROSE,
            theme.ROSE_DEEP,
            theme.INK,
        )

    def watch_tick(self) -> None:
        self.refresh()

    def on_mount(self) -> None:
        # A quiet drift: one step every 120 ms reads as a slow shimmer.
        self.set_interval(0.12, self._advance)

    def _advance(self) -> None:
        self.tick += 1

    def on_resize(self) -> None:
        self.refresh()

    def render(self) -> Text:
        width = self.size.width
        if width <= 0:
            return Text("")
        return textured_rule(width, self.stops, tick=self.tick, seed=self.seed)


class SessionCard(Widget):
    """One session drawn as a card: gradient border, dithered wash and aurora cover."""

    DEFAULT_CSS = """
    SessionCard {
        width: 1fr;
        height: 5;
    }
    """

    def __init__(self, session: Session | None, number: int, display_name: str | None = None) -> None:
        super().__init__()
        self.session = session
        self.number = number
        self.display_name = display_name
        digits = session.id.removeprefix("hallen-id") if session is not None else ""
        self.seed = int(digits) if digits.isdigit() else number * 7 + 3
        self.selected = False
        self.phase = 0.0
        self.flash = 0.0
        if session is None:
            self.files = self.attached = 0
        else:
            self.attached = count_files(session.attached)
            self.files = max(0, count_files(session.work_root) - self.attached)

    def set_selected(self, selected: bool) -> None:
        if selected != self.selected:
            self.selected = selected
            if selected:
                self.flash = 1.0
            self.refresh()

    def on_mount(self) -> None:
        # Covers breathe slowly; the selected border gets a lazy highlight sweep.
        self.set_interval(0.24, self._animate)

    def _animate(self) -> None:
        self.phase += 0.08
        self.flash = max(0.0, self.flash - 0.055)
        self.refresh()

    def on_resize(self) -> None:
        self.refresh()

    def render(self) -> Text:
        width = max(self.size.width, 48)
        height = 5
        selected = self.selected
        canvas = Canvas(width, height)

        border_stops = (
            (theme.ROSE_DEEP, theme.ROSE, theme.ROSE_SOFT, theme.ROSE, theme.ROSE_DEEP)
            if selected
            else ("#241a1f", "#3a2a31", "#4a3540", "#3a2a31", "#241a1f")
        )
        dash = "╌" if self.session is None else "─"

        for y in range(1, height - 1):
            for x in range(1, width - 1):
                canvas.cells[y][x][2] = card_wash(
                    x, y, width, self.seed, selected, phase=self.phase
                )

        head = (self.phase * 22.0) % (width + 28) - 14
        for x in range(width):
            t = x / max(1, width - 1)
            color = mix(ramp(border_stops, t), theme.INK, 0.10 * noise(x, 0, self.seed))
            if selected:
                glow = max(0.0, 1.0 - abs(x - head) / 8.0)
                color = mix(color, theme.ROSE_SOFT, 0.45 * glow + 0.22 * self.flash)
            if x == 0:
                top, bottom = "╭", "╰"
            elif x == width - 1:
                top, bottom = "╮", "╯"
            else:
                top = bottom = dash
            canvas.cells[0][x] = [top, color, ""]
            canvas.cells[height - 1][x] = [bottom, color, ""]

        for y in range(1, height - 1):
            t = 0.5 + (y - 2) * 0.18
            color = mix(ramp(border_stops, t), theme.INK, 0.10 * noise(0, y, self.seed))
            if selected:
                glow = 0.5 + 0.5 * math.sin(self.phase * 0.9 + y * 1.1)
                color = mix(color, theme.ROSE, 0.10 * glow)
            canvas.cells[y][0] = ["│", color, ""]
            canvas.cells[y][width - 1] = ["│", color, ""]

        accent = theme.ROSE if selected else theme.ROSE_DEEP
        title_color = theme.PAPER if selected else "#d9d0c7"
        muted = theme.MUTED if selected else "#7d746e"
        dim = "#6f6660" if selected else "#5c5551"

        canvas.put(1, 1, "▸" if selected else " ", accent)
        label = "+" if self.session is None else f"{self.number:02d}"
        canvas.put(2, 1, label, f"bold {accent}")

        show_cover = width >= 72
        text_column = 6
        text_width = width - 2 - text_column - (10 if show_cover else 0)

        if self.session is None:
            title = "New session"
            second = "create a fresh hallen-id workspace"
            third = "Hallen's tools act only inside it"
        else:
            session = self.session
            title = self.display_name or session.name or "session"
            second = session.id
            third = f"{plural(self.files, 'file')}  ·  {plural(self.attached, 'attachment')}"

        canvas.put(text_column, 1, fit(title, text_width), f"bold {title_color}")
        canvas.put(text_column, 2, fit(second, text_width), muted)
        canvas.put(text_column, 3, fit(third, text_width), dim)

        if show_cover:
            cover_x = width - 2 - 8 - 1
            fade = 0.0 if selected else 0.55
            for row, pairs in enumerate(
                cover(8, 3, self.seed, fade=fade, phase=self.phase)
            ):
                canvas.put_pairs(cover_x, 1 + row, pairs)

        return canvas.to_text()


class MenuScreen(Screen):
    """The welcome screen: pink clouds clear, the lockup appears, the menu opens."""

    BINDINGS = [Binding("q", "quit_app", "Quit")]

    def __init__(self) -> None:
        super().__init__()
        self.tick = 0
        self.rows = []
        self._timer = None

    def compose(self) -> ComposeResult:
        with Vertical(id="welcome"):
            yield Static(id="banner")
            with Vertical(id="menubox"):
                yield OptionList(
                    Option("Run", id="run"),
                    Option("Sessions", id="sessions"),
                    Option("Settings", id="settings"),
                    Option("Quit", id="quit"),
                    id="menu",
                )
            yield Static("", id="update-notice")
            yield Static("↑↓ move   enter select   q quit", id="hint")
        yield Static(f"Hallen · {VERSION}", id="corner")

    def on_mount(self) -> None:
        width = self.app.size.width or 80
        height = self.app.size.height or 30
        self.rows = lockup(width, height)
        self._paint()
        self.query_one("#menu", OptionList).display = False
        self.query_one("#hint", Static).display = False
        # The update callout is a conditional notification, not an empty
        # framed panel.  Keep it out of the layout until GitHub reports one.
        self.query_one("#update-notice", Static).display = False
        self._timer = self.set_interval(FRAME_SECONDS, self._advance)
        self._check_for_update()

    @work(thread=True, exclusive=True)
    def _check_for_update(self) -> None:
        info = check_for_update()
        self.app.call_from_thread(self._show_update, info)

    def _show_update(self, info: UpdateInfo | None) -> None:
        if info is None:
            return
        notice = self.query_one("#update-notice", Static)
        notice.update(Text.assemble(
            ("✦  ", f"bold {theme.ROSE_SOFT}"),
            ("update available  ", theme.PAPER),
            (f"{info.current} → {info.latest}", f"bold {theme.ROSE_SOFT}"),
            ("  ·  ", theme.MUTED),
            ("hallen --update", theme.ROSE),
        ))
        notice.display = True

    def _paint(self) -> None:
        self.query_one("#banner", Static).update(render_frame(self.rows, self.tick))

    def _advance(self) -> None:
        if self.tick >= FRAMES - 1:
            self._stop()
            return
        self.tick += 1
        self._paint()
        if self.tick >= FRAMES - 1:
            self._stop()
            self._reveal_menu()

    def _stop(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def _reveal_menu(self) -> None:
        menu = self.query_one("#menu", OptionList)
        menu.display = True
        self.query_one("#hint", Static).display = True
        menu.focus()
        self.set_timer(0.12, self.app.maybe_open_first_run)

    def on_key(self, event: events.Key) -> None:
        if self.tick >= FRAMES - 1:
            return
        event.stop()
        self.tick = FRAMES - 1
        self._paint()
        self._stop()
        self._reveal_menu()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        choice = event.option.id
        if choice == "run":
            self.app.new_session()
        elif choice == "sessions":
            self.app.show_sessions()
        elif choice == "settings":
            self.app.show_settings()
        elif choice == "quit":
            self.app.exit()

    def action_quit_app(self) -> None:
        self.app.exit()


class SettingsScreen(Screen):
    """Global Hallen execution settings."""

    BINDINGS = [Binding("escape", "back", "Back")]

    def compose(self) -> ComposeResult:
        preferences = load_settings()
        providers = provider_options() + [("New provider…", NEW_PROVIDER_ID)]
        provider_ids = {value for _, value in providers}
        selected_provider = preferences.get("provider_id") or providers[0][1]
        if selected_provider not in provider_ids or selected_provider == NEW_PROVIDER_ID:
            selected_provider = providers[0][1]
        provider = provider_by_id(selected_provider)
        api_key = provider.api_key if provider else ""
        model_value = preferences.get("model") or (provider.model if provider else "google:gemini-3.5-flash")
        if provider is not None and ":" in str(model_value):
            model_value = str(model_value).split(":", 1)[1]
        thinking_choices = thinking_options(provider.protocol if provider else "google", str(model_value))
        thinking_value = preferences.get("thinking")
        if thinking_value not in {value for _, value in thinking_choices}:
            thinking_value = thinking_choices[0][1]
        github_repo = configured_value(
            "github_repo",
            "HALLEN_GITHUB_REPO",
            default=update_utilities.GITHUB_REPOSITORY_URL,
        )
        github_token = configured_value(
            "github_token",
            "HALLEN_GITHUB_TOKEN",
            "GITHUB_TOKEN",
            "GH_TOKEN",
            secret=True,
        )
        tavily_key = configured_value("tavily_api_key", "TAVILY_API_KEY", secret=True)
        openalex_mailto = configured_value("openalex_mailto", "OPENALEX_MAILTO")
        with Vertical(id="settings-box"):
            yield Static(
                gradient_text("Settings", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True),
                id="settings-title",
            )
            yield GradientRule(id="settings-rule", seed=17)
            yield Static("Execution mode", id="settings-label")
            yield Select(
                [
                    ("Default", DEFAULT_MODE),
                    ("Tasks Segmentation (In Testing)", TASKS_MODE),
                ],
                value=load_mode(),
                id="execution-mode",
            )
            yield Static("Model provider", id="settings-model-label")
            yield Select(
                providers,
                value=selected_provider,
                id="settings-provider",
            )
            yield Static("API key", id="settings-api-key-label")
            with Horizontal(id="settings-api-key-field", classes="secret-field"):
                yield Input(
                    value=api_key,
                    placeholder="API key (optional)",
                    password=True,
                    id="settings-api-key",
                )
                yield Button("◉", id="settings-api-key-eye", classes="secret-eye settings-secret-eye", tooltip="Show API key")
            yield Static("Model", id="settings-model-field-label")
            yield Input(
                value=str(model_value),
                placeholder="provider:model or model name",
                id="settings-model",
            )
            yield Static("Thinking", id="settings-thinking-label")
            yield Select(
                thinking_choices,
                value=thinking_value,
                id="settings-thinking",
            )
            yield Static("Updates", classes="settings-section")
            yield Static("GitHub repository", classes="settings-field-label")
            yield Input(value=github_repo, placeholder="https://github.com/owner/repository", id="settings-github-repo")
            yield Static("GitHub token", classes="settings-field-label")
            with Horizontal(classes="secret-field"):
                yield Input(value=github_token, placeholder="optional for private releases", password=True, id="settings-github-token")
                yield Button("◉", id="settings-github-token-eye", classes="secret-eye settings-secret-eye", tooltip="Show GitHub token")
            yield Static("Research tools", classes="settings-section")
            yield Static("Tavily API key", classes="settings-field-label")
            with Horizontal(classes="secret-field"):
                yield Input(value=tavily_key, placeholder="optional web search key", password=True, id="settings-tavily-key")
                yield Button("◉", id="settings-tavily-key-eye", classes="secret-eye settings-secret-eye", tooltip="Show Tavily API key")
            yield Static("OpenAlex email", classes="settings-field-label")
            yield Input(value=openalex_mailto, placeholder="optional polite-pool email", id="settings-openalex-mailto")
            yield Static("Settings save automatically   esc back", id="settings-foot")
            yield Button("Version", id="settings-version", classes="settings-version")

    @on(Select.Changed, "#execution-mode")
    def _mode_changed(self, event: Select.Changed) -> None:
        if event.value in (DEFAULT_MODE, TASKS_MODE):
            save_mode(str(event.value))

    def _save_model_preferences(self) -> None:
        preferences = load_settings()
        provider = self.query_one("#settings-provider", Select).value
        preferences.update(
            {
                "onboarding_completed": True,
                "provider_id": None if provider is Select.BLANK else str(provider),
                "model": self.query_one("#settings-model", Input).value.strip(),
                "thinking": str(self.query_one("#settings-thinking", Select).value),
            }
        )
        save_settings(preferences)

    @on(Select.Changed, "#settings-provider")
    def _provider_changed(self, event: Select.Changed) -> None:
        if event.value == NEW_PROVIDER_ID:
            choices = provider_options()
            previous = load_settings().get("provider_id")
            if previous not in {value for _, value in choices}:
                previous = choices[0][1]
            self.query_one("#settings-provider", Select).value = previous
            self.app.push_screen(AddProviderScreen(), self._provider_added)
            return
        provider = provider_by_id(None if event.value is Select.BLANK else str(event.value))
        if provider is not None:
            self._mask_api_key()
            self.query_one("#settings-api-key", Input).value = provider.api_key
            self.query_one("#settings-model", Input).value = provider.model
            self._refresh_thinking(provider.protocol, provider.model)
        self._save_model_preferences()

    def _provider_added(self, provider: ProviderConfig | None) -> None:
        if provider is None:
            return
        selector = self.query_one("#settings-provider", Select)
        selector.set_options(provider_options() + [("New provider…", NEW_PROVIDER_ID)])
        selector.value = provider.id

    @on(Click, "#settings-api-key-field")
    def _secret_field_clicked(self, event: Click) -> None:
        self.query_one("#settings-api-key", Input).focus()

    def _mask_api_key(self) -> None:
        field = self.query_one("#settings-api-key", Input)
        eye = self.query_one("#settings-api-key-eye", Button)
        field.password = True
        eye.label = "◉"
        eye.tooltip = "Show API key"

    @on(Input.Submitted, "#settings-api-key")
    def _api_key_submitted(self, event: Input.Submitted) -> None:
        self._save_api_key(event.value)

    @on(Input.Blurred, "#settings-api-key")
    def _api_key_blurred(self, event: Input.Blurred) -> None:
        self._save_api_key(event.input.value)

    def _save_api_key(self, value: str) -> None:
        provider = self.query_one("#settings-provider", Select).value
        if provider is Select.BLANK:
            return
        try:
            save_provider_api_key(str(provider), value)
            self.app.notify("API key saved", timeout=2)
        except (OSError, RuntimeError, ValueError) as exc:
            self.app.notify(f"API key could not be saved:\n{exc}", severity="error", timeout=4)

    @on(Button.Pressed, ".settings-secret-eye")
    def _toggle_settings_api_key(self, event: Button.Pressed) -> None:
        field_ids = {
            "settings-api-key-eye": "#settings-api-key",
            "settings-github-token-eye": "#settings-github-token",
            "settings-tavily-key-eye": "#settings-tavily-key",
        }
        field = self.query_one(field_ids[event.button.id], Input)
        field.password = not field.password
        event.button.label = "◉" if field.password else "◌"
        event.button.tooltip = "Show API key" if field.password else "Hide API key"
        field.focus()

    def _save_integration_settings(self) -> None:
        preferences = load_settings()
        preferences["github_repo"] = self.query_one("#settings-github-repo", Input).value.strip()
        preferences["openalex_mailto"] = self.query_one("#settings-openalex-mailto", Input).value.strip()
        save_settings(preferences)
        save_secure_setting("github_token", self.query_one("#settings-github-token", Input).value)
        save_secure_setting("tavily_api_key", self.query_one("#settings-tavily-key", Input).value)

    @on(Input.Submitted, "#settings-github-repo, #settings-github-token, #settings-tavily-key, #settings-openalex-mailto")
    def _integration_submitted(self, event: Input.Submitted) -> None:
        try:
            self._save_integration_settings()
            self.app.notify("Settings saved", timeout=2)
        except (OSError, RuntimeError, ValueError) as exc:
            self.app.notify(f"Settings could not be saved:\n{exc}", severity="error", timeout=4)

    @on(Input.Blurred, "#settings-github-repo, #settings-github-token, #settings-tavily-key, #settings-openalex-mailto")
    def _integration_blurred(self, event: Input.Blurred) -> None:
        try:
            self._save_integration_settings()
        except (OSError, RuntimeError, ValueError) as exc:
            self.app.notify(f"Settings could not be saved:\n{exc}", severity="error", timeout=4)

    def _refresh_thinking(self, provider_type: str, model: str) -> None:
        thinking = self.query_one("#settings-thinking", Select)
        choices = thinking_options(provider_type, model)
        current = thinking.value
        thinking.set_options(choices)
        values = {value for _, value in choices}
        thinking.value = current if current in values else choices[0][1]

    @on(Input.Changed, "#settings-model")
    def _model_changed(self, event: Input.Changed) -> None:
        provider = provider_by_id(str(self.query_one("#settings-provider", Select).value))
        self._refresh_thinking(provider.protocol if provider else "google", event.value)
        self._save_model_preferences()

    @on(Select.Changed, "#settings-thinking")
    def _thinking_changed(self, event: Select.Changed) -> None:
        self._save_model_preferences()

    @on(Button.Pressed, "#settings-version")
    def _version_pressed(self) -> None:
        self.app.push_screen(VersionScreen())

    def action_back(self) -> None:
        self.app.pop_screen()


class VersionScreen(ModalScreen[None]):
    """A small modal with the version, Python and the installed worlds."""

    BINDINGS = [Binding("escape", "close", "Close"), Binding("enter", "close", "Close")]

    def compose(self) -> ComposeResult:
        repo = Path(__file__).resolve().parents[2]
        try:
            sessions_root = WORK_ROOT.relative_to(repo).as_posix()
        except ValueError:
            sessions_root = str(WORK_ROOT)

        worlds: list[str] = []
        for manifest in sorted((Path(__file__).resolve().parents[1] / "f003mm" / "worlds").glob("*/*.world")):
            try:
                data = tomllib.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, tomllib.TOMLDecodeError):
                continue
            worlds.append(f"world {data.get('name', manifest.stem)} · {data.get('description', '')}")

        with Vertical(id="versionbox"):
            yield Static(
                gradient_text("Hallen", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True),
                id="vtitle",
            )
            yield Static(f"version {VERSION}", classes="vbody")
            yield Static(f"python {platform.python_version()}", classes="vbody")
            yield Static(f"sessions {sessions_root}", classes="vbody")
            for line in worlds:
                yield Static(line, classes="vbody")
            yield Static("esc or enter to close", id="vhint")

    def action_close(self) -> None:
        self.dismiss()


def thinking_options(provider_type: str, model: str) -> list[tuple[str, str]]:
    """Expose only thinking controls known for the entered model family."""
    model_id = model.strip().lower()
    if provider_type == "openai-chat" and (
        "gpt-oss" in model_id or model_id.startswith(("o1", "o3", "o4"))
    ):
        return [("Provider default", "auto"), ("Low", "low"), ("Medium", "medium"), ("High", "high")]
    if provider_type == "openai-chat" and "nvidia/" in model_id:
        return [("Provider default", "auto"), ("Disabled", "none"), ("Enabled", "on")]
    return [("Provider default", "auto")]


class FirstRunScreen(ModalScreen[dict | None]):
    """Required first-run provider/model setup before the menu is available."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="first-run-dialog"):
            yield Static(gradient_text("Welcome to Hallen", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True))
            yield GradientRule(id="first-run-rule", seed=19)
            yield Static("Choose the provider Hallen will use for new sessions.", classes="dialog-hint")
            yield Static("Provider", classes="field-label")
            with Horizontal(id="first-run-provider-field"):
                yield Static("NVIDIA", id="first-run-provider-display")
                yield Select(
                    [("NVIDIA", "nvidia"), ("OpenAI", "openai"), ("Anthropic", "anthropic"),
                     ("Groq", "groq"), ("Grok", "grok"), ("OpenRouter", "openrouter"), ("Google", "google")],
                    value="nvidia",
                    id="first-run-provider",
                )
            yield Static("API key", classes="field-label")
            with Horizontal(classes="secret-field"):
                yield Input(placeholder="Enter API key", password=True, id="first-run-key")
                yield Button("◉", id="first-run-key-eye", classes="secret-eye", tooltip="Show API key")
            yield Static("An API key is required to continue.", classes="dialog-disclaimer")
            yield Static("", id="first-run-error")
            yield Static("↑↓ choose   enter continue   esc cancel", classes="dialog-foot")

    def on_mount(self) -> None:
        self.query_one("#first-run-provider", Select).focus()

    def _error(self, message: str) -> None:
        self.query_one("#first-run-error", Static).update(Text(message, style=theme.ERROR))

    @on(Select.Changed, "#first-run-provider")
    def _provider_changed(self, event: Select.Changed) -> None:
        labels = {
            "nvidia": "NVIDIA", "openai": "OpenAI", "anthropic": "Anthropic",
            "groq": "Groq", "grok": "Grok", "openrouter": "OpenRouter", "google": "Google",
        }
        self.query_one("#first-run-provider-display", Static).update(labels.get(str(event.value), "Provider"))
        self.query_one("#first-run-key", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._finish()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _finish(self) -> None:
        provider_id = str(self.query_one("#first-run-provider", Select).value)
        api_key = self.query_one("#first-run-key", Input).value.strip()
        if not api_key:
            self._error("API key is required to continue.")
            return
        try:
            save_provider_api_key(provider_id, api_key)
        except (OSError, RuntimeError, ValueError) as exc:
            self._error(f"API key could not be saved:\n{exc}")
            return
        self.dismiss({
            "onboarding_completed": True,
            "provider_id": provider_id,
        })

    @on(Button.Pressed, "#first-run-key-eye")
    def _toggle_first_run_key(self, event: Button.Pressed) -> None:
        field = self.query_one("#first-run-key", Input)
        field.password = not field.password
        event.button.label = "◉" if field.password else "◌"
        event.button.tooltip = "Show API key" if field.password else "Hide API key"
        field.focus()


class AddProviderScreen(ModalScreen[ProviderConfig | None]):
    """Form for an OpenAI-compatible provider."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="provider-dialog"):
            yield Static(gradient_text("Add provider", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True))
            yield Static("Provider type", classes="field-label")
            yield Select(
                [("OpenAI-compatible", "openai-chat"), ("Google Gemini", "google"), ("Anthropic Claude", "anthropic")],
                value="openai-chat",
                id="provider-type",
            )
            yield Static("Provider name", classes="field-label")
            yield Input(placeholder="display name, e.g. Local Ollama", id="provider-name")
            yield Static("Base URL", classes="field-label")
            yield Input(placeholder="base URL, e.g. http://localhost:11434/v1", id="provider-url")
            yield Static("", id="provider-error")
            yield Static("enter save   esc cancel", classes="dialog-foot")

    def on_mount(self) -> None:
        self.query_one("#provider-name", Input).focus()

    def _error(self, message: str) -> None:
        self.query_one("#provider-error", Static).update(Text(message, style=theme.ERROR))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        name = self.query_one("#provider-name", Input).value.strip()
        base_url = self.query_one("#provider-url", Input).value.strip()
        protocol = str(self.query_one("#provider-type", Select).value)
        try:
            provider = save_provider(ProviderConfig("", name, "default", base_url, "", protocol))
        except (OSError, RuntimeError, ValueError) as exc:
            self._error(str(exc))
            return
        self.dismiss(provider)

    def action_cancel(self) -> None:
        self.dismiss(None)


class SessionScreen(ModalScreen[Session | None]):
    """Ask for a session name and the independent tools workspace."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="session-dialog"):
            yield Static(
                gradient_text("New session", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True),
                id="dialog-title",
            )
            yield GradientRule(id="dialog-rule", seed=7)
            yield Static("Choose where Hallen may work. Conversation stays with the session.", classes="dialog-hint")
            with Vertical(id="name-field"):
                yield Input(placeholder="name, e.g. ventas-audit", id="session-name", compact=True)
            yield Static("Workspace", classes="field-label")
            yield Select(
                [("Default", "default"), ("Choose folder…", "custom")],
                value="default",
                id="session-workspace",
            )
            yield Input(
                placeholder="absolute folder path, e.g. C:\\Projects\\ventas",
                id="session-workspace-path",
            )
            yield Static(self._preview("", "Default"), id="session-preview")
            yield Static("", id="session-error")
            yield Static("names can repeat   enter create   esc cancel", classes="dialog-foot")

    def on_mount(self) -> None:
        self._phase = 0.0
        self.query_one("#session-workspace-path", Input).display = False
        self.query_one("#session-name", Input).focus()
        self._breathe()
        self.set_interval(0.12, self._breathe)

    def _breathe(self) -> None:
        """Slowly breathe the rose frame between deep and bright rose."""
        self._phase += 0.06
        glow = 0.5 + 0.5 * math.sin(self._phase)
        color = mix(theme.ROSE_DEEP, theme.ROSE, 0.35 + 0.65 * glow)
        self.query_one("#session-dialog").styles.border = ("round", color)

    def _preview(self, value: str, workspace: str) -> Text:
        name = fit(value.strip() or "…", 42)
        return Text.assemble(
            ("workspace  ", theme.ROSE_DEEP),
            (fit(workspace, 42), theme.MUTED),
            ("\n"),
            ("name       ", theme.ROSE_DEEP),
            (name, f"bold {theme.ROSE}"),
        )

    def _error(self, message: str) -> None:
        self.query_one("#session-error", Static).update(Text(message, style=theme.ERROR))

    @on(Input.Changed, "#session-name")
    def _changed(self, event: Input.Changed) -> None:
        self._paint_preview(event.value)

    def _paint_preview(self, name: str | None = None) -> None:
        workspace = self.query_one("#session-workspace", Select).value
        if workspace == "custom":
            workspace = self.query_one("#session-workspace-path", Input).value.strip() or "Choose folder…"
        self.query_one("#session-preview", Static).update(self._preview(name or "", str(workspace)))

    @on(Select.Changed, "#session-workspace")
    def _workspace_changed(self, event: Select.Changed) -> None:
        path = self.query_one("#session-workspace-path", Input)
        custom = event.value == "custom"
        path.display = custom
        self._paint_preview(self.query_one("#session-name", Input).value)
        (path if custom else self.query_one("#session-name", Input)).focus()

    @on(Input.Changed, "#session-workspace-path")
    def _workspace_path_changed(self, event: Input.Changed) -> None:
        self._paint_preview(self.query_one("#session-name", Input).value)

    @on(Input.Submitted, "#session-name")
    @on(Input.Submitted, "#session-workspace-path")
    def _submitted(self, event: Input.Submitted) -> None:
        name = self.query_one("#session-name", Input).value.strip()
        if not name:
            self._error("Give the session a name.")
            return
        selected = self.query_one("#session-workspace", Select).value
        workdir: Path | None = None
        if selected == "custom":
            raw_path = self.query_one("#session-workspace-path", Input).value.strip()
            if not raw_path:
                self._error("Choose a workspace folder.")
                return
            workdir = Path(raw_path).expanduser()
            if workdir.exists() and not workdir.is_dir():
                self._error("Workspace must be a folder.")
                return
        try:
            session = create_session(name, workdir=workdir)
        except (OSError, ValueError) as exc:
            self._error(str(exc))
            return
        self.dismiss(session)

    def action_cancel(self) -> None:
        self.dismiss(None)


class OpeningScreen(Screen):
    """A short, animated hand-off while the session's agent is prepared."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.tick = 0
        self.started_at = time.monotonic()

    def compose(self) -> ComposeResult:
        with Vertical(id="opening"):
            yield Static(
                gradient_text("HALLEN", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True),
                id="opening-brand",
            )
            yield Static(self.session.name or "session", id="opening-name")
            with Horizontal(id="opening-rule-row"):
                yield GradientRule(id="opening-rule", seed=13)
            yield Static("", id="opening-status")
            yield Static(self.session.id, id="opening-id")

    def on_mount(self) -> None:
        self._beat()
        self.set_interval(0.1, self._beat)
        self._open()

    def _beat(self) -> None:
        self.tick += 1
        frame = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"[self.tick % 10]
        elapsed = time.monotonic() - self.started_at
        self.query_one("#opening-status", Static).update(
            shimmer_text(f"{frame}  opening session  ·  {elapsed:.1f}s", self.tick)
        )

    @work(thread=True, exclusive=True)
    def _open(self) -> None:
        try:
            # Configure the workspace only.  The model client must be created
            # inside the asyncio loop that performs the request.
            self.app.prepare_session(self.session)
            agent = None
            error = None
        except Exception as exc:
            agent, error = None, str(exc)
        self.app.call_from_thread(self._done, agent, error)

    def _done(self, agent, error: str | None) -> None:
        remaining = max(0.0, 0.55 - (time.monotonic() - self.started_at))
        if remaining:
            self.set_timer(remaining, lambda: self._finish(agent, error))
        else:
            self._finish(agent, error)

    def _finish(self, agent, error: str | None) -> None:
        if error is not None:
            self.app.pop_screen()
            self.app.notify(f"cannot open session: {error}", severity="error", timeout=5)
        else:
            self.app.switch_screen(ChatScreen(self.session, agent))


class SessionsScreen(Screen):
    """The session cards: one gradient box per session, plus a new-session card."""

    BINDINGS = [
        Binding("escape", "back", "Back"),
        Binding("n", "new_session", "New"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.cards: list[SessionCard] = []
        self._stale = False

    def compose(self) -> ComposeResult:
        with Vertical(id="sessions-box"):
            with Horizontal(id="sessions-top"):
                yield Static(self._brand(), id="sessions-brand")
                yield Static("", id="sessions-count")
            yield GradientRule(id="sessions-rule", seed=5)
            yield Static("", id="sessions-empty")
            yield ListView(id="sessions-list")
            yield Static(
                "↑↓ move   enter open   n new session   esc back",
                id="sessions-hint",
            )

    def _brand(self) -> Text:
        brand = gradient_text("HALLEN", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True)
        brand.append("   sessions", style=theme.MUTED)
        return brand

    async def on_mount(self) -> None:
        await self._fill()

    async def _fill(self) -> None:
        sessions = list_sessions()
        view = self.query_one("#sessions-list", ListView)
        await view.clear()
        self.cards = []
        items: list[ListItem] = []
        display_names = session_display_names(sessions)
        for position, session in enumerate(sessions, start=1):
            card = SessionCard(session, position, display_names.get(session.id))
            self.cards.append(card)
            items.append(ListItem(card))
        new_card = SessionCard(None, len(sessions) + 1)
        self.cards.append(new_card)
        items.append(ListItem(new_card))
        await view.extend(items)
        self.query_one("#sessions-count", Static).update(
            Text(plural(len(sessions), "session"), style=theme.MUTED)
        )
        empty = self.query_one("#sessions-empty", Static)
        if sessions:
            empty.display = False
        else:
            empty.display = True
            empty.update(Text("No sessions yet. Run creates the first one.", style=theme.MUTED))
        view.index = 0
        self._select(0)

    def _select(self, index: int | None) -> None:
        for position, card in enumerate(self.cards):
            card.set_selected(position == index)

    @on(ListView.Highlighted, "#sessions-list")
    def _highlighted(self, event: ListView.Highlighted) -> None:
        self._select(event.list_view.index)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.index is None or not 0 <= event.index < len(self.cards):
            return
        card = self.cards[event.index]
        if card.session is None:
            self.action_new_session()
        else:
            self.app.open_session(card.session)

    def action_new_session(self) -> None:
        self.app.push_screen(SessionScreen(), self._named)

    def _named(self, session: Session | None) -> None:
        if session is not None:
            self.app.open_session(session)

    def action_back(self) -> None:
        self.app.pop_screen()

    def on_screen_suspend(self) -> None:
        self._stale = True

    async def on_screen_resume(self) -> None:
        if self._stale:
            self._stale = False
            await self._fill()


class ChatScreen(Screen):
    """Minimal chat: gradient rules, rose user bar, markdown answers, [/attach]."""

    BINDINGS = [Binding("escape", "back", "Back")]

    def __init__(self, session: Session, agent) -> None:
        super().__init__()
        self.session = session
        self.agent = agent
        self.pending: list[str] = []
        self.busy = False
        self.tick = 0
        self.started_at = 0.0
        self.chip_glow = 0
        self.retry_attempt = 0
        self.retry_total = 0
        self.retry_until = 0.0
        self.subtask_status = ""
        self.active_task = False
        self.loop_started = False
        self.task_queue: list[str] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="chat"):
            with Horizontal(id="chat-top"):
                yield Static(self._title(), id="chat-title")
                yield Static(self._meta(), id="chat-meta")
            yield GradientRule(id="chat-rule", seed=11)
            yield VerticalScroll(id="log")
            yield Static("", id="status")
            yield Static("", id="queue-status")
            yield Static("", id="chips")
            yield GradientRule(id="input-rule", seed=23)
            with Horizontal(id="prompt-row"):
                yield Static("❯", id="prompt-arrow")
                yield Input(placeholder="Message Hallen…   /attach <path>", id="chat-input")
            with Horizontal(id="chat-hint-row"):
                yield Static("enter send   /attach <path>   esc back", id="chat-hint")

    def _title(self) -> Text:
        text = Text()
        text.append("HALLEN", style=f"bold {theme.ROSE}")
        text.append("   ")
        text.append(self.session.name or "session", style=f"bold {theme.PAPER}")
        return text

    def _meta(self) -> Text:
        return Text(self.session.id, style=theme.MUTED)

    def on_mount(self) -> None:
        self._restore_conversation()
        self.query_one("#chat-input", Input).focus()
        self.set_interval(0.1, self._beat)
        self.set_interval(0.12, self._chip_beat)

    def _restore_conversation(self) -> None:
        from f003mm.utilities.conversation import load_messages

        messages = load_messages(self.session.workspace)
        if not messages:
            self._show_empty()
            return
        for message_type, content in messages:
            if message_type == "user":
                self._add_user(content, [])
            elif message_type == "ai":
                self._add_assistant(content)

    def _show_empty(self) -> None:
        info = gradient_text("HALLEN", [theme.ROSE, theme.ROSE_SOFT, theme.PAPER], bold=True)
        info.append("\n")
        info.append("Make science for everyone\n\n", style=f"italic {theme.MUTED}")
        info.append("session    ", style=theme.ROSE_DEEP)
        info.append(self.session.name or "session", style=theme.PAPER)
        info.append("\n")
        info.append("workspace  ", style=theme.ROSE_DEEP)
        info.append(workspace_label(self.session), style=theme.MUTED)
        info.append("\n")
        info.append("attached   ", style=theme.ROSE_DEEP)
        info.append(plural(count_files(self.session.attached), "file"), style=theme.MUTED)
        info.append("\n\n")
        info.append(
            "Ask about a workbook, or type a file path (or /attach <path>) to attach it.",
            style=theme.DIM,
        )
        self.query_one("#log", VerticalScroll).mount(Static(info, classes="chat-empty"))

    def _mount(self, widget: Widget) -> None:
        log = self.query_one("#log", VerticalScroll)
        log.mount(widget)
        self.call_after_refresh(log.scroll_end, animate=False)

    def _mount_static(self, body: Text, css_class: str) -> None:
        self._mount(Static(body, classes=css_class))

    def _remove_empty(self) -> None:
        for widget in list(self.query(".chat-empty")):
            widget.remove()

    def _add_user(self, text: str, files: list[str]) -> None:
        body = Text()
        body.append("you", style=f"bold {theme.ROSE}")
        if files:
            body.append("  ◇ ", style=theme.ROSE_SOFT)
            body.append("   ".join(files), style=f"bold {theme.ROSE_SOFT}")
        body.append("\n")
        body.append(text, style=theme.PAPER)
        self._mount_static(body, "msg-user")

    def _add_assistant(self, output: str) -> None:
        who = Static(Text("hallen", style=f"bold {theme.ROSE_SOFT}"), classes="msg-who")
        body = Markdown(output)
        self._mount(Vertical(who, body, classes="msg-assistant"))

    def _add_note(self, text: str, *, error: bool = False) -> None:
        style = theme.ERROR if error else theme.ROSE_SOFT
        body = Text()
        body.append("×  " if error else "◇  ", style=style)
        body.append(text, style=style)
        self._mount_static(body, "msg-error" if error else "msg-note")

    def _attachFile(self, raw: str) -> None:
        raw = raw.strip().strip('"').strip("'")
        if not raw:
            return
        try:
            dest = attach_file(self.session, raw)
        except (OSError, ValueError) as exc:
            self._add_note(f"attach: {exc}", error=True)
            return
        if dest.name not in self.pending:
            self.pending.append(dest.name)
        self.chip_glow = 9
        self._paint_chips()
        self._add_note(f"{dest.name}  →  attached/{dest.name}")

    def _paint_chips(self) -> None:
        chips = self.query_one("#chips", Static)
        if not self.pending:
            chips.display = False
            return
        text = Text()
        text.append("◇  ", style=theme.ROSE)
        if self.chip_glow:
            text.append_text(
                shimmer_text(
                    "   ".join(self.pending),
                    10 - self.chip_glow,
                    base=theme.ROSE_SOFT,
                    highlight=theme.PAPER,
                )
            )
        else:
            text.append("   ".join(self.pending), style=f"bold {theme.ROSE_SOFT}")
        chips.update(text)
        chips.display = True

    def _chip_beat(self) -> None:
        if self.chip_glow:
            self.chip_glow -= 1
            self._paint_chips()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "chat-input":
            return
        text = event.value.strip()
        if not text:
            return
        if text.startswith("/attach "):
            event.input.value = ""
            self._attachFile(text[len("/attach "):])
            return
        if text in {"/help", "/?"}:
            event.input.value = ""
            self._add_note("/attach <path> copies a file into attached/ · a pasted file path attaches too")
            return
        candidate = Path(text.strip().strip('"').strip("'")).expanduser()
        if candidate.is_file():
            event.input.value = ""
            self._attachFile(text)
            return
        event.input.value = ""
        self._send(text)

    def _send(self, text: str) -> None:
        from f003mm.utilities.conversation import add_message

        self._remove_empty()
        files = list(self.pending)
        self.pending.clear()
        self._paint_chips()
        self._add_user(text, files)
        prefix = "\n".join(f"[attached file: attached/{name}]" for name in files)
        outgoing = f"{prefix}\n\n{text}" if prefix else text
        add_message(self.session.workspace, "user", outgoing)
        was_busy = self.busy
        if not was_busy:
            self.busy = True
            self.active_task = True
            self.tick = 0
            self.started_at = time.monotonic()
            self.retry_attempt = 0
            self.retry_total = 0
            self.retry_until = 0.0
            self.subtask_status = ""
            self.query_one("#status", Static).display = True
            self._beat()
        self._classify(outgoing, queue_if_running=was_busy)

    def _paint_queue(self) -> None:
        queue = self.query_one("#queue-status", Static)
        if not self.task_queue:
            queue.display = False
            return
        queue.update(
            shimmer_text(
                f"⏳  {len(self.task_queue)} task{'s' if len(self.task_queue) != 1 else ''} queued  ·  waiting for current task",
                self.tick,
                base=theme.ROSE_SOFT,
                highlight=theme.PAPER,
            )
        )
        queue.display = True

    def _beat(self) -> None:
        if not self.busy:
            return
        self.tick += 1
        frame = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"[self.tick % 10]
        elapsed = time.monotonic() - self.started_at
        flash = self.retry_attempt > 0 and time.monotonic() < self.retry_until
        if flash:
            label = f" ↻  retry {self.retry_attempt}/{self.retry_total}  ·  tool call blocked  ·  {elapsed:.1f}s"
            status = shimmer_text(label, self.tick, base=theme.ROSE_SOFT, highlight=theme.PAPER)
        elif self.retry_attempt:
            label = f" {frame}  thinking  ·  ↻ {self.retry_attempt}/{self.retry_total}  ·  {elapsed:.1f}s"
            status = shimmer_text(label, self.tick)
        else:
            suffix = f"  ·  {self.subtask_status}" if self.subtask_status else ""
            label = f" {frame}  thinking{suffix}  ·  {elapsed:.1f}s"
            status = shimmer_text(label, self.tick)
        self.query_one("#status", Static).update(status)
        glow = 0.5 + 0.5 * math.sin(self.tick * 0.22)
        if flash:
            border = mix(theme.ROSE_SOFT, theme.ROSE, 0.5 + 0.5 * math.sin(self.tick * 0.35))
        else:
            border = mix(theme.ROSE_DEEP, theme.ROSE, 0.35 + 0.65 * glow)
        self.query_one("#prompt-row").styles.border = ("round", border)
        self._paint_queue()

    def _on_retry(self, attempt: int, total: int) -> None:
        self.retry_attempt = attempt
        self.retry_total = total
        self.retry_until = time.monotonic() + 2.5
        self._beat()

    def _on_subtask(self, record: dict) -> None:
        phase = record.get("phase")
        suffix = f"  ·  {phase}" if phase else ""
        self.subtask_status = f"subtask {record['id']}  ·  {record['status']}{suffix}"
        self._beat()

    def _fresh_agent(self):
        from f003mm.agent import create_root_agent
        from f003mm.utilities.providers import provider_by_id

        preferences = load_settings()
        provider_id = self.session.provider_id or preferences.get("provider_id")
        return create_root_agent(provider_by_id(provider_id), preferences.get("model"))

    async def _conversation_request(self, prompt: str):
        """Build the model client inside the event loop used for this request."""
        from pydantic_ai import NativeOutput

        from f003mm.agent import CONVERSATION_INSTRUCTIONS, Conversation

        agent = self._fresh_agent()
        return await agent.run(
            prompt,
            output_type=NativeOutput(Conversation, strict=True),
            instructions=CONVERSATION_INSTRUCTIONS,
            retries={"output": 0},
        )

    @work(thread=True)
    def _classify(self, message: str, queue_if_running: bool = False) -> None:
        from f003mm.agent import Conversation
        from f003mm.utilities.conversation import add_message, load_messages, load_work_context

        history = load_messages(self.session.workspace)[-20:]
        history_text = "\n".join(f"{kind}: {content}" for kind, content in history) or "(none)"
        work_context = load_work_context(self.session.workspace)
        if len(work_context) > 6000:
            work_context = work_context[-6000:]
        prompt = (
            f"Current work context from conversation.db:\n{work_context or '(none)'}\n\n"
            f"Conversation history:\n{history_text}\n\n"
            f"Latest user message:\n{message}\n\n"
            "Return the Conversation object now."
        )
        problem = "conversation contract was not valid"
        for _ in range(2):
            try:
                result = asyncio.run(
                    self._conversation_request(prompt)
                )
                conversation = result.output
            except Exception as exc:
                problem = f"{type(exc).__name__}: {exc}"
                prompt += f"\n\nPrevious attempt failed: {problem}. Return only valid Conversation JSON."
                continue

            message_text = conversation.message.strip() if isinstance(conversation.message, str) else ""
            task_text = conversation.task.strip() if isinstance(conversation.task, str) else ""
            if conversation.run is True:
                if not task_text:
                    problem = "run=true requires task"
                    prompt += "\n\nrun=true requires a non-empty task. Retry with task."
                    continue
                if message_text:
                    add_message(self.session.workspace, "ai", message_text)
                    self.app.call_from_thread(self._add_assistant, message_text)
                self.app.call_from_thread(self._accept_task, task_text)
                return
            if message_text:
                if queue_if_running:
                    self.app.call_from_thread(self._show_conversation, message_text)
                else:
                    self.app.call_from_thread(self._answer, message_text, None)
                return
            problem = "conversation requires message when run is false or omitted"
            prompt += "\n\nReturn a non-empty message when run is false or omitted. Retry."
        if queue_if_running:
            self.app.call_from_thread(self._show_conversation, f"Could not classify queued task: {problem}", True)
        else:
            self.app.call_from_thread(self._answer, "", problem)

    def _accept_task(self, task: str) -> None:
        if self.busy and self.loop_started:
            self.task_queue.append(task)
            self._paint_queue()
            return
        self.busy = True
        self.active_task = True
        self.loop_started = True
        self.tick = 0
        self.started_at = time.monotonic()
        self.retry_attempt = 0
        self.retry_total = 0
        self.retry_until = 0.0
        self.subtask_status = ""
        self.query_one("#status", Static).display = True
        self._beat()
        self._run_task(task)

    @work(thread=True)
    def _run_task(self, message: str) -> None:
        def on_retry(attempt: int, total: int) -> None:
            self.app.call_from_thread(self._on_retry, attempt, total)

        def on_subtask(record: dict) -> None:
            self.app.call_from_thread(self._on_subtask, record)

        try:
            from f003mm.loop import run as run_tasks
            from f003mm.loop_default import run_default
            from f003mm.utilities.conversation import save_work_context

            mode = load_mode()
            runner_kwargs = {
                "on_retry": on_retry,
                "on_context": lambda context: save_work_context(self.session.workspace, context),
            }
            runner = runner_for_mode(mode, run_default, run_tasks)
            if mode == TASKS_MODE:
                runner_kwargs["on_subtask"] = on_subtask

            async def execute_task():
                # Construct the provider client while this asyncio loop is active.
                # Some async transports bind resources to the current loop.
                agent = self._fresh_agent()
                return await runner(agent, message, self.session.id, **runner_kwargs)

            output = asyncio.run(execute_task())
            if not output.strip():
                output = "_(no answer)_"
            error = None
        except Exception as exc:
            output, error = "", str(exc)
        self.app.call_from_thread(self._answer, output, error)

    def _answer(self, output: str, error: str | None) -> None:
        self.busy = False
        self.active_task = False
        self.loop_started = False
        self.query_one("#status", Static).display = False
        self.query_one("#prompt-row").styles.border = ("round", theme.ROSE)
        field = self.query_one("#chat-input", Input)
        field.disabled = False
        field.focus()
        if error is not None:
            self._add_note(error, error=True)
        else:
            from f003mm.utilities.conversation import add_message

            add_message(self.session.workspace, "ai", output)
            self._add_assistant(output)
        if self.task_queue:
            next_task = self.task_queue.pop(0)
            self.busy = True
            self.active_task = True
            self.loop_started = False
            self.tick = 0
            self.started_at = time.monotonic()
            self.retry_attempt = 0
            self.retry_total = 0
            self.retry_until = 0.0
            self.subtask_status = ""
            self.query_one("#status", Static).display = True
            self._paint_queue()
            self._beat()
            self._classify(next_task)
        else:
            self._paint_queue()

    def _show_conversation(self, message: str, error: bool = False) -> None:
        from f003mm.utilities.conversation import add_message

        if error:
            self._add_note(message, error=True)
        else:
            add_message(self.session.workspace, "ai", message)
            self._add_assistant(message)
        if not self.loop_started:
            self.busy = False
            self.active_task = False
            self.query_one("#status", Static).display = False
            self.query_one("#prompt-row").styles.border = ("round", theme.ROSE)
            if self.task_queue:
                next_task = self.task_queue.pop(0)
                self.busy = True
                self.active_task = True
                self.tick = 0
                self.started_at = time.monotonic()
                self.query_one("#status", Static).display = True
                self._paint_queue()
                self._beat()
                self._classify(next_task)

    def action_back(self) -> None:
        if self.busy:
            self.notify("Hallen is still answering.", timeout=2)
            return
        self.app.pop_screen()


class HallenApp(App):
    CSS = theme.CSS
    TITLE = "Hallen"

    def on_mount(self) -> None:
        self.push_screen(MenuScreen())

    def maybe_open_first_run(self) -> None:
        if onboarding_complete() or any(isinstance(screen, FirstRunScreen) for screen in self.screen_stack):
            return
        self.push_screen(FirstRunScreen(), self._finish_first_run)

    def _finish_first_run(self, settings: dict | None) -> None:
        if settings is None:
            self.exit()
            return
        save_settings(settings)

    def new_session(self) -> None:
        self.push_screen(SessionScreen(), self._session_named)

    def _session_named(self, session: Session | None) -> None:
        if session is not None:
            self.open_session(session)

    def show_sessions(self) -> None:
        self.push_screen(SessionsScreen())

    def show_settings(self) -> None:
        self.push_screen(SettingsScreen())

    def open_session(self, session: Session) -> None:
        self.push_screen(OpeningScreen(session))

    def load_agent(self, session: Session):
        """Point tools at the selected workdir while keeping session data separate."""
        self.prepare_session(session)
        from f003mm.agent import create_root_agent
        from f003mm.utilities.providers import provider_by_id

        preferences = load_settings()
        provider_id = session.provider_id or preferences.get("provider_id")
        provider = provider_by_id(provider_id)
        model_name = preferences.get("model")
        if provider is not None:
            # Older settings stored a fully-qualified model (for example
            # ``google:gemini-...``).  A provider config already supplies the
            # protocol, so pass only the model id to avoid a malformed name.
            if model_name and ":" in str(model_name):
                model_name = str(model_name).split(":", 1)[1]
            model_name = model_name or provider.model
        if model_name:
            os.environ["HALLEN_MODEL"] = str(model_name)
        if preferences.get("thinking"):
            os.environ["HALLEN_THINKING"] = str(preferences["thinking"])
        return create_root_agent(provider, model_name)

    def prepare_session(self, session: Session) -> None:
        """Configure tool paths without constructing an async model client."""
        os.environ["HALLEN_WORKSPACE"] = str(session.work_root)
        os.environ["HALLEN_ATTACHED"] = str(session.attached)
        os.environ["EXCEL_WORK"] = str(session.work_root)
        os.chdir(session.work_root)
        # excelTools reads its folder from a module global set at import time.
        excel = sys.modules.get("worldTools.excelTools")
        if excel is not None:
            excel.excelWork = str(session.work_root)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args in ([], ["run"]):
        os.environ["HALLEN_USE_ENV"] = "false"
        HallenApp().run()
        return

    parser = argparse.ArgumentParser(prog="hallen")
    parser.add_argument("mode", nargs="?", choices=("run",), help=argparse.SUPPRESS)
    parser.add_argument("--version", action="version", version=f"Hallen {VERSION}")
    parser.add_argument("--env", choices=("true", "false"), default="false", help="enable legacy environment/.env configuration")
    parser.add_argument("--init", nargs=2, metavar=("NAME", "PROMPT"))
    parser.add_argument("--attached", action="append", default=[], metavar="PATH")
    parser.add_argument("--workspace", metavar="PATH", help="folder where this session's tools may work")
    parser.add_argument("--benchmark", metavar="NAME")
    parser.add_argument("--setup", action="store_true", help="create Hallen's user-data directories")
    parser.add_argument("--check-updates", action="store_true", help="check GitHub for a newer release")
    parser.add_argument("--update", action="store_true", help="install the latest released version")
    command = parser.parse_args(args)
    os.environ["HALLEN_USE_ENV"] = command.env
    if command.mode == "run":
        HallenApp().run()
        return
    if command.setup:
        data_root, config_root = setup_storage()
        print(f"Hallen data: {data_root}")
        print(f"Hallen config: {config_root}")
        return
    if command.check_updates:
        info = check_for_update(force=True)
        if info is None:
            print(update_utilities.LAST_UPDATE_ERROR or "No update available.")
        else:
            print(f"Update available: {info.current} -> {info.latest}\n{info.url}")
        return
    if command.update:
        info = check_for_update(force=True)
        if info is None:
            print(update_utilities.LAST_UPDATE_ERROR or "No update available.")
            return
        print(f"Update available: {info.current} -> {info.latest}")
        answer = input("Install it now? [y/N] ").strip().lower()
        if answer != "y":
            print("Update cancelled.")
            return
        from f003mm.utilities.updates import install_update

        result = install_update(info)
        print(result.stdout or result.stderr)
        return
    if command.init is None:
        if not any((command.attached, command.workspace, command.benchmark)):
            HallenApp().run()
            return
        parser.error("--init NAME PROMPT is required outside the TUI")

    name, prompt = command.init
    session = create_session(name, workdir=Path(command.workspace).expanduser() if command.workspace else None)
    try:
        if command.benchmark:
            from brenchmarks import prepare_benchmark

            prepare_benchmark(command.benchmark, session.attached)
        for path in command.attached:
            attach_file(session, path)
        attached = [
            path.relative_to(session.attached).as_posix()
            for path in session.attached.rglob("*")
            if path.is_file()
        ]
        prefix = "\n".join(f"[attached file: attached/{file}]" for file in attached)
        outgoing = f"{prefix}\n\n{prompt}" if prefix else prompt
        app = HallenApp()
        from f003mm.loop import run as run_tasks
        from f003mm.loop_default import run_default
        from f003mm.utilities.conversation import add_message, save_work_context

        add_message(session.workspace, "user", outgoing)
        async def execute_init():
            app.prepare_session(session)
            agent = app.load_agent(session)
            runner = runner_for_mode(load_mode(), run_default, run_tasks)
            return await runner(
                agent,
                outgoing,
                session.id,
                on_context=lambda context: save_work_context(session.workspace, context),
            )

        output = asyncio.run(execute_init())
        add_message(session.workspace, "ai", output)
    except Exception as exc:
        raise SystemExit(f"{session.id}: {exc}") from exc
    print(f"session {session.id}: {session.workspace}")
    print(output)
