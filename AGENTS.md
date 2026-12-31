This is a two-package Blood workspace (`workspace.blood`):

- `sdk/matrix/` (`matrix` package): Pure Matrix SDK (CS API, store, SQLite persistence, Olm/Megolm E2EE, formatting, custom emotes). Must not depend on `app/`, UI packages, or macOS FFI.
- `app/` (`crimson` package, entry `crimson.main`): Atrium native macOS desktop client depending on `matrix` via workspace path `../sdk/matrix`.

Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide packages` for workspace conventions.
Run `blood check`, `blood lint`, and `blood test` from the repository root (all auto-sync disk across both packages).
Build and sign `Atrium.app` with `./scripts/build-app.sh`.
