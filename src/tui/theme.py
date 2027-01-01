"""Hallen brand tokens and the TUI stylesheet."""

from string import Template

INK = "#0a0a0a"
PAPER = "#f3eadf"
ROSE = "#ff80aa"
ROSE_DEEP = "#b3164d"
ROSE_SOFT = "#e4b4c4"
MUTED = "#9a9088"
PANEL = "#141414"
PANEL_ALT = "#0c0d0f"
HAIRLINE = "#f3eadf29"
DIM = "#5e5550"
ERROR = "#ff7b8a"

_CSS = Template(
    """
Screen {
    background: $INK;
    color: $PAPER;
    scrollbar-size-vertical: 1;
    scrollbar-color: $ROSE_DEEP;
    scrollbar-color-hover: $ROSE;
    scrollbar-color-active: $ROSE_SOFT;
    scrollbar-background: $INK;
    scrollbar-background-hover: $PANEL_ALT;
}

/* Menu: copied from F002MM's welcome screen, adapted to Hallen. */
MenuScreen {
    background: $INK;
}
#welcome {
    height: 1fr;
    align: center middle;
}
#banner {
    width: 1fr;
    height: auto;
    text-align: center;
    content-align: center middle;
}
#menubox {
    width: 1fr;
    height: auto;
    align: center middle;
}
#menu {
    width: 52;
    height: auto;
    margin-top: 1;
    background: transparent;
    border: none;
    padding: 0;
}
#menu > .option-list--option {
    padding: 0 2;
    color: $MUTED;
}
#menu > .option-list--option-highlighted {
    background: $PANEL;
    color: $PAPER;
}
#menu:focus > .option-list--option-highlighted {
    background: $ROSE_DEEP;
    color: $PAPER;
    text-style: bold;
}
#hint {
    width: 1fr;
    height: 1;
    margin-top: 1;
    text-align: center;
    color: $MUTED;
}
#corner {
    dock: bottom;
    height: 1;
    padding: 0 2;
    color: $MUTED;
}
#update-notice {
    width: 1fr;
    height: 1;
    margin: 1 0 0 0;
    padding: 0;
    text-align: center;
    content-align: center middle;
    color: $MUTED;
    background: transparent;
    border: none;
}

/* Session cards. */
SessionsScreen {
    background: $INK;
}
#sessions-box {
    height: 1fr;
}
#sessions-top {
    height: 1;
    margin: 1 2 0 2;
}
#sessions-brand {
    width: 1fr;
    height: 1;
}
#sessions-count {
    width: auto;
    height: 1;
    color: $MUTED;
}
#sessions-rule {
    height: 1;
    margin: 0 2;
}
#sessions-empty {
    height: auto;
    margin: 1 2 0 2;
    color: $MUTED;
}
#sessions-list {
    height: 1fr;
    margin: 1 0 0 0;
    padding: 0 2 1 2;
    background: transparent;
    border: none;
    scrollbar-color: $ROSE_DEEP;
    scrollbar-size-vertical: 1;
}
#sessions-list:focus {
    border: none;
}
#sessions-list > ListItem {
    height: auto;
    padding: 0;
    margin: 0 0 1 0;
    background: transparent;
}
#sessions-list > ListItem.-highlight {
    background: transparent;
}
#sessions-list > ListItem.-hovered {
    background: transparent;
}
SessionCard {
    width: 1fr;
    height: 5;
}
#sessions-hint {
    height: 1;
    padding: 0 2;
    color: $MUTED;
}

/* Chat: minimal, OpenCode-like. */
ChatScreen {
    background: $INK;
}
#chat {
    height: 1fr;
}
#chat-top {
    height: 1;
    margin: 1 2 0 2;
}
#chat-title {
    width: 1fr;
    height: 1;
}
#chat-meta {
    width: auto;
    height: 1;
    color: $MUTED;
}
#queue-status {
    height: 1;
    padding: 0 2;
    color: $ROSE_SOFT;
}
#chat-rule {
    height: 1;
    margin: 0 2;
}
#log {
    height: 1fr;
    padding: 0 3 0 2;
    align-horizontal: center;
    background: transparent;
    scrollbar-color: $ROSE_DEEP;
    scrollbar-size-vertical: 1;
}
#log:focus {
    border: none;
}
.msg-user {
    width: 1fr;
    height: auto;
    margin: 1 0 0 0;
    padding: 0 1 0 2;
    border-left: solid $ROSE;
    background: transparent;
    color: $PAPER;
}
.msg-note {
    width: 1fr;
    height: auto;
    margin: 1 0 0 0;
    padding: 0 1 0 2;
    border-left: solid $ROSE_DEEP;
    background: transparent;
    color: $ROSE_SOFT;
}
.msg-assistant {
    width: 1fr;
    height: auto;
    margin: 1 0 0 0;
    padding: 0 0 0 2;
    background: transparent;
}
.msg-who {
    width: 1fr;
    height: 1;
    color: $ROSE_SOFT;
    text-style: bold;
}
.msg-error {
    width: 1fr;
    height: auto;
    margin: 1 0 0 0;
    padding: 0 1 0 2;
    border-left: solid $ROSE_DEEP;
    background: transparent;
    color: $ERROR;
}
.chat-empty {
    width: auto;
    height: auto;
    margin: 2 0 0 0;
}
#status {
    height: 1;
    padding: 0 2;
    display: none;
}
#chips {
    height: 1;
    padding: 0 2;
    display: none;
}
#input-rule {
    height: 1;
    margin: 1 2 0 2;
}
#prompt-row {
    height: 3;
    margin: 0 2;
    padding: 0 1;
    border: round #2a2026;
    background: #100d10;
}
#prompt-row:focus-within {
    border: round $ROSE;
    background: #140f13;
}
#prompt-arrow {
    width: 2;
    height: 1;
    color: $ROSE;
    content-align: left middle;
}
#chat-input {
    width: 1fr;
    height: 1;
    padding: 0;
    border: none;
    background: transparent;
    color: $PAPER;
}
#chat-input:focus {
    border: none;
    background: transparent;
}
Input > .input--placeholder {
    color: $DIM;
}
#chat-hint-row {
    height: 1;
    margin: 0 2;
}
#chat-hint {
    width: 1fr;
    color: $MUTED;
}

/* Markdown answers. */
Markdown {
    padding: 0;
    background: transparent;
    color: $PAPER;
}
MarkdownBlock {
    color: $PAPER;
}
MarkdownHeader {
    margin: 1 0 0 0;
}
MarkdownH1, MarkdownH2, MarkdownH3, MarkdownH4 {
    color: $ROSE;
    background: transparent;
    text-style: bold;
    content-align: left top;
}
MarkdownFence {
    margin: 1 0;
    padding: 0;
    background: $PANEL;
    border-left: solid $ROSE_DEEP;
    color: $PAPER;
}
MarkdownBlockQuote {
    padding: 0 1;
    background: $PANEL;
    border-left: solid $ROSE_DEEP;
}
MarkdownTableContent > .header {
    color: $ROSE;
}
MarkdownTableContent > .markdown-table--header {
    color: $ROSE;
}
MarkdownTableContent > .markdown-table--lines {
    color: $HAIRLINE;
}
MarkdownBullet {
    color: $ROSE;
}
MarkdownBlock:dark > .code_inline {
    background: $ROSE 12%;
    color: $ROSE_SOFT;
}

/* Session hand-off. */
#opening {
    height: 1fr;
    align: center middle;
}
#opening-brand {
    width: 1fr;
    height: 1;
    text-align: center;
}
#opening-name {
    width: 1fr;
    height: 1;
    margin-top: 1;
    text-align: center;
    color: $PAPER;
    text-style: bold;
}
#opening-rule-row {
    width: 1fr;
    height: 1;
    margin: 1 0;
    align: center middle;
}
#opening-rule {
    width: 36;
    height: 1;
}
#opening-status {
    width: 1fr;
    height: 1;
    text-align: center;
}
#opening-id {
    width: 1fr;
    height: 1;
    text-align: center;
    color: $MUTED;
}

/* Modals. */
SessionScreen {
    align: center middle;
    background: rgba(10, 10, 10, 0.78);
}
#session-dialog {
    width: 68;
    height: auto;
    padding: 1 3;
    background: #100d10;
    border: round $ROSE;
}
#dialog-title {
    height: 1;
}
.dialog-hint {
    height: auto;
    color: $MUTED;
}
#dialog-rule {
    height: 1;
    margin: 1 0 0 0;
}
#name-field {
    height: 3;
    margin: 1 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
}
#name-field:focus-within {
    border: round $ROSE;
    background: #140f13;
}
#session-name {
    height: 1;
    padding: 0;
    background: transparent;
    border: none;
    color: $PAPER;
}
#session-name:focus {
    border: none;
    background: transparent;
}
#session-workspace,
#session-workspace-path {
    width: 1fr;
    height: 3;
    margin: 1 0 0 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
    color: $PAPER;
}
#session-workspace:focus,
#session-workspace-path:focus {
    border: round $ROSE;
    background: #140f13;
}
#session-workspace SelectCurrent {
    border: none;
    background: transparent;
    color: $PAPER;
}
#session-workspace SelectCurrent .arrow,
#session-workspace SelectCurrent .down-arrow,
#session-workspace SelectCurrent .up-arrow {
    display: none;
}
#session-preview {
    height: 2;
    color: $MUTED;
}
#session-error {
    height: 1;
    color: $ERROR;
}
.dialog-foot {
    margin-top: 1;
    color: $MUTED;
}
VersionScreen {
    align: center middle;
    background: rgba(10, 10, 10, 0.82);
}
#versionbox {
    width: 64;
    height: auto;
    padding: 1 3;
    background: #100d10;
    border: round $ROSE;
}
#vtitle {
    height: 1;
}
.vbody {
    height: auto;
    color: $PAPER;
}
#vhint {
    margin-top: 1;
    color: $MUTED;
}
SettingsScreen {
    align: center middle;
    background: rgba(10, 10, 10, 0.82);
}
#settings-box {
    width: 78;
    height: auto;
    padding: 1 3;
    background: #100d10;
    border: round $ROSE;
}
#settings-title, #settings-label {
    height: 1;
}
#settings-rule {
    height: 1;
    margin: 1 0;
}
#execution-mode {
    width: 1fr;
    margin: 1 0;
}
#execution-mode,
#settings-provider,
#settings-thinking,
#provider-type {
    height: 3;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
    color: $PAPER;
}
#execution-mode:focus,
#settings-provider:focus,
#settings-thinking:focus,
#provider-type:focus {
    border: round $ROSE;
    background: #140f13;
}
#execution-mode SelectCurrent,
#settings-provider SelectCurrent,
#settings-thinking SelectCurrent,
#provider-type SelectCurrent {
    border: none;
    background: transparent;
    color: $PAPER;
}
#execution-mode SelectCurrent .arrow,
#settings-provider SelectCurrent .arrow,
#settings-thinking SelectCurrent .arrow,
#provider-type SelectCurrent .arrow {
    color: $ROSE_SOFT;
}
#execution-mode SelectCurrent .arrow,
#execution-mode SelectCurrent .down-arrow,
#execution-mode SelectCurrent .up-arrow,
#settings-provider SelectCurrent .arrow,
#settings-provider SelectCurrent .down-arrow,
#settings-provider SelectCurrent .up-arrow,
#settings-thinking SelectCurrent .arrow,
#settings-thinking SelectCurrent .down-arrow,
#settings-thinking SelectCurrent .up-arrow,
#provider-type SelectCurrent .arrow,
#provider-type SelectCurrent .down-arrow,
#provider-type SelectCurrent .up-arrow {
    display: none;
}
#settings-hint, #settings-foot {
    height: auto;
    color: $MUTED;
}
#settings-model-label, #settings-api-key-label, #settings-model-field-label, #settings-thinking-label, #settings-model-hint {
    height: auto;
    margin-top: 1;
    color: $ROSE_DEEP;
}
.settings-section {
    height: 1;
    margin-top: 1;
    color: $ROSE;
}
.settings-field-label {
    height: auto;
    margin-top: 1;
    color: $ROSE_DEEP;
}
#settings-provider, #settings-api-key, #settings-model, #settings-thinking {
    width: 1fr;
    height: 3;
    margin: 1 0 0 0;
}
#settings-github-repo, #settings-openalex-mailto {
    width: 1fr;
    height: 3;
    margin: 1 0 0 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
    color: $PAPER;
}
#settings-github-repo:focus, #settings-openalex-mailto:focus {
    background: #140f13;
    border: round $ROSE;
}
.secret-field {
    width: 1fr;
    height: 3;
    margin: 1 0 0 0;
    padding: 0 1;
    layout: horizontal;
    background: $PANEL_ALT;
    border: round #2a2026;
}
.secret-field:focus-within {
    border: round $ROSE;
    background: #140f13;
}
.secret-field Input {
    width: 1fr;
    min-width: 0;
    height: 3;
    margin: 0;
    padding: 0 1;
    background: transparent;
    border: none;
    color: $PAPER;
}
.secret-field Input:focus {
    background: transparent;
    border: none;
    color: $PAPER;
}
#settings-api-key {
    width: 1fr;
    min-width: 0;
    height: 3;
    margin: 0;
    padding: 0 1;
    background: transparent;
    border: none;
    color: $PAPER;
}
#settings-api-key:focus {
    background: transparent;
    border: none;
    color: $PAPER;
}
.secret-field Input > .input--placeholder {
    color: $MUTED;
}
.secret-field Input > .input--cursor {
    background: $ROSE;
    color: #100d10;
}
.secret-eye {
    width: 5;
    min-width: 5;
    height: 3;
    margin: 0;
    padding: 0;
    background: transparent;
    border: none;
    color: $ROSE_SOFT;
    content-align: center middle;
}
.secret-eye:hover,
.secret-eye:focus {
    background: transparent;
    border: none;
    color: $ROSE;
}
#settings-version {
    width: 1fr;
    height: 3;
    margin: 1 0 0 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
    color: $MUTED;
}
#settings-version:hover,
#settings-version:focus {
    background: #140f13;
    border: round $ROSE;
    color: $PAPER;
}
#provider-dialog {
    width: 78;
    height: auto;
    padding: 1 3;
    background: #100d10;
    border: round $ROSE;
}
AddProviderScreen {
    align: center middle;
    background: rgba(10, 10, 10, 0.82);
}
#provider-dialog Input {
    height: 3;
    margin: 1 0 0 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
    color: $PAPER;
}
#provider-error {
    height: 1;
    color: $ERROR;
}
#first-run-dialog {
    width: 64;
    max-width: 90%;
    height: auto;
    padding: 1 3;
    background: #100d10;
    border: round $ROSE;
}
FirstRunScreen {
    align: center middle;
    background: rgba(10, 10, 10, 0.82);
    scrollbar-size-vertical: 1;
    scrollbar-color: $ROSE_DEEP;
    scrollbar-color-hover: $ROSE;
    scrollbar-color-active: $ROSE_SOFT;
    scrollbar-background: #100d10;
    scrollbar-background-hover: #1a1017;
}
#first-run-rule {
    height: 1;
    margin: 1 0;
}
#first-run-dialog Input {
    height: 3;
    margin: 1 0 0 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
    color: $PAPER;
}
#first-run-dialog .secret-field {
    margin: 1 0 0 0;
    padding: 0 1;
}
#first-run-dialog .secret-field Input {
    height: 1;
    margin: 0;
    padding: 0;
    border: none;
}
#first-run-provider-field {
    position: relative;
    width: 1fr;
    height: 3;
    margin: 1 0;
    padding: 0 1;
    background: $PANEL_ALT;
    border: round #2a2026;
}
#first-run-provider-display {
    width: 1fr;
    height: 1;
    color: $PAPER;
    content-align: left middle;
}
#first-run-provider-field Select {
    position: absolute;
    offset: 0 0;
    width: 1fr;
    height: 3;
    margin: 0;
    padding: 0;
    border: none;
    background: transparent;
    color: transparent;
}
#first-run-provider-field SelectCurrent {
    border: none;
    background: transparent;
    color: transparent;
}
#first-run-provider-field SelectCurrent .arrow,
#first-run-provider-field SelectCurrent .down-arrow,
#first-run-provider-field SelectCurrent .up-arrow {
    display: none;
}
SelectOverlay {
    width: 36;
    color: $PAPER;
    background: #100d10;
    border: round $ROSE_DEEP;
    scrollbar-size-vertical: 1;
    scrollbar-color: $ROSE_DEEP;
    scrollbar-color-hover: $ROSE;
    scrollbar-color-active: $ROSE_SOFT;
    scrollbar-background: #100d10;
}
SelectOverlay:focus {
    color: $PAPER;
    background: #100d10;
    border: round $ROSE;
}
SelectOverlay > .option-list--option {
    color: $PAPER;
    background: #100d10;
    padding: 0 1;
}
SelectOverlay > .option-list--option-highlighted {
    color: $PAPER;
    background: $ROSE_DEEP;
    text-style: bold;
}
SelectOverlay > .option-list--option-hover {
    color: $PAPER;
    background: #3a1828;
}
.dialog-disclaimer {
    height: auto;
    margin-top: 1;
    color: $MUTED;
}
.field-label {
    height: 1;
    margin-top: 1;
    color: $ROSE_DEEP;
}
#first-run-error {
    height: 1;
    color: $ERROR;
}
"""
)

CSS = _CSS.substitute(
    INK=INK,
    PAPER=PAPER,
    ROSE=ROSE,
    ROSE_DEEP=ROSE_DEEP,
    ROSE_SOFT=ROSE_SOFT,
    MUTED=MUTED,
    PANEL=PANEL,
    PANEL_ALT=PANEL_ALT,
    HAIRLINE=HAIRLINE,
    DIM=DIM,
    ERROR=ERROR,
)
