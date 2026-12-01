# ESA User Guide

**Strategy answers you can audit.**

## 1. Signing in
Open the web app at `http://localhost:5173/login` and enter your email and password. First-time sign-in creates your workspace and assigns you the `Owner` role.

## 2. Adding Sources
Navigate to **Sources** (`/upload`):
- Upload tabular files (`CSV`, `XLSX`, `JSON`, `Parquet`) or documents (`PDF`, `DOCX`, `PPTX`, `TXT`) up to 200 MB.
- Files transition from `uploaded` -> `processing` -> `ready` (or `error` with a line/sheet error message if malformed).
- Click any source name to inspect its column profile.

## 3. Asking Questions
Navigate to **Threads** (`/chat`):
- Type a question and press `Enter` (`Shift+Enter` for a newline, `Esc` or **Stop** to cancel an active run).
- Use `@` to scope specific sources or `/` for commands (`/analyze`, `/brief`, `/search`).
- Every answer follows the fixed Ledger memo layout: **Answer** -> **Figures** -> **Exhibit(s)** -> **Brief** (when Strategy runs) -> **Coverage and assumptions** -> **Trace**.
- Click any footnote marker (`[1]`, `[2]`, ...) to open the **Evidence panel** and inspect the exact SQL + rows, highlighted document passage, or external URL + retrieval date.

## 4. Watches & Briefs
- **Briefs** (`/reports`): View and download exported PDF/PPTX decision briefs.
- **Watches** (`/watches`): Schedule recurring metric checks with scalar thresholds.
- **Settings** (`/settings`): Switch theme (`System`, `Light`, `Dark`) and inspect workspace details.
