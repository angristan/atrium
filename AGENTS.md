This is a three-package Blood workspace (`workspace.blood`):

- `sdk/` (`matrix` package): Pure Matrix SDK (CS API, store, SQLite persistence, Olm/Megolm E2EE, formatting, custom emotes). Must not depend on `app/`, UI packages, or macOS FFI.
- `app/` (`atrium` package, entry `atrium.main`): Atrium native macOS and Linux desktop client depending on `matrix` via workspace path `../sdk`.
- `bench/` (`atrium_bench` package): Deterministic Matrix SDK workloads. Keep it independent of the app, UI, live accounts and homeservers.

Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide packages` for workspace conventions.
Use the Blood version pinned in `workspace.blood`. Run `blood pkg fetch` after a fresh checkout or lockfile change. Use `./scripts/test.sh` for local edits or `./scripts/test.sh path/to/file_tests.blood -k 'name'` for a single test. Run `./scripts/check.sh` from the root before pushing for frozen checks, lint and tests across all packages.
Run `blood --frozen run --release atrium_bench.main` for SDK benchmarks. See `docs/benchmarks.md`.
For the graphical Linux client, run `nix build --no-link --print-out-paths -f .` on x86-64. Use `nix build --no-link -f . tests.graphics` for offscreen, X11 and Wayland checks. See `docs/development.md` for desktop services and isolated Synapse tests.
On a Mac, use `./scripts/build-app.sh --dev` during development and `./scripts/build-app.sh` to build, sign and verify the release bundle.
