# Contributing to statscrutiny

Thank you for helping. statscrutiny is maintained by one person, so replies may take a few days.

## Reporting a problem

Open an issue at https://github.com/nihatgaribli/statscrutiny/issues with

- the printed numbers exactly as they appear (as text, keep trailing zeros),
- the function call or command you ran and its output,
- what you expected and why (e.g. the value from another tool, or the article's own statement).

A result that is flagged `inconsistent` but should not be (a false alarm) is treated as a serious bug: the
package is designed to flag only results that are inconsistent under every reasonable reading.

## Asking for help

Open an issue with the label `question`.

## Proposing changes

1. Fork the repository and create a branch.
2. Install in editable mode with the test dependencies: `pip install -e ".[test]"`.
3. Add tests for every change in behaviour (`tests/`). A new check needs examples of consistent,
   inconsistent, unresolved and unassessable results, including boundary cases of rounding.
4. Run `python -m pytest`. `tests/test_statcheck_agreement.py` runs only when R and the statcheck package
   are installed; otherwise it is skipped.
5. Describe the change in `CHANGELOG.md` under "Unreleased" and open a pull request.

Design rules every check follows:

- printed numbers are passed as strings and treated as intervals (rounding or truncation);
- a result is `inconsistent` only if no reasonable convention or supported interpretation reproduces it;
- readings that the article does not rule out give `unresolved`; checks that do not apply give
  `unassessable`, never `consistent`.

## Code of conduct

Be respectful and constructive. Harassment of any kind is not tolerated; the maintainer may remove comments
or block participants who do not follow this rule.
