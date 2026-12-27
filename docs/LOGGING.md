# PulseFlow Local Diagnostics

PulseFlow writes a rotating application log under the current user's application
data directory:

- Windows: `%LOCALAPPDATA%\\PulseFlow\\logs\\pulseflow.log`
- Other platforms: `$XDG_DATA_HOME/PulseFlow/logs/pulseflow.log`, falling back
  to `~/.local/share/PulseFlow/logs/pulseflow.log`

The active log is limited to 1 MiB, with up to three rotated files retained.
Logs use UTF-8 and include timestamps, severity, and logger name. Uncaught
Python exceptions are written to the log while the previous exception hook is
preserved so the traceback remains visible on stderr.

## Privacy and support

Logs are local and are not uploaded. Before sharing a log for troubleshooting,
review it for local file paths or other information you do not want to disclose.
Do not add message contents, credentials, cookies, tokens, or other secrets to
diagnostic log messages. The logging foundation intentionally does not record
simulated chat content or database rows.
