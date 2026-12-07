# MacPyUninstaller

MacPyUninstaller is a macOS command-line tool that helps uninstall applications by removing the application and any associated leftover files.

The program reads the application's `Info.plist`, identifies the bundle ID, and searches common user and system library locations for leftovers. Before removing anything, it displays a report with the path, size, and confidence level of each item. Removed items are sent to the Trash instead of being permanently deleted.

## Features

- Resolves applications by name in `/Applications` or `~/Applications`, or by full path.
- Identifies applications by bundle ID and name.
- Detects related files and folders in caches, preferences, containers, logs, LaunchAgents, and other locations.
- Classifies matches as **high** or **low** confidence.
- Displays a report with the item count, estimated size, and match reason.
- Lets you review and select individual items.
- Supports `--dry-run` mode to generate a report without removing anything.
- Prevents removal of Apple system applications.
- Checks whether the application is running before removal.
- Unloads related user LaunchAgents when possible.
- Uses Finder to move items to the Trash and falls back to `~/.Trash`.
- Records each removal in a JSON file in `~/.mac_uninstaller_logs/`.

## Requirements

- macOS
- Python 3
- Permission to access the directories being searched

To locate files in protected directories such as `~/Library/Containers`, you may need to grant **Full Disk Access** to Terminal or to the application used to run the script.

## Installation

Clone the repository and enter the project directory:

```bash
git clone https://github.com/brenoplucena/MacPyUninstaller.git
cd MacPyUninstaller
```

The script only uses the Python standard library. No external dependencies are required.

## Usage

Pass the application name:

```bash
python3 MacPyUninstaller.py Exemplo
```

The program first searches `/Applications`, then `~/Applications`.

You can also pass the full path:

```bash
python3 MacPyUninstaller.py /Applications/Exemplo.app
```

### Preview the report only

Use `--dry-run` to list potential items without removing anything:

```bash
python3 MacPyUninstaller.py Exemplo --dry-run
```

### Remove high-confidence items

Use `--yes` to automatically select every item classified as high confidence without asking for confirmation:

```bash
python3 MacPyUninstaller.py Exemplo --yes
```

The application must be closed before removal. The program stops if it detects that the application is running.

## Item selection

In interactive mode, the report shows numbered items and prompts you to choose what should be removed:

- Press **Enter** to remove only high-confidence items.
- Enter `todos` to select every item found.
- Enter `nenhum` to cancel.
- Enter comma-separated numbers to select specific items.

Low-confidence matches are based only on the application name and may belong to another program. Review these items before selecting `todos` or entering their numbers manually.

## Confidence levels

- **High confidence:** the file or directory name contains the bundle ID found in `Info.plist`, or the item is the application itself.
- **Low confidence:** the name matches the application name or package name, but is not confirmed by the bundle ID.

Not every associated file is detected. The program does not know each application's internal uninstall mechanism.

## Locations searched

The scan includes, among others, the following locations:

- `~/Library/Application Support`
- `~/Library/Caches`
- `~/Library/Preferences`
- `~/Library/Saved Application State`
- `~/Library/Logs`
- `~/Library/Containers`
- `~/Library/Group Containers`
- `~/Library/Application Scripts`
- `~/Library/LaunchAgents`
- `/Library/Application Support`
- `/Library/Caches`
- `/Library/Preferences`
- `/Library/LaunchAgents`
- `/Library/LaunchDaemons`
- `/Library/PrivilegedHelperTools`

For LaunchDaemons, the script does not remove the service by itself. When applicable, it prints the `launchctl` command needed to unload the service.

## Logs

After removal, the script writes a record to:

```text
~/.mac_uninstaller_logs/
```

The file name includes the application name and operation time. The JSON contains the application path, information read from `Info.plist`, and the items actually moved to the Trash.

## Safety and limitations

- The script blocks applications whose bundle ID starts with `com.apple.` or that are inside `/System`.
- Items are sent to the Trash and can still be restored manually before it is emptied.
- Name matching can produce false positives.
- Hidden files, data stored outside known locations, and leftovers with no clear textual relationship may not be found.
- Receipts for installed packages may be displayed for information, but the script does not automatically remove every file recorded by the installer.
- You must empty the Trash to permanently free disk space.

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE).
