# Changelog

## Unreleased

- Reject more refusals and apologies, and code wrapped in a chatty reply, instead of saving them as source.
- Question a rollback once, then accept it. A file you name in Make Changes can go back to its previous version straight away.
- Match the file path in Make Changes without regard to case or surrounding spaces. If the path is not in the project, show the file list.
- Pause instead of reporting COMPLETE when the review passes but a requested change was never written.
- Ask the reviewer to check that the latest requested change is present.

## 2.2 · Release candidate

- Renamed the project to Shortcuts-harness. The existing iCloud share, installed shortcut and project folders keep their original names.
- Added an iCloud installation link, a QR code and a [user guide](docs/USAGE.md) covering models, editing, export and recovery.
- Translated shortcut menus, prompts, progress notifications, errors, project reports and review instructions to English. Existing source text and saved project content are preserved.
- Added a Recent Projects picker for the last 20 names and a project menu for continuing, editing, exporting, inspecting, copying and importing changes. Open from Files still accepts a saved request or snapshot.
- Kept ChatGPT as an explicit model option with a sharing notice. Auto uses Apple Intelligence only.
- Separated fixture and benchmark recovery from production storage. The native resume test now loads a project through the picker.
- Made the generator independent of archived V5 shortcuts. Added public installation and source packages with SHA-256 checksums.
- Added a direct signed download, an example project, troubleshooting steps and the MIT license to the public distribution.
