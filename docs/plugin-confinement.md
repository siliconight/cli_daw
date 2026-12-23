# Plugin confinement

**Decision (milestone 1.7):** plugins run in a Windows AppContainer inside a job object
by default. Surge XT 1.3.4, Surge XT Effects 1.3.4 and sfizz 1.2.3 load, render, and save and
restore settings this way.

| Action by a plugin | Confined (default) | `--trusted` |
|---|---|---|
| Read your files | Blocked | Allowed |
| Write outside its temporary job folder | Blocked | Allowed |
| Use the network | Blocked | Allowed |
| Start another program | Blocked | Blocked |
| Use more than 6 GB of memory | Stopped | Stopped |
| Keep running after a timeout or cancel | Stopped | Stopped |
| See your other environment variables | Blocked | Blocked |

`tests/test_catalog.py` checks files, network and program launch with a probe plugin that
attempts each one. The same probe succeeds at the first three when trusted, which shows
that it can detect access. The memory limit is set but has no test yet.

## How it works

- The engine and the plugin's own folder are shared read-only with one container named
  `cli-daw.worker`. This adds a permission entry to those folders; existing entries stay.
- Saved settings and patches are copied into a private job folder. Results are written
  there, checked, and only then copied to where you asked.
- Windows' standard folders (Documents, ProgramData, application data) point to empty ones in the job folder. Some
  plugins, like OB-Xf, stop if one of them is missing.
- A plugin that needs more than this fails with a clear error. You can then choose
  `daw plugins approve PATH --trusted`.

- To play an SFZ instrument, its folder is shared read-only too. `daw` refuses to share a
  whole drive, your user folder, or folders like Documents and Downloads.

## What remains possible

- Shared folders stay shared after a render, so any confined plugin run later can also
  read those sounds and plugins.
- A confined plugin can still read what Windows lets every AppContainer read, including
  Windows itself and most of Program Files.
- It shares your desktop session, so this does not defend against attacks on Windows
  itself. Approve only plugins you have a reason to trust.
- A plugin installed elsewhere that keeps sounds in a separate folder may not find them
  while confined.
- Live playback from inside the container is untested. Milestone 4.1 covers it.
