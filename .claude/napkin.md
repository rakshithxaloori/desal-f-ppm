# Napkin

## Corrections
| Date | Source | What Went Wrong | What To Do Instead |
|------|--------|-----------------|--------------------|
| 2026-05-25 | self | Added tests under `tests/` but `python -m unittest` discovered zero tests. | Add `tests/__init__.py` so the documented default unittest command imports the test package. |
| 2026-05-25 | self | Plot code looked for `capex_<item>` fields while rows store unit-suffixed fields like `capex_<item>_usd`. | Keep row field naming and plotting field templates aligned, and let CLI tests exercise plotting. |

## User Preferences
- For this repo, the user wants a README-first small Python project.
- Use a local `.venv` for dependency installation and verification.

## Patterns That Work
- Keep desalination model assumptions explicit and editable in code and README.

## Patterns That Don't Work
- (none yet)

## Domain Notes
- Project goal: compare RO desalination CAPEX and annual OPEX line items as feed-water salinity changes in ppm.
