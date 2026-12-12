# Publishing a prepared desktop release

The release bundle contains a curated Git commit, the already-built macOS
Apple Silicon and Windows x64 apps, credits, release notes and checksums.
Preparing the bundle does not contact GitHub. Publication uses those exact
files and does not rebuild the apps or operate a camera.

After the patch fixes and desktop builds are ready, prepare the bundle from
a clean source checkout. Configure the intended Git identity locally. All new
commits must use the prepared source commit's author identity for both author
and committer; no account address is embedded in the publisher. Keep the
README's slop warning.

```sh
python3 tools/run.py lumix_updater_publish_bundle prepare \
  --source /path/to/curated-checkout \
  --base CURRENT_MAIN_COMMIT \
  --mac-receipt /path/to/macos-build/bundle.json \
  --windows-receipt /path/to/windows-build/assembly.json \
  --notes /path/to/RELEASE-NOTES.md \
  --out /path/to/ready-release
```

Preparation requires matching application source and patch catalogs in both
build receipts and archives. It includes only commits after the stated base
in `source.bundle`; the private research checkout is not staged or pushed.
Build checks that were skipped remain recorded as skipped.

The owner publishes with one command:

```sh
python3 /path/to/ready-release/publish.py
```

This requires Git and an authenticated GitHub CLI (`gh`). The script verifies
the local files, fetches into a temporary repository, checks the prepared
commit and identities, then pushes `main` and the version tag atomically.
It uses an ordinary fast-forward push. If GitHub `main` has advanced, rebase
and prepare a new bundle.

The release stays a draft while the archives, credits, notes, source receipt
and checksums upload. Each uploaded file is downloaded and hashed before the
release is published. If uploading fails, rerunning the same command resumes
the draft. Existing assets must match exactly; published releases are never
overwritten. The script does not invoke GitHub build workflows, tests,
firmware, emulators or camera APIs.

The publisher and source bundle are local handoff files. They are not uploaded
as release assets; the source commit is available through the repository.
