# Guardian development rules

- Work in `~/Projects/guardian` and preserve existing Git history. Use local Conventional Commits.
- Run relevant tests, Ruff formatting and lint checks, mypy, and staged-diff checks. Review staged paths and contents for secrets and unintended changes before committing.
- Keep the Core independent of desktop, Linux and Fedora APIs. Share domain and monitoring code between the CLI and desktop.
- Keep the original MVP observational. The approved Fedora protection milestone allows verified charge-control writes through Guardian’s narrowly scoped Polkit service and explicitly authorized power actions through logind. Firmware settings, swap, bootloader, kernel parameters, Secure Boot and resume configuration require separate explicit authorization. Request fresh approval immediately before a real hibernation test.
- Use synthetic hardware fixtures. Preserve provenance and distinguish missing, configured, measured and calculated data.
- Keep private machine data, reports, virtual environments and generated artifacts out of Git.
- Public distribution, remote creation, pushes, uploads and privileged host changes require explicit authorization.
- After each verified implementation milestone, update the local Guardian installation if needed. Request approval before a privileged install. Preserve preferences, close existing Guardian windows, relaunch from the installed desktop entry, and verify that the launcher opens the updated build.
- Update the documentation and progress checklist with implementation and verification results.
