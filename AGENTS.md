## Installer performance

For targeted token counter updates, use `bash install.sh --detect`
and verify prerequisite versions before reuse. If detection fails or a
prerequisite is missing, stale or uncertain, run its setup and verify again.
Honor explicit updates and reinstalls. Skip unrelated setup.

If Rust targets are added, batch compatible targets per Cargo workspace and profile in
one `cargo build --locked` invocation. Let Cargo schedule jobs and reuse
its cache. Show progress and lock waits on stderr, keeping stdout clean.
Measure link-time optimization costs before changing release settings.

Verify clean, repeated and overlapping installs in isolation. Inspect shared
build directories and final outputs. Simulate detection and build failures
to confirm stale artifacts cannot mask errors.
