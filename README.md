# MixMaster v1.0 development source

This tree continues the existing RC2 implementation. Consult [Feature compliance](FEATURE-COMPLIANCE.md) and the [test report](TEST-REPORT.md) for release acceptance status.

## Installation

| Platform | Setup |
|---|---|
| Windows 10/11 x64 | Install x64 Python 3.11 and FFmpeg. Extract the source into a writable folder. Run `install-windows.bat` and then `start-windows.bat`. |
| macOS Intel | Install x86-64 Python 3.11 and FFmpeg. Copy the source into a writable folder. Run `./install.sh` and `./start.sh`. |
| macOS Apple Silicon | Install ARM64 Python 3.11 and FFmpeg. Copy the source into a writable folder. Run `./install.sh` and `./start.sh`. |
| Linux | Install Python 3.11 plus its venv module and FFmpeg using your distribution. Run `./install.sh` and `./start.sh`. |
| Docker | Set `MIXMASTER_TOKEN` in your shell or an untracked Compose environment file. Run `docker compose up --build -d`. Open the local URL and authenticate as `dj`. |

Open http://127.0.0.1:8765. The dependency installer requires access to PyPI. Set `PYTHON` to the absolute path to your Python 3.11 if the shell cannot locate it. `start.sh --headless` and `start-windows.bat --headless` start the same service without opening a browser. On Windows and macOS the recommended terminal commands use native Python architecture.

The CI matrix provisions dependencies, runs the Python suite and builds platform-specific bootstrap packages. These packages rely on separately installed Python and FFmpeg. On Debian, install the package, run `mixmaster --install-deps` and then run `mixmaster`. The macOS disk image contains source setup files. Copy its MixMaster directory off the disk image before installing.

## Storage and migration

Set `MIXMASTER_DATA_DIR` to an absolute writable path to choose a data location explicitly. The defaults are `%LOCALAPPDATA%\MixMaster\Data` on Windows, `~/Library/Application Support/MixMaster` on macOS and `~/.local/share/mixmaster` on Linux, subject to `XDG_DATA_HOME`. Docker uses `/data`.

To migrate, stop RC2, copy its `library.db`, `music`, `models`, `stems`, `inbox`, and `recordings` into your chosen data directory, then launch with that directory configured. If `library.db` is beside the source, MixMaster uses the source folder as the data directory for RC2 compatibility. Keep the original copy until tracks and playlists load.

Read the [user manual](USER-MANUAL.md) for operation, recording, backup and external service requirements.

The unsigned macOS PKG installs source files under `/Applications/MixMaster`. Copy that folder into a writable location before running `install.sh`. The Debian package installs program files under `/usr/share/mixmaster` and uses a per-user virtual environment. The bootstrap packages contain neither Python nor FFmpeg.
