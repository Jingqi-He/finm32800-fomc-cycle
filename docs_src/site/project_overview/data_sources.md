# Data sources

- [Federal Reserve historical meeting records](https://www.federalreserve.gov/monetarypolicy/fomc_historical.htm): event headings, dates, types and original labels through 2020.
- [Federal Reserve meeting calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm): later meeting dates and upcoming scheduled context.
- [Published replication supplement](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12818): calendar-only projection of the authors' meeting flags and separately implemented Stata cycle-label rules. Hashes and original grid coverage are recorded in `data_manual/author_reference_provenance.json`.
- [September 15, 2003 agenda](https://www.federalreserve.gov/monetarypolicy/files/FOMC20030915Agenda.pdf): independent evidence for treating the communications-practices session separately from the next day's policy decision.
- NYSE session calendar from the pinned `pandas-market-calendars` package: weekday closures. The cycle clock still counts these days.

The author reference does not feed the production calendar. The full replication
input and its market/vendor series are not included in the repository or site.
