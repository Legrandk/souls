# Souls

A small terminal client for connecting to Soulseek, searching shared files, queuing downloads, and watching download progress.

## Requirements

- macOS 10.15 Catalina or newer, or Linux, with Python 3.10+
- A Soulseek account
- Terminal with a UTF-8 capable terminal emulator

This is distributed as a Python package rather than a signed Mac installer. It does not require Developer ID. On Catalina, install a supported Python version from [python.org](https://www.python.org/downloads/macos/) first; the system Python is not suitable.

## Install and run

From the project folder, run:

```sh
./souls.sh
```

On first launch, the script creates a local virtual environment and installs the app and its dependencies. It requires Python 3.10 or newer. On Catalina, install a supported Python version from [python.org](https://www.python.org/downloads/macos/) first. Later launches reuse the environment.

To run the module directly from a source checkout instead:

```sh
python3 -m pip install --user .
python3 -m soulseek_tui
```

At first launch, enter your Soulseek username and password and choose a download folder. The username and folder are saved in the user config directory. The password is saved to the operating system keychain when available; if keychain storage is unavailable, it is requested on the next launch.

## Controls

- `/` — start a network search
- `c` — open configuration to edit account details and the download directory
- Up/Down or `j`/`k` — select a result
- Enter or `d` — queue the selected file
- `t` — open transfers; `Esc` or `t` returns to search
- Page Up/Down and Home/End — navigate search results or transfers
- `x` — cancel selected transfer (confirmation required; partial data may be deleted)
- `r` — retry eligible transfer; queued transfers are paused and requeued
- `q` — quit

Search results show shortened display paths, with transfer states indicated by color and markers. The file inspector shows the selected file's original remote path, size, peer, available metadata and transfer status. The footer summarizes transfers; press `t` to browse the complete live list. Repeated queue requests for the same peer and remote path are ignored.

The configuration screen saves the Soulseek username and password and reconnects with them. The username is stored in the app config; the password is stored in the system Keychain when available. The download directory is applied to newly queued downloads immediately. Existing transfers keep their current destination.

Library warnings are written to `soulseek-tui.log` in the app configuration directory so they do not overwrite the terminal interface. On macOS, this is `~/Library/Application Support/soulseek-tui/soulseek-tui.log`.

## Tests

Run the standard-library unit tests with:

```sh
python3 -m unittest discover -s tests -v
```

Transfers are grouped by state and the inspector shows available queue and file details. STALE indicates at least 12 hours continuously observed in QUEUED during the current session; it is not a server-reported waiting time. Retrying may lose the remote queue position. Completed transfers cannot be cancelled or retried from the UI.

### Download organization

By default, new destination paths include the final remote directory (for example `Album/track.flac`). In configuration, select **Organize downloads by folder** and press Enter to toggle between grouped and flat downloads. The preference is saved locally. Existing assigned local paths are not moved; queued transfers without an assigned path use the strategy in effect when the library resolves their destination. Duplicate names are handled by the library's numbering strategy.

### Default search extension

The default extension is `flac`. Change **Default file extension** in Configuration, or clear it to search all formats. Souls appends the default to network searches and checks the actual file suffix locally. A common extension at the end of the query (such as `mp3` or `jpg`) overrides the default; for any custom extension use `.ext` as the final token. The filter is fixed when the search is submitted.

### Transfer selection and history

Press Space to mark or unmark cancellable transfers. Press `x` to cancel all marked transfers (or the current one if none are marked), then `y` to confirm. Partial downloads may be deleted by cancellation. The cursor stays at the same list index after cancellation rather than following the aborted transfer. On clean shutdown, completed transfer records are removed before the cache is saved; completed files remain on disk. Pending and other non-completed records are retained.
