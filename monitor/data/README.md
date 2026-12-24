`live.json` and `results.json` are gitignored. They are not created in this tree. A later laptop deploy copies in whichever file it has, then builds. Until then the live board is drawn with every node not started, and each result frame stays empty.

`search.json` is different: it is search data on T_train and T_eval only, written by `monitor/reader/export_m9.py`, and it may be committed here once reviewed. The `/search` page reads it.
