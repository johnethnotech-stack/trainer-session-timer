# Trainer Session Timer

A small Windows app for a trainer running a multi-day training programme. It follows the
planned schedule, shows a compact always-on-top timer while you teach, and records teaching
time, breaks and topic progress in an Excel tracking workbook. Daily and overall reports
help you see how the time was used.

It is a personal planning tool. It works offline, needs no account, no cloud service and
no paid API, and sends nothing anywhere.

---

## Installing (for you and your colleagues)

1. Run `TrainerSessionTimer-Setup-<version>.exe`.
2. The app installs for the current user only, so no administrator rights are needed.
3. Start it from the Start menu or the desktop shortcut.

To remove it, use *Settings > Apps* (or the uninstall entry in the Start menu). Your
training records are not deleted: they are in your tracking workbooks, and per-user app data is
in `%APPDATA%\TrainerSessionTimer`.

## First use

1. **Create New Training** on the start screen.
2. **Training Schedule**: choose your schedule file (`.xlsx`, `.xlsm` or `.docx`). The
   file is only read; it is never changed. Click **Preview import** and check the days,
   topics and durations.
3. **Training Progress / Tracking Workbook**: either choose an existing blank Excel
   workbook, or click **New blank...** to create one. This workbook is the permanent record
   of the project, so keep it safe.
4. Click **Create Training**. The workspace opens.

Sample files are in the `samples` folder of the installation: `Sample_Training_Schedule.xlsx`,
`Sample_Training_Schedule.docx` and `Blank_Tracking_Workbook.xlsx`.

### Schedule layout

The app looks for a header row that has a **topic** column (Topic, Session, Title, Subject,
Module, Lesson...) and a **duration** column (Duration, Minutes, Allocation, Time...).

* Days: either a **Day** column (filled down), or a single-cell row such as `Day 1` above
  the topics of that day.
* Durations: minutes (`45`), text (`45 min`, `1h 30m`), or a time (`1:30`, `00:45:00`).
* A topic with a missing or unreadable duration is still imported and marked
  **Needs duration**. It cannot be started until you set its duration (**Set duration** in
  the workspace). Nothing is guessed.

## Daily use

* **Workspace**: choose a training day (the next pending day is highlighted), then
  **Start session**. Select a topic and click **Start**, or double-click it.
* **Floating timer**: appears in the bottom-right corner, above the taskbar, and stays on top.
  Drag it to move it; its position is remembered. Its buttons: Pause/Resume/Start, Complete,
  Break, End session and Workspace.
* Countdown shows the allocated time left. When it reaches zero it switches to `+mm:ss`
  overtime. The topic is **not** completed automatically; you click **Complete**.
* Switching topics pauses the running topic and saves it. The new topic waits for you to
  click Start.
* Completing a topic selects the next pending topic in that day, but does not start it.
* **Start break** pauses the running topic. Break time is shown separately and is not
  teaching time. **End break** does not resume the topic; click Start when you are ready.
* A topic that is paused or unfinished keeps its time and its remaining allocation, and continues
  from there in any later session. A completed topic can be **Reopened**; its earlier history stays.
* Several sessions on the same training day (morning and afternoon) are kept separately, and
  topic time accumulates across them.
* The training day you select does not have to match today's date.

### Subtopics (checklist)

A topic can have subtopics: the small points to cover inside it. A subtopic has no time of its
own; it uses the topic's time. Add them in the workspace under **Subtopics**, or write a
**Subtopic** column in the schedule file. Tick them off with **Tick / untick** (or double-click).
The floating timer shows the next unticked subtopic and a **Tick** button. If you complete a topic
with unticked subtopics, the app asks you to confirm. The reports show how many were covered and
which are still open.

### Time alert

When about two minutes of a topic's allocated time are left, the app plays one short notification
sound. It plays once more when the allocated time runs out. It never repeats, and it does not stop the
timer.

### Check for updates

Click **Check for updates** on the start screen. The app contacts GitHub only when you click it. If a
newer version is published, **Download and install** saves the project, closes the app, installs the
new version and starts it again. Your records are not changed by an update.

### Timing rules

