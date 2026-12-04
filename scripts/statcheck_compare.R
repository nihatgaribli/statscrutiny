# Run statcheck (Nuijten & Epskamp) with its default settings on one result per line.
# Called by scripts/compare_statcheck.py.
# Usage: Rscript scripts/statcheck_compare.R <input.txt (UTF-8, one result per line)> <output.csv>
args <- commandArgs(trailingOnly = TRUE)
suppressMessages(library(statcheck))
lines <- readLines(args[1], encoding = "UTF-8")
res <- statcheck(lines, messages = FALSE)  # defaults: two-tailed, alpha .05, pEqualAlphaSig, pZeroError
res$statcheck_version <- as.character(packageVersion("statcheck"))
res$r_version <- paste(R.version$major, R.version$minor, sep = ".")
write.csv(res, args[2], row.names = FALSE, fileEncoding = "UTF-8")
