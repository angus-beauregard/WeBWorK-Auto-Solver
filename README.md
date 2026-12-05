# WeBWorK Auto-Solver

Read assignments, questions, and grades from your WeBWorK classes in Claude,
or use the local solver to generate and preview candidate answers. The local
solver uses SymPy and supports common calculus, algebra, trigonometry, and
straight-line graph problems.

| What you want to do | Where to start |
| --- | --- |
| Do your own homework and use Claude to study or check grades | [Set up the data-only connector](docs/student-guide.md#connect-claude) |
| Add a second class or read a previous class | [Manage your class links](docs/student-guide.md#add-switch-or-remove-classes) |
| Try the solver without a WeBWorK login | [Run the offline demo](#try-the-offline-demo) |
| Preview or submit candidate answers | [Choose a mode](docs/student-guide.md#choose-a-mode) |

## Try the offline demo

Download and extract the ZIP from GitHub's **Code** menu, or clone the
repository. Open a terminal in the project folder with Python 3.12 or newer.

| System | Install | Run |
| --- | --- | --- |
| macOS or Linux | `python3 setup.py` | `.venv/bin/python -m webwork_bot --simulate --once` |
| Windows PowerShell | `py -3 setup.py` | `.\.venv\Scripts\python.exe -m webwork_bot --simulate --once` |

The installer sets up a virtual environment and headless Chromium. On Debian
or Ubuntu, use `python3 setup.py --with-system-deps` if Chromium needs system
packages. Install the matching `python3-venv` package if Python cannot create
the virtual environment.

![Simulated calculus problem with the candidate answers in the WeBWorK Preview table](docs/images/offline-preview.png)

The demo uses simulated coursework and leaves the attempt count at zero.

## Work with real courses

The [student guide](docs/student-guide.md) covers your teacher-provided links,
student credentials, Docker on a Raspberry Pi or other host, data-only mode,
Claude, Telegram, and updates.

## Development

Run `.venv/bin/python -m pip install -r requirements-dev.txt` followed by
`.venv/bin/python -m pytest -q`. Use the virtual environment's Python path for
your operating system. The test suite uses simulated coursework.