* Only running topic time counts as teaching time.
* Breaks and paused time are excluded from teaching time.
* Sleep, hibernation and shutdown are not counted. If the computer sleeps while a topic runs,
  the topic is paused at the last moment it was running and you are told so.
* After a crash or a Windows shutdown, times are restored up to the last saved moment (saved at
  least every 15 seconds while a session is open). Nothing is added for the time the app was
  not running. The app then asks you to resume or end the interrupted session.

### Saving and the workbook

* Every change is saved to the tracking workbook straight away.
* If the workbook is open in Excel (or otherwise locked), the app says **NOT SAVED**, keeps the
  changes in a recovery file under `%APPDATA%\TrainerSessionTimer\recovery`, and retries
  automatically. The workbook is never overwritten with a partial copy.
* Please do not edit the records in the workbook by hand while the app is open.
* The **About** sheet of the workbook describes each sheet.

## Projects

The start screen lists your projects.

* **Continue project** opens it for timing.
* **Open for review** opens it read-only, for example to look at a finished programme.
* **Create New Training** adds a new project. Existing projects are never overwritten.
* **Archive / Restore** and **Mark completed** change a project's status.
* **Remove from list** only removes the entry from the start screen. Nothing is deleted.

If a workbook has been moved, the app asks you to find it again.

## Reports

Open **Reports** from the workspace.

* **Daily report** combines all sessions on the chosen training day: allocated and actual
  time per topic, difference, overtime, unfinished topics, session count, elapsed time,
  teaching time and break time.
* **Overall programme** shows every day, the topic-level figures, reopened topics and the
  topics that took more or less time than allocated.

Reports use neutral wording. They do not score or rate anyone.

## Files and where they are kept

| What | Where |
|------|-------|
| The program | `%LOCALAPPDATA%\Programs\Trainer Session Timer` |
| Training records | The tracking workbook you chose (`.xlsx`) |
| Schedule | Your original file; never changed |
| Recent projects and window position | `%APPDATA%\TrainerSessionTimer\registry.json` |
| Unsaved changes (only if a save failed) | `%APPDATA%\TrainerSessionTimer\recovery` |
| App log (errors only) | `%APPDATA%\TrainerSessionTimer\app.log` |

Keep backups of your tracking workbooks. The app does not have a backup system of its own.

---

## For developers: building from source

Requirements: Windows, Python 3.11 or newer, and [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q tests          # run the tests
.venv\Scripts\python main.py                      # run from source
.venv\Scripts\python tools\make_samples.py        # regenerate the sample files
powershell -ExecutionPolicy Bypass -File build.ps1
```

`build.ps1` runs the tests, builds `dist\TrainerSessionTimer\` with PyInstaller and then
compiles `installer\Output\TrainerSessionTimer-Setup-<version>.exe` with Inno Setup.
The version comes from `timer_app/__init__.py`.

Code layout:

* `timer_app/model.py` - the data model, IDs and time formatting.
* `timer_app/engine.py` - all timing rules (sessions, topics, breaks, sleep handling,
  recovery, schedule editing). It has no UI code and is fully tested.
* `timer_app/workbook.py` - reads and writes the Excel workbook safely.
* `timer_app/store.py` - keeps a project in memory, saves it, and manages the recovery file.
* `timer_app/importer.py` - reads `.xlsx` and `.docx` schedules and flags anything unclear.
* `timer_app/reports.py` - daily and overall reports.
* `timer_app/ui.py`, `timer_app/app.py` - Tkinter windows and the one-second clock.
* `tests/` - unit tests for the timing rules, persistence, schedule import and a UI smoke test.

## Known limits

* Word schedules are read from **tables** only. A Word file with the schedule written as plain
  paragraphs is not recognised; put it in a table or use Excel.
* Reports are shown on screen. Export is not included, because the requirements leave the
  export format open; the tracking workbook is the complete record.
* Sleep detection is based on the timer loop: a sleep shorter than 15 seconds is counted as
  active time. Longer sleeps are excluded.
* The floating timer is sized to about 20% of the screen width rather than 5% of the screen
  area, because 5% is too small to read the countdown at normal screen sizes.
