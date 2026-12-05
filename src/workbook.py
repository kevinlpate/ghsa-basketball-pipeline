"""Excel workbook (one per update). Records are text with an en dash so Excel never turns 5-2 into May 2."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

HEAD = PatternFill("solid", fgColor="1F3A5F")
OURS = PatternFill("solid", fgColor="FFF4CC")


def _sheet(wb, title, df, pct=(), dec1=(), dec3=(), widths=None, highlight=None, note=None):
    ws = wb.create_sheet(title[:31])
    r0 = 1
    if note:
        ws.cell(row=1, column=1, value=note).font = Font(italic=True, color="555555")
        r0 = 3
    for j, c in enumerate(df.columns, 1):
        cell = ws.cell(row=r0, column=j, value=c)
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = HEAD
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for i, row in enumerate(df.itertuples(index=False), r0 + 1):
        hi = highlight is not None and highlight(row)
        for j, (c, v) in enumerate(zip(df.columns, row), 1):
            if pd.isna(v) if not isinstance(v, (list, tuple)) else False:
                v = None
            cell = ws.cell(row=i, column=j, value=v)
            if c in pct: cell.number_format = "0.0%"
            elif c in dec1: cell.number_format = "0.0"
            elif c in dec3: cell.number_format = "0.000"
            if isinstance(v, str) and "–" in v:
                cell.number_format = "@"
            if hasattr(v, "year") and not isinstance(v, str):
                cell.number_format = "ddd mmm d"
            if hi: cell.fill = OURS
    ws.freeze_panes = ws.cell(row=r0 + 1, column=2)
    for j, c in enumerate(df.columns, 1):
        w = (widths or {}).get(c)
        if w is None:
            vals = [len(str(c))] + [len(str(x)) for x in df[c].head(300) if x is not None]
            w = min(max(8, max(vals) + 2), 34)
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[r0].height = 30
    return ws


def build(path, games, results, rankings, odds, notes, my_teams):
    wb = Workbook(); wb.remove(wb.active)
    ours = lambda row: any(t in my_teams for t in (getattr(row, "Away", None), getattr(row, "Home", None), getattr(row, "Team", None)))
    _sheet(wb, "Games This Week", games, pct=("Win Prob",), dec1=("Spread",), highlight=ours,
           widths={"Predicted Score": 34, "Away": 24, "Home": 24})
    _sheet(wb, "Last Results", results, pct=("Pregame Win Prob",), highlight=ours,
           widths={"Away": 24, "Home": 24})
    for g, lab in (("M", "Boys Rankings"), ("F", "Girls Rankings")):
        d = rankings[rankings.Gender == lab.split()[0]].drop(columns="Gender")
        _sheet(wb, lab, d, pct=("Playoff Team Match", "Elite Team Match"), dec1=("Power", "Power ± (80%)", "Offense", "Defense",
               "PPG", "Opp PPG", "Trend (pts)", "WAPT", "Schedule Strength"), dec3=("WBHF Résumé", "Colley", "GHSA PSR"),
               highlight=ours, widths={"Team": 26, "Best Win": 30, "Losses To": 40})
    _sheet(wb, "Projected PSR", odds, pct=("Top 32 (in field)", "Top 16 (host Rd 1)", "Top 8", "No. 1"),
           dec3=("PSR Now", "Projected PSR"), highlight=ours, widths={"Team": 26},
           note="Projected GHSA PSR through the regular season (region tournaments not simulated). "
                "Region champions are also guaranteed a top-16 seed, which this does not model.")
    ws = wb.create_sheet("Notes")
    for i, (k, v) in enumerate(notes, 1):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        c = ws.cell(row=i, column=2, value=v); c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 24; ws.column_dimensions["B"].width = 120
    wb.save(path)
