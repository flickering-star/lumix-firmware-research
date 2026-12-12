#!/usr/bin/env python3
"""Prepare a portable, prebuilt desktop release; publish only on explicit use.

Preparation is offline. The copied publish.py, invoked without arguments by
the owner, verifies the bundle before contacting GitHub. No camera code runs.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import subprocess
import tempfile
import zipfile

REPOSITORY = "flickering-star/lumix-firmware-research"
REMOTE = "https://github.com/" + REPOSITORY + ".git"
MANIFEST = "PUBLISH-MANIFEST.json"


def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def run(*args, cwd=None):
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or
                           "Command failed: " + args[0])
    return result.stdout.strip()


def git(source, *args):
    return run("git", "-C", str(source), *args)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(source, base, commit):
    git(source, "merge-base", "--is-ancestor", base, commit)
    expected = git(source, "show", "--no-patch", "--format=%ae", commit)
    require(expected, "The prepared source commit needs an author identity")
    rows = git(source, "log", "--format=%H%x09%ae%x09%ce", base + ".." + commit)
    require(rows, "The release needs a source commit after its publication base")
    for row in rows.splitlines():
        _, author, committer = row.split("\t")
        require(author == expected and committer == expected,
                "Every new commit must match the prepared commit's author and committer identity")


def archive_matches(path, source):
    patches = source / "apps/lumix_updater/patches"
    expected = {p.relative_to(patches).as_posix(): sha(p)
                for p in patches.rglob("*") if p.is_file()}
    marker = "/apps/lumix_updater/patches/"
    with zipfile.ZipFile(path) as archive:
        names = [i.orig_filename for i in archive.infolist()]
        require(len(names) == len(set(names)), "Duplicate ZIP member")
        for info, name in zip(archive.infolist(), names):
            require(name == info.filename and not PurePosixPath(name).is_absolute()
                    and ".." not in PurePosixPath(name).parts
                    and "\\" not in name and "\0" not in name,
                    "Unsafe ZIP member")
            require(not name.lower().endswith((".ahx", ".upd", ".bin", ".fw")),
                    "Full firmware must not be shipped in a desktop release")
        catalogs = [n for n in names if n.endswith(marker + "catalog.json")]
        require(len(catalogs) == 1, "Expected one bundled patch catalog")
        prefix = catalogs[0][:-len("catalog.json")]
        actual = {n[len(prefix):] for n in names
                  if n.startswith(prefix) and not n.endswith("/")}
        require(actual == set(expected), "Bundled patch inventory differs from source")
        for relative, digest in expected.items():
            require(hashlib.sha256(archive.read(prefix + relative)).hexdigest() == digest,
                    "Bundled patch differs from source: " + relative)
    return expected["catalog.json"]


def prepare(source, base, mac_receipt, windows_receipt, notes, output):
    source = source.resolve()
    require(not git(source, "status", "--porcelain", "--untracked-files=normal"),
            "Use a clean, curated source checkout")
    commit = git(source, "rev-parse", "HEAD")
    base = git(source, "rev-parse", base + "^{commit}")
    identity(source, base, commit)
    require("slop" in (source / "README.md").read_text().lower(),
            "The requested README slop warning is missing")
    assignments = ast.parse((source / "apps/lumix_updater/__init__.py").read_text())
    versions = [ast.literal_eval(n.value) for n in assignments.body
                if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "__version__" for t in n.targets)]
    require(len(versions) == 1 and re.fullmatch(r"\d+\.\d+\.\d+", versions[0]),
            "Invalid application version")
    version = versions[0]
    require(notes.is_file() and notes.read_text().strip(), "Release notes are missing")
    expected_sources = {p.name: sha(p) for p in (source / "apps/lumix_updater").glob("*.py")}
    receipts = {}
    archives = []
    for platform, receipt_path in (("darwin", mac_receipt), ("win32", windows_receipt)):
        receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
        require(receipt.get("platform") == platform and receipt.get("architecture") ==
                ("arm64" if platform == "darwin" else "x86_64"),
                "Wrong desktop build platform")
        require(receipt.get("source_sha256") == expected_sources,
                "Build receipt uses different application source")
        item = receipt["archive"]
        archive = Path(item["path"])
        expected_name = "Lumix-Firmware-Updater-" + ("darwin-arm64" if platform == "darwin" else "win32-x86_64") + ".zip"
        require(archive.name == expected_name, "Unexpected desktop archive filename")
        require(archive.is_file() and archive.stat().st_size == item["bytes"]
                and sha(archive) == item["sha256"], "Desktop archive differs from its receipt")
        require(archive_matches(archive, source) == receipt["patch_catalog_sha256"],
                "Build receipt uses a different patch catalog")
        require(not receipt.get("camera_contacted") and not receipt.get("published"),
                "Expected local desktop build receipts")
        archives.append(archive)
        receipts[platform] = {"receipt_sha256": sha(receipt_path),
                              "archive": archive.name,
                              "runtime_checks": receipt.get("selftest"),
                              "windows_execution_verified": receipt.get("windows_execution_verified")}
    require(archives[0].name != archives[1].name, "Desktop archive names collide")
    branch = git(source, "symbolic-ref", "--quiet", "HEAD")
    output = output.absolute()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    for archive in archives:
        shutil.copy2(archive, output / archive.name)
    for filename, original in (("CREDITS.md", source / "CREDITS.md"), ("RELEASE-NOTES.md", notes)):
        shutil.copy2(original, output / filename)
    (output / "SOURCE.txt").write_text("Version: " + version + "\nCommit: " + commit +
        "\nTree: " + git(source, "rev-parse", "HEAD^{tree}") + "\nBase: " + base + "\n")
    uploads = [p.name for p in archives] + ["CREDITS.md", "RELEASE-NOTES.md", "SOURCE.txt"]
    (output / "SHA256SUMS").write_text("".join(sha(output / name) + "  " + name + "\n"
                                               for name in uploads))
    uploads.append("SHA256SUMS")
    git(source, "bundle", "create", str(output / "source.bundle"), base + ".." + branch)
    shutil.copy2(Path(__file__), output / "publish.py")
    files = {name: {"bytes": (output / name).stat().st_size, "sha256": sha(output / name)}
             for name in uploads + ["source.bundle", "publish.py"]}
    manifest = dict(schema=1, repository=REPOSITORY, remote=REMOTE,
                    base=base, commit=commit, source_ref=branch, version=version,
                    tag="updater-v" + version, title="Lumix Firmware Updater " + version,
                    files=files, uploads=uploads, builds=receipts,
                    publication_performed=False)
    (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "README.txt").write_text(
        "Publish the committed source and the included desktop archives:\n\n"
        "python3 " + shlex.quote(str(output / "publish.py")) + "\n\n"
        "Requires git and an authenticated GitHub CLI (gh). No builds or camera\n"
        "operations run during publication. A failed upload leaves a draft release;\n"
        "running the same command resumes it. Published releases are never replaced.\n"
        "If main has advanced, rebase and prepare a new bundle. No force push is used.\n")
    print("Prepared " + str(output) + "; nothing was pushed or published.")


def release_json(tag):
    # Query the complete release list so a network/authentication failure is
    # never mistaken for a missing release. Pagination includes older drafts.
    rows = json.loads(run("gh", "api", "--paginate", "--slurp",
                          "repos/" + REPOSITORY + "/releases?per_page=100"))
    matches = [r for page in rows for r in page if r["tag_name"] == tag]
    require(len(matches) <= 1, "Ambiguous GitHub release")
    return matches[0] if matches else None


def publish(folder):
    folder = folder.resolve()
    m = json.loads((folder / MANIFEST).read_text())
    require(m.get("schema") == 1 and m.get("repository") == REPOSITORY
            and m.get("remote") == REMOTE, "Unexpected publication repository")
    require(re.fullmatch(r"\d+\.\d+\.\d+", m["version"]) and
            m["tag"] == "updater-v" + m["version"] and
            m["title"] == "Lumix Firmware Updater " + m["version"] and
            all(re.fullmatch(r"[0-9a-f]{40}", m[k]) for k in ("base", "commit")) and
            m["source_ref"].startswith("refs/heads/"), "Invalid source or release identity")
    for name, item in m["files"].items():
        require(PurePosixPath(name).name == name and name not in (".", ".."), "Invalid bundle filename")
        path = folder / name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == item["bytes"]
                and sha(path) == item["sha256"], "Publication file changed: " + name)
    require(sha(Path(__file__)) == m["files"]["publish.py"]["sha256"], "Publisher source changed")
    require(set(m["uploads"]) == set(m["files"]) - {"source.bundle", "publish.py"},
            "Unexpected release asset inventory")
    source_note = (folder / "SOURCE.txt").read_text()
    require("Version: " + m["version"] + "\n" in source_note and
            "Commit: " + m["commit"] + "\n" in source_note and
            "Base: " + m["base"] + "\n" in source_note, "Source receipt and publication manifest differ")
    run("gh", "auth", "status")
    release = release_json(m["tag"])
    require(not release or release["draft"], "This release is already published; it will not be changed")
    if release:
        require(release["name"] == m["title"] and
                (release.get("body") or "").strip() == (folder / "RELEASE-NOTES.md").read_text().strip(),
                "Existing draft title or notes differ from this bundle")
    refs = dict(row.split()[::-1] for row in run("git", "ls-remote", REMOTE,
                "refs/heads/main", "refs/tags/" + m["tag"]).splitlines())
    require(refs.get("refs/heads/main") in (m["base"], m["commit"]),
            "GitHub main advanced; rebase the source and prepare a fresh bundle")
    require(refs.get("refs/tags/" + m["tag"]) in (None, m["commit"]),
            "The release tag already identifies a different commit")
    with tempfile.TemporaryDirectory(prefix="lumix-publish-") as temporary:
        source = Path(temporary)
        git(source, "init", "--quiet")
        git(source, "remote", "add", "origin", REMOTE)
        git(source, "fetch", "--quiet", "--no-tags", "origin", "main")
        git(source, "fetch", "--quiet", str(folder / "source.bundle"), m["source_ref"])
        require(git(source, "rev-parse", "FETCH_HEAD") == m["commit"], "Source bundle commit differs")
        identity(source, m["base"], m["commit"])
        # A single atomic, ordinary fast-forward push. Git refuses a concurrent
        # incompatible main update or an existing different tag.
        git(source, "push", "--atomic", "origin", m["commit"] + ":refs/heads/main",
            m["commit"] + ":refs/tags/" + m["tag"])
    if not release:
        run("gh", "release", "create", m["tag"], "--repo", REPOSITORY, "--verify-tag", "--draft",
            "--title", m["title"], "--notes-file", str(folder / "RELEASE-NOTES.md"))
        release = release_json(m["tag"])
    require(release and release["draft"], "Expected the matching draft release")
    require(release["name"] == m["title"] and
            (release.get("body") or "").strip() == (folder / "RELEASE-NOTES.md").read_text().strip(),
            "Draft release title or notes differ from the prepared bundle")
    assets = {a["name"]: a for a in release["assets"]}
    require(set(assets) <= set(m["uploads"]), "Draft contains unexpected assets")
    for name in m["uploads"]:
        expected = m["files"][name]
        if name not in assets:
            run("gh", "release", "upload", m["tag"], str(folder / name), "--repo", REPOSITORY)
        # Verify GitHub's stored bytes, including assets uploaded on an earlier
        # attempt. Never use --clobber or accept size alone as an integrity check.
        with tempfile.TemporaryDirectory(prefix="lumix-release-verify-") as temporary:
            run("gh", "release", "download", m["tag"], "--repo", REPOSITORY,
                "--pattern", name, "--dir", temporary)
            downloaded = Path(temporary) / name
            require(downloaded.stat().st_size == expected["bytes"] and sha(downloaded) == expected["sha256"],
                    "GitHub release asset differs: " + name)
    release = release_json(m["tag"])
    require(release and release["draft"] and
            {a["name"] for a in release["assets"]} == set(m["uploads"]),
            "Draft asset inventory changed during publication")
    run("gh", "release", "edit", m["tag"], "--repo", REPOSITORY, "--draft=false", "--latest")
    print("Published https://github.com/" + REPOSITORY + "/releases/tag/" + m["tag"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("prepare", help="Offline preparation; requires prebuilt Mac/Windows apps")
    for name in ("source", "mac-receipt", "windows-receipt", "notes", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--base", required=True, help="Expected current GitHub main commit")
    p = sub.add_parser("publish", help="Push prepared source and publish its exact release assets")
    p.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.source, args.base, args.mac_receipt, args.windows_receipt, args.notes, args.out)
    elif args.command == "publish":
        publish(args.folder)
    else:
        # The portable copy is the owner's one-command entry point.
        require(Path(__file__).name == "publish.py", "Choose prepare or publish")
        publish(Path(__file__).parent)


if __name__ == "__main__":
    main()
