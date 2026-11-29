# Security Policy

## Scope & Data Model

**Problem Solving — Practice Sequence** runs strictly locally inside Anki Desktop:
- Zero third-party servers, telemetry, or external network requests.
- Sequence data (`SequenceState`) and collection-synced records (`PSS Internal Data` notes) reside inside the user's Anki database and sync only through standard AnkiWeb collection synchronization when initiated by the user.
- Card HTML rendering escapes user-supplied fields (`html.escape`) and avoids dangerous unescaped injection across Preview, Analytics, and Journey WebViews.

## Supported Versions

Only the latest release / release-candidate on `main` receives active security and bug fixes (`0.9.0rc4+` / upcoming `0.9.x` & `1.x`).

## Reporting a Vulnerability

If you discover a security issue (for example, template XSS, unsafe file path traversal in backup/undo handling, or unintended collection data corruption):
1. **Do not** open a public issue containing exploit details or private collection backups.
2. Report privately to the maintainer via GitHub Private Vulnerability Reporting on the repository (or contact `@Abdo-1337` cleanly with minimal reproducible steps, Anki Desktop version, OS, and add-on version).
3. Include logs only after sanitizing personal collection titles, file paths, or tokens.
