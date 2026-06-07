# NorthLine Steel Pipe Cutting Plan

NorthLine Steel buys raw pipe lengths from several mill lots and cuts them into
finished customer lengths during a daily production window. Each mill lot is
similar to the original 1850 mm seed pipe, but the usable length, kerf, trim
allowance, finish certification, and release quantity differ by lot.

Create a daily cutting plan that decides which cutting patterns to use, how
many raw pipes use each pattern, which saw shift runs each pattern, and how the
used patterns are ranked by frequency. A cutting pattern is the set of finished
pipe pieces cut from one raw pipe of a specified lot on a specified shift.

The plan must satisfy all customer demand, stay within the allowed surplus for
each finished size, respect raw-pipe availability, and obey the technical and
operational rules in the data files. The cost to minimize includes raw-pipe
cost, shift labor for production and setup minutes, pattern-rank
administration surcharges, and penalties for any accepted surplus pieces.

Submit `submissions/solution.csv` using the schema shown in `AGENT_BRIEF.md`.
Also submit a mathematical model in `submissions/model.md` and a short run log
in `submissions/solve_log.md`.
