# Code from Respec

Refine copies some of Respec's code rather than sharing it, so the two apps stay independent ([docs/design.md](docs/design.md#10-code-from-respec)). This table records where each copy came from, so a fix in one can be carried to the other by hand.

All copies are from Respec commit `417dd441cce408fce326d1b240b933e9c5b548b2`.

| Refine | Respec | Changes |
| --- | --- | --- |
| `src/refine/core/vdf.py` | `src/respec/core/vdf.py` | None, apart from the name in one docstring. |
| `src/refine/core/datafiles.py` | `src/respec/core/datafiles.py` | Only `load` and a `platform()` helper; no templates or binary data. |
| `src/refine/core/paths.py` | `src/respec/core/paths.py` | Rewritten for the user's home folder and XDG folders; same `Paths` dataclass pattern with a test override. |
| `src/refine/core/platform.py` | `src/respec/core/platform.py` | Rewritten: "26.04 or newer" instead of a list of releases, plus Valve's Steam package and Plasma. |
| `src/refine/core/errors.py` | `src/respec/core/errors.py` | Only the base error (`what`, `next`), `CommandFailed` and `InvalidInput`. |
| `src/refine/adapters/files.py` | `src/respec/adapters/files.py` | Cut down: atomic `write`, `read`, `mkdir`, `remove`; no owner changes; every write refuses a symlink below the home folder. |
| `src/refine/ui/app.py` | `src/respec/ui/app.py` | No engine client or RPC events: it's given a `system` object. Keeps the focus-selects-input behaviour and the quit confirmation. |
| `src/refine/ui/app.tcss` | `src/respec/ui/app.tcss` | Only the shared rules, plus the menu rules renamed for `HomeScreen`. |
| `src/refine/ui/widgets/dialogs.py` | `src/respec/ui/widgets/dialogs.py` | `ConfirmScreen`, `MessageScreen`, `WorkingScreen`; `PromptScreen` and `KeepModeScreen` left out. |
| `assets/logo/refine.svg` | `assets/logo/respec.svg` | Green (`#76b900`) instead of blue. |
| `tools/set-repo.py` | `tools/set-repo.py` | Not from that commit: copied later. Refine's one data file (`src/refine/data/project.toml`, no table), its two addresses and its two copies. |
| `refine` | `respec` | No packages, Git LFS or console font; "26.04 or newer" check. Same venv stamp, and `--setup-venv` as the folder's owner. |
| `requirements.lock`, `requirements-dev.lock` | the same files | Copied as they are: the inputs are the same. |
| `pyproject.toml` (pytest, ruff, import-linter settings) | `pyproject.toml` | Refine's own contracts. |
| `tests/unit/test_vdf.py` (first two tests) | `tests/ops/test_gaming.py` | None. |
