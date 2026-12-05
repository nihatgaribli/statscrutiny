# As statcheck_compare.R, but with pZeroError = FALSE (a reported "p = .000" is not counted as an error).
# Usage: Rscript scripts/statcheck_compare_nozero.R <input.txt> <output.csv>
args <- commandArgs(trailingOnly = TRUE)
suppressMessages(library(statcheck))
lines <- readLines(args[1], encoding = "UTF-8")
res <- statcheck(lines, messages = FALSE, pZeroError = FALSE)
res$statcheck_version <- as.character(packageVersion("statcheck"))
write.csv(res, args[2], row.names = FALSE, fileEncoding = "UTF-8")
