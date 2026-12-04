# Methodology

Day zero is the last day of a scheduled policy meeting. Count Monday-Friday,
including market holidays. The six weekdays before the next meeting are -6 to -1;
week zero is -1 through 3. Unscheduled and cancelled events do not reset the clock.
Dates outside -6 through 33 stay in the shared file with explicit exclusion flags.

The production calendar is built from Fed records. A separate implementation of
the authors' published lag/lead code uses only their meeting-date facts. An outer
join compares all original-sample weekdays before exclusions. Predeclared
acceptance thresholds are zero label errors and zero missing dates. Pipeline tests
check those criteria as well as small, explicit edge cases.

The validation table shows annual coverage and errors. The figure plots mismatch
rates by author cycle day alongside their comparison counts. Complete agreement
supports using the calendar downstream; it does not validate returns or establish
out-of-sample persistence of the return pattern.
