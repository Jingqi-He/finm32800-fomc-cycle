"""Predeclared Part A acceptance criteria, set before author-label reconciliation.

Date labels are integers, so agreement must be exact. No data-dependent tolerance
or silent date shifts are allowed. Reference counts are from the supplied paper,
Section 2 and Figure 1, for the 1994-2016 replication sample.
"""

MAX_LABEL_MISMATCHES = 0
MAX_UNMATCHED_COMPARABLE_DATES = 0
EXPECTED_REPLICATION_MEETINGS = 184
EXPECTED_REPLICATION_ANALYSIS_DAYS = 5997
MAX_PAPER_CYCLE_DAY = 33
EVEN_WEEKS = (0, 2, 4, 6)
