"""
Nascent bid skills, built into the web app.

Each module ports one of Parthav's Claude skills to run here on Gemini:
  bnb.py        — Bid/No-Bid form (bid-no-bid-v2 rules)
  prebid.py     — final Pre-Bid Query letter (pre-bid-queries rules)
  forms.py      — bid forms & annexures package (bid-forms)
  proposal.py   — technical proposal + TQ self-score + compliance matrix (bid-proposal)
  finalcheck.py — read-only pre-submission check of a finished bid package (bid-final-check)
  excel.py      — presentable Excel tracker (excel-presentable)
Shared: docstyle.py (Word house style), lint.py (doc_lint quality gate), textstore.py (full RFP text), xlstyle.py.
"""
