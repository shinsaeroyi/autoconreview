# Paper Agent

A lightweight journal monitor for `Automation in Construction`.

It fetches the latest papers from the journal, builds a simple HTML briefing, and can be scheduled to run every day at 9:00 AM on Windows.

## What It Does

- Monitors `Automation in Construction`
- Shows the latest papers with title, publication date, DOI, and source link
- Keeps a stacked briefing history in the generated HTML view
- Opens the latest HTML briefing with a double-click launcher

## Files

- `scripts/paper_brief.py`: fetches the latest papers and builds the HTML briefing
- `paper_brief_config.json`: basic journal configuration
- `run_paper_brief.bat`: one-click launcher for Windows
- `reports/latest_paper_brief.html`: generated briefing output

## Requirements

- Windows
- Python 3.10+
- Internet access

## Run Locally

1. Open a terminal in this folder.
2. Run:

```powershell
python scripts\paper_brief.py
```

Or double-click:

```text
run_paper_brief.bat
```

## Daily 9:00 AM Schedule

You can create a Windows scheduled task with:

```powershell
schtasks /Create /SC DAILY /TN "PaperAgentJournalBrief" /TR "'C:\path\to\run_paper_brief.bat'" /ST 09:00 /F
```

## Notes

- Generated files in `reports/` are ignored by Git except for the placeholder file.
- Local state in `data/paper_brief_state.json` is ignored by Git because it is user-specific.
