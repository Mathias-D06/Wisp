"""Made-up content for test mode and the screenshot script (D-063): never this PC's own data.

``fill`` adds to-dos, routines, memories, clipboard items and stats once per data folder (a
marker file records it, so a restart doesn't add them twice), and on every start points the
Calendar and Files & Share tabs at made-up data and shows a made-up song.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from wisp import paths

MARKER = "test-fixtures.txt"
SONG = ("Weightless", "Marconi Union", "Spotify")


def _add_records(wisp_app) -> None:
    from wisp.scheduling.spec import Schedule

    services = wisp_app.services
    now = datetime.now().astimezone()
    tasks = [
        ("Morning apps", Schedule(repeat="weekdays", time="09:00"),
         [{"tool": "open_app", "args": {"name": "Calculator"}},
          {"tool": "open_app", "args": {"name": "Notepad"}}]),
        ("Gift wrap search", Schedule(repeat="none", at=(now + timedelta(days=29)).replace(
            hour=11, minute=0).isoformat(timespec="minutes")),
         [{"tool": "web_search", "args": {"query": "gift wraps", "site": "amazon"}}]),
        ("Weekly review", Schedule(repeat="weekly", time="17:30", days=["fri"]),
         [{"prompt": "Summarise my open to-dos"}]),
    ]
    for title, schedule, steps in tasks:  # scheduled now if the scheduler runs, else at start
        services.scheduler.schedule(services.tasks.add(title, schedule, steps))
    services.todos.add("Call the dentist", due_at=now.replace(hour=15, minute=0))
    services.todos.add("Buy gift wrap")
    services.todos.add("Send invoice to Ana", due_at=now + timedelta(days=1))
    services.memory.add("My sister Hana's birthday is 3 May", pinned=True)
    services.memory.add("I work from home on Fridays")
    services.memory.add("I prefer metric units and 24-hour times")
    services.clipboard.add_text("Meeting notes: launch review moved to Thursday 3pm")
    services.clipboard.add_text("https://example.org/quarterly-report")
    services.stats.record("dictation", words=180, seconds=60)
    services.stats.record("command")
    services.stats.record("routine")


def fill(wisp_app, media: bool = True) -> None:
    marker = paths.data_dir() / MARKER
    if not marker.exists():
        _add_records(wisp_app)
        marker.write_text("Made-up test data was added to this folder.\n", encoding="utf-8")
    from wisp.testmode import sample_calendar, sample_files

    sample_calendar.fill(wisp_app.calendar)
    sample_files.install(wisp_app)
    if media:
        from wisp.system.media import MediaState

        title, artist, app = SONG
        wisp_app.island.show_media(MediaState(True, title, artist, app, True, 95, 480))
