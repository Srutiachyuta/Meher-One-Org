# Protected core systems

These standing instructions apply to every task in this project.

- Do not edit the login system, including authentication, OTP, 2FA, login and
  logout handlers, session storage, credentials, or Telegram account connections.
- Do not edit the download system, including link parsing, post retrieval, batch
  processing, media downloads, uploads, transfer scheduling, progress, cancellation,
  retries, temporary file handling, or transfer performance settings.
- Preserve these systems' behavior when editing shared files such as `main.py`.
  Avoid incidental changes from formatting, refactoring, dependency updates,
  configuration changes, or new hooks. Keep new features isolated.
- If a request requires a core change, stop before editing that part. Explain
  what would change and why, and obtain explicit approval for that specific
  change. A general feature request or permission to push does not grant this
  approval.
- Review the diff against the starting state before finishing. Preserve existing
  uncommitted work. Do not revert, commit, push, or deploy pending core changes
  without the user's explicit approval.
