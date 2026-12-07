# Anki Shared Add-ons Publication Readiness

**Target Platform:** AnkiWeb Shared Add-ons Directory (`https://ankiweb.net/shared/addons`)  
**Add-on Package:** `problem_solving_sequence` (`dist/problem_solving_sequence.ankiaddon`, `v1.1.0`)
**Official Docs Consulted (Accessed `2026-11-29`):**
- Official Anki Add-on Docs — *Sharing Add-ons & Manifest Rules* (`addon-docs.ankiweb.net`)
- AnkiWeb Upload Rules & Compatibility Point Version Schema (`ankiweb.net/shared/addons`)

---

## 1. Official AnkiWeb Requirements vs Current Compliance

| Requirement / Recommendation | Source Classification | Current Project Status | Notes |
|---|---|---|---|
| **Package format `.ankiaddon` (ZIP archive)** | Official Requirement | **Compliant** | Built via `scripts/package_addon.sh` (`246,309` bytes). |
| **Files directly at archive root (no top wrapper directory)** | Official Requirement | **Compliant** | Verified by `scripts/verify_ankiaddon.py`: `__init__.py`, `manifest.json`, `config.json`, `deck_organization.py` sit directly at root (`43` files). |
| **Zero `__pycache__` / `.pyc` / runtime cache files** | Official Requirement | **Compliant** | Excluded by `package_addon.sh` and asserted by `verify_ankiaddon.py`. |
| **Package size under AnkiWeb ~150 MB limit** | Official Requirement | **Compliant** | Current `.ankiaddon` is **`240.5 KiB`** (`< 0.2%` of limit). |
| **`manifest.json` present (`package`, `name`, `min_point_version`, `max_point_version`, `branch_index`, `human_version`, `homepage`)** | Official Requirement (non-AnkiWeb) / Best Practice | **Compliant** | `package: "problem_solving_sequence"`, `version: "1.1.0"`, `min_point_version: 240600`, `max_point_version: 0`, `homepage` set cleanly. |
| **GNU AGPLv3-compatible License (`LICENSE`)** | Official Requirement | **Compliant** | Full official **GNU Affero General Public License v3.0** (`661` lines) shipped in root `LICENSE` AND inside `problem_solving_sequence/LICENSE`. |
| **Active verified AnkiWeb author account & manual upload** | Official Requirement | **Pending User Action** | Requires logging into the author's personal verified AnkiWeb account (new accounts may face an initial anti-spam waiting period) and submitting via web upload form. |
| **Description, compatibility note, screenshots & source link on listing** | Community Best Practice | **Ready** | Prepared crisp overview, live Anki `26.05` & responsive screenshots (`docs/evidence/phase15/`, `phase16/`), `README.md`, and issue/support links. |
| **Non-blocking hooks & clean config (`config.json`)** | Community Best Practice | **Compliant** | `config.json` provides clean defaults; hooks fail non-fatally and write bounded logs (`128 KiB` cap). |

---

## 2. Pre-Submission Checklist for the Author

1. Ensure the GitHub repository (`Abdo-1337/problem-solving-practice-sequence`) and `v1.0.0` release are **Public** so the Support Page and embedded screenshot URLs resolve cleanly.
2. Log in to **AnkiWeb** (`https://ankiweb.net/shared/addons`) with your verified maintainer account.
3. Upload `dist/problem_solving_sequence.ankiaddon`.
4. Fill the listing fields honestly:
   - **Supported Anki Versions:** Anki Desktop `24.06+` (verified live on `26.05` Linux Qt6; Windows/macOS API-targeted).
   - **Mobile/Web Disclosure:** State clearly that mobile/AnkiWeb card review supports Hints, Notes, local reflection drafts, and `PSS Internal Data` collection sync, while Sequence Editor, Workspace advancement, and Analytics Hub require Anki Desktop.
   - **Homepage / Source / Support:** `https://github.com/Abdo-1337/problem-solving-practice-sequence`.
5. Record the assigned **numeric AnkiWeb Add-on Code** in `README.md` (`Install via Tools → Add-ons → Get Add-ons…`) after approval!
