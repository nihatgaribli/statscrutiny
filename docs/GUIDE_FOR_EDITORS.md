# statscrutiny: a step-by-step guide for editors and reviewers

This guide is for people who have never used Python. It takes about 10 minutes the first time and under a
minute per manuscript afterwards. Everything runs on your own computer: the manuscript is not sent anywhere,
so confidential submissions stay confidential.

## 0. Quickest: the browser version (no installation)

Open <https://nihatgaribli.github.io/statscrutiny/>, paste the text, press **Check**. Python and statscrutiny run inside your browser (the first load
takes about 20 seconds); the text you paste is not sent anywhere. The rest of this guide is for checking files
from the command line.

## 1. Install (once)

1. Install Python 3.11 or newer from <https://www.python.org/downloads/>.
   On Windows, tick **"Add python.exe to PATH"** on the first screen of the installer.
2. Open a terminal:
   * Windows: press the Windows key, type `cmd`, press Enter.
   * macOS: open **Terminal** (Applications → Utilities).
3. Type the following line and press Enter:

   ```
   pip install statscrutiny
   ```

   If `pip` is not found, use `py -m pip install statscrutiny` (Windows) or `pip3 install statscrutiny` (macOS).
   To update later: `pip install --upgrade statscrutiny`.

## 2. Turn the manuscript into plain text

* **Word file**: open it in Word, choose **File → Save As**, and pick **Plain Text (.txt)**; accept the default
  encoding (choose **Unicode (UTF-8)** if asked).
* **PDF file**: open it, select all text (Ctrl+A / Cmd+A), copy, paste into Notepad (Windows) or TextEdit
  (macOS, Format → Make Plain Text) and save as `.txt`.

Give it the whole manuscript, including the methods: corrections stated there (for example Greenhouse–Geisser)
are taken into account. Tables are not read. Results that appear only in tables are not checked (see section 6);
if no result is recognised, check the tables by hand.

## 3. Check the manuscript

In the terminal, go to the folder with the text file and run the check. For example, if the file is
`manuscript.txt` on your Desktop:

```
cd Desktop
statscrutiny text manuscript.txt
```

If `statscrutiny` is not recognised as a command, use `python -m statscrutiny text manuscript.txt`
(or `py -m statscrutiny ...` on Windows).

To see only the problems: `statscrutiny text manuscript.txt --only-flags`.
To save the results for Excel: `statscrutiny text manuscript.txt --format csv > results.csv`.

## 4. Read the output

Each line is one result found in the text, followed by its status and the reason. Lines that start with `!!`
are flags.

| Status | What it means | What to do |
| --- | --- | --- |
| `inconsistent` | The printed numbers cannot all be right under any rounding convention or reasonable reading. | Ask the authors to check the value (template below). |
| `unresolved` | The numbers disagree as printed but would agree under another reading that the manuscript does not rule out (for example a Welch or Greenhouse–Geisser correction, a post hoc adjusted p, or a confidence interval from a different method). | If it matters, ask the authors how the number was obtained. |
| `consistent` | The numbers agree. | Nothing. This does not prove that they are correct. |
| `unassessable` | The check does not apply (e.g. an adjusted p-value). | Nothing; the tool could not look at this result. |

"changes significance at alpha" in the reason means that the error would change a significant result into a
non-significant one or the reverse.

## 5. Asking the authors

A flag is a reason to ask, not evidence of misconduct. First check the flagged result against the manuscript
(including its methods). An `unresolved` result needs a query only if the number matters for the conclusions.
Suggested wording for an `inconsistent` result:

> The P value reported for [paste the result] cannot be reproduced from the reported statistic under any
> rounding convention. Please check the value or the analysis, and correct it if necessary.

Please do not publish or forward flags before the authors have had a chance to respond.

## 6. What statscrutiny reads, and what it does not

It reads, in running text:

* test results in APA style: `t(28) = 2.20, p = .036`, `F(2, 57) = 3.41, p = .040`, `r(48) = .35, p = .013`,
  `χ2(1, N = 120) = 4.20, p = .040`, `z = 2.45, p = .014`, `t(30) = 1.20, ns`;
* estimates with confidence intervals as in medical journals: `OR 1.85, 95% CI 1.12–3.05, P = .016`,
  `HR, 0.72; 95% CI, 0.55 to 0.94; P = .09`, `mean difference −2.3 (95% CI −4.1 to −0.5)`.

It does not read tables, figures, or results written in other forms (for example "the difference was
significant (p < .05)" without a test statistic). In a pilot on 200 recent open-access articles, about one in five
reported results that it could read in the text.

Other checks (GRIM and GRIMMER for means and SDs, percentages, sums, sample sizes, 2 × 2 tables) need the numbers
to be entered by hand; see the README for the Python functions.

## 7. Options for confidence intervals

By default, a confidence interval that excludes the null while P ≥ .05 (or the reverse) is `unresolved`, because
the interval and the P value may come from different methods. Add `--ci-same-test` only if you know that every
interval in the text and its P value come from the same Wald-type test (for example, a regression coefficient with a
normal-approximation interval and its Wald P); a model can still report a likelihood-ratio P next to a Wald
interval. Such disagreements are then flagged. `--ci-distribution z` also recomputes P from each interval with the
normal distribution.

## Help

Questions and problems: <https://github.com/nihatgaribli/statscrutiny/issues>.
