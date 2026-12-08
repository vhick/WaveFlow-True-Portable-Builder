# WaveFlow Auto-Latest + shared actions r1

Additive integration for vhick/WaveFlow-True-Portable-Builder v1.1. Keep the original `.github/workflows/build.yml`, scripts and launcher. Copy the contents of this kit into the existing repository and commit in GitHub Desktop. Push to main, then Actions → Build WaveFlow Portable ZIP and PAF (Auto Latest) → Run workflow.

## Inputs
- `release_version`: `latest` (default), or a stable numeric release such as `v2.4.0`.
- `installer_engine`: `custom-nsis` (default), `official`, or `both`. Official refers to the installer toolchain (3.9.26), not certification of this application.
- `package_revision`: `r1` by default. Use r2, r3 etc. for a new release of the same version/engine combination; do not overwrite previous assets.
- `publish`: false by default; true publishes ZIP and installer(s) through shared publisher. Validation-only does not upload artifacts.
- `source_access_confirmed`: must be true if publishing. GPL-3.0-only redistribution requires making complete Corresponding Source available by an appropriate method. The package includes exact commit URL, binary git diff, adapted source scripts, launcher source, build workflow, lockfiles and notices, but is not a full vendored source distribution. Arrange equivalent access to all corresponding source and build materials, including dependency source where required, before enabling publishing. For example, maintain a public source archive/mirror matching the built commit and patches with required source and build materials, linked from the release. If you cannot do this, keep publishing off.

Initial example: version latest, engine both, revision r1. For a downloadable test release, enable publish and confirm source access only after arranging it. Assuming the detected upstream is v2.4.0, tag: `portable-v2.4.0-waveflow-x64-both-r1`. Expected files: `WaveFlowPortable-v2.4.0-win64.zip`, `WaveFlowPortable_2.4.0.0_custom-nsis-r1.paf.exe`, `WaveFlowPortable_2.4.0.0_official-r1.paf.exe`, `SHA256SUMS.txt`.

## Discovery and safety
The official GitHub stable release API selects a numeric non-prerelease tag. `git ls-remote` and the GitHub tag API independently resolve its commit; the clone must match. This is a source build, not an upstream binary download. Git commit integrity is distinct from an upstream binary SHA-256; lockfile and final package SHA-256 are recorded/checked. Tags are revalidated on checkout. This does not establish a cryptographic publisher signature or verify every dependency individually.

The original `scripts/patch_portable.py` and `scripts/package.ps1` are copied and their reviewed v1.8.4 version strings adapted to the selected tag. Original exact/bounded patch checks remain. Any changed anchors stop the build. Source is not silently repackaged or patched around failed guards. The original launcher is compiled unchanged. The new workflow reads Rust and Bun versions from upstream; preserves frozen Bun and Cargo lockfiles, checks Cargo metadata, and rejects changes to lockfiles before packaging. The upstream Tauri wrapper and sync_v2 feature remain; updater is excluded through the existing patch. Future release layouts may need a patch update. This kit has not compiled v2.4.0 on Windows.

The original Data layout and AppID WaveFlowPortable are preserved. Root help.html is included, with a copy in Other for custom NSIS. The same staged app is used for ZIP and PAF. Shared Portable Package Builder and Universal Release Publisher are both pinned to v1.1.1. No upload-artifact in the new workflow; original manual fallback unchanged. A validation-only run has no downloadable package. Build job has contents:write for the shared publisher, despite checkout credentials being disabled; consider isolated publication if you need stricter security boundaries.

## Scheduled checks
Mondays 05:17 UTC (13:17 Philippines), subject to GitHub scheduling. Default is discovery only. After Windows testing and GPL source arrangements, use Settings → Secrets and variables → Actions → Variables:
- WAVEFLOW_SCHEDULED_PUBLISH=true
- WAVEFLOW_SOURCE_ACCESS_CONFIRMED=true
- WAVEFLOW_SCHEDULED_ENGINE=both (or custom-nsis / official)
- WAVEFLOW_SCHEDULED_REVISION=r1

Matching published releases are skipped; a conflicting/incomplete release or orphan tag stops a publishing run. New revisions allow safe rebuilds. No automatic pruning.

## Runtime checklist
WaveFlow 2.0 and 2.4 migrate libraries/profiles. Back up the complete portable Data directory before opening an updated application. Never downgrade using a migrated database; restore the pre-upgrade backup instead. Test fresh ZIP and both installers in separate directories first. Quit from tray completely before upgrade. Test library scan, FLAC/MP3, playlists, artwork, plugins, settings, WASAPI, WebView2, tray exit and relocation. Verify early database and logs are under Data; inspect TraceGuard. Existing/custom cache paths may point outside Data and absolute music paths may need reselecting. Do not run installed and portable WaveFlow together. No zero-host-trace guarantee. The official source engine does not imply official certification. Both installer upgrade behaviors need Windows testing.

## Validation
Offline tests cover version selection, tag/asset conflict protection, adapter anchors, toolchain parsing and PE architecture checks. The tests in the original repository run in the Windows workflow, as do the real patch guards against checked-out upstream source. Windows compilation, installer execution and library migration are not tested locally.
