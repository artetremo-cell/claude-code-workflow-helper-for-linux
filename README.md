# Claude:Code Workflow Helper for Linux

*[Deutsche Version](README.de.md)*

**Claude-Cockpit** is a small Linux desktop program that runs [Claude Code](https://code.claude.com) in tabs, with a
session list, notifications, macros, workflow chains and account switching. The user interface is available in English
and German.

![Editing a macro chain](docs/kette.png)

> Unofficial hobby project, not made by or affiliated with Anthropic. "Claude" is a trademark of Anthropic.
> Built with Claude Code. Beta, use at your own risk.

## Features

- **Tabs** with a status light per session: ready, working, waiting for you, background task running. Reopened on start.
- **Session list** with search: everything `/resume` knows, double-click to open.
- **Hub tab** (phone button in the header, can be switched on and off, off by default): a permanent first tab with Remote Control. From your phone you can open new sessions,
  resume old ones, send messages, check on, stop and close sessions, start macros and restart the
  cockpit (with a warning if something is still running). New sessions show up on the phone
  by themselves. It starts fresh on every launch. Anyone with access to your Claude account can control your PC
  through it, so protect that account well.
  The tab can be hidden (eye icon, back via the phone button) while the hub keeps running. Finished hub sessions are
  logged as text in `~/.config/claude-cockpit/zentrale-protokoll` (messages, replies, commands; one file per month) and
  their transcripts are then **deleted**. Other sessions are never touched.
- **For later:** bookmark unfinished sessions with a name, note and date. The cockpit keeps its own copy and restores
  the session if Claude Code has cleaned it up (by default after 30 days). It stays until you tick it off.
- **Watcher:** desktop notification and sound when a session finishes or needs your input. Sound and volume can be chosen separately for both (own sound file too).
- **Notes & calendar** (top button, Ctrl+Shift+N): progress notes, notes and tasks/dates by day and project,
  with calendar, search and project archive. Tasks with a time are reported by the watcher (own sound); open tasks
  for today show on the button. Right-click a tab → “Note progress …”. From the phone via the hub: `notiz` and
  `notizen`. Stored in `~/.config/claude-cockpit/notizen.json`.
  **Automations:** the entry type “Automatik” opens a new session at the given time (folder, model, name of your
  choice) and sends it the request or starts a saved macro/chain, once or daily, on weekdays, weekly or monthly.
  If the cockpit was closed it counts as missed and can be run later via right-click; pausing works there too.
  From the phone: `notiz --automatik --zeit 9:00 …`.
- **Macros:** saved requests to Claude, run now, at a time, every X minutes, or when another session finishes.
- **Macro chains** for workflows: each step in the same or a new session, started when the previous step is done,
  X minutes later, or X minutes after it started. Chains stop on errors or Esc and wait during usage limits.
- **Continue after a usage limit:** if Claude Code does not resume by itself after the reset, the cockpit nudges it.
- **Sidebar on the right** (button or F8): Claude puts plans, checklists and longer texts here, one per session. It is
  reminded on every start, resume and `/clear`, and may write only this one file without asking. When hidden, a dot on
  the button shows that something is new. Select a passage and press the arrow button to quote it into the input field.
  Stored in `~/.config/claude-cockpit/leiste`.
- **Accounts:** store several logins and switch; open tabs are resumed, all logins share the same `~/.claude`.
- **Language** button (DE/EN) in the header: switches at once without touching your sessions. The first start follows
  your system language. The hub picks up the new language the next time it starts.
- **Model** button (latest of each family, or a specific version such as Opus 5.5 via the arrow) and **screenshot** of
  the current session.

## Install

Tested on Linux Mint 22 (Cinnamon, X11) with Claude Code 2.1.353. Claude Code must be installed.

    sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-notify-0.7
    git clone https://github.com/artetremo-cell/claude-code-workflow-helper-for-linux.git
    cd claude-code-workflow-helper-for-linux
    ./install.sh ~/my-work-folder --zentrale --autostart   # both flags optional

## Good to know

- It reads Claude Code's own files in `~/.claude` (sessions, status). This is not an official interface, so a Claude
  Code update may break things.
- Switching accounts only swaps the login in `~/.claude/.credentials.json` and `~/.claude.json`.
- Its data lives in `~/.config/claude-cockpit`. The `konten/` folder holds the logins **unencrypted** (readable only by
  you, like Claude Code itself on Linux). Never share or upload it.
  `spaeter/` holds copies of bookmarked conversations.
- Macros and chains send requests without asking and use up your limit. Anthropic's terms apply.
- Macro files (`*.json`) dropped into `~/.config/claude-cockpit/makros-neu` are imported automatically, see
  [docs/beispiel-makros.json](docs/beispiel-makros.json).

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md): free for noncommercial use.
