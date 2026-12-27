# Meadow.Releases

Releases of the Meadow firmware.  A release pulls together the binaries built from two
repositories:

- [Meadow.OS](https://github.com/WildernessLabs/Meadow.OS): the OS, the Mono runtime and the
  managed assemblies (`Meadow.OS.bin`, `Meadow.OS.Update.bin`, `Meadow.OS.Runtime.bin`,
  `meadow_assemblies/`).  Releases still on the older OS come from
  [Meadow](https://github.com/WildernessLabs/Meadow) (`OS.Source: Legacy`) instead, which builds
  the same files.
- [Meadow-ESP32](https://github.com/WildernessLabs/Meadow-ESP32): the ESP32 firmware
  (`bootloader.bin`, `partition-table.bin`, `MeadowComms.bin`).

The releases are published as GitHub Releases in this repository, in the layout the Meadow CLI
(`meadow firmware download`) expects.

A release is made by running `create_release.py` from a laptop, by a release manager.  The script
does the work; the release manager decides which commits go in.

## What you need

- Python 3.9 or later and PyYAML (`pip install pyyaml`).
- The [GitHub CLI](https://cli.github.com/) (`gh`), logged in (`gh auth login`) with write access to
  this repository, and to Meadow.OS and Meadow-ESP32 (the script tags commits and opens pull requests
  there).
- A clone of this repository.  The script does not need clones of the other two.

## The release file

`release.yaml` says what to release.  Edit it, commit it and push it before a real release:

```yaml
Release:
    Tag: 2.999.51
    Version: 2.999.51
    Description: Beta 1, NuttX 12, Managed Code
    Notes: |
        ## Highlights
        - NuttX 12
        - Managed code updates
    Type: Beta
    OS:
        Source: Rebase
        Commit: <full Meadow.OS commit hash>
    ESP32:
        Commit: <full Meadow-ESP32 commit hash>
```

| Field | Meaning |
|-------|---------|
| `Version` | `major.minor.y`, for example `2.999.51`.  The script adds the build number (see below). You may write all four parts, in which case the script checks them. |
| `Tag` | Optional.  Leave it out, or make it the same as `Version`, and the tag is the full version, for example `2.999.51.3`. |
| `Description` | Optional text for the release title and notes.  Keep it to one line. |
| `Notes` | Optional Markdown for the body of the release, shown after the description.  Write it as a YAML block (`Notes: \|` with the text indented below it) to keep several lines. |
| `Type` | Optional, `Beta` or `Full`.  Without it the type is worked out from `y`.  `Beta` is allowed for any version; `Full` with an odd `y` stops the script. |
| `OS.Source` | `Rebase` or `Meadow.OS` (the Meadow.OS repository), or `Legacy` (the Meadow repository). |
| `OS.Commit` | The commit to release in the OS repository. |
| `OS.BumpVersion` | Optional, `true` or `false` (default `true`).  Whether the OS repository's `version.txt` moves on after the release (see "The version bump"). |
| `ESP32.Commit` | The Meadow-ESP32 commit to release. |
| `ESP32.BumpVersion` | Optional, `true` or `false` (default `true`).  The same for Meadow-ESP32. |

Use full 40-character hashes.  The script resolves shorter ones, but a short hash can be ambiguous.

### Version numbers

A version is `major.minor.y.build`, for example `3.0.1.412`.

- `major.minor.y` comes from `version.txt` in the repository.  Meadow.OS and Meadow-ESP32 must have
  the same `major.minor.y` at the commits you pick.
- `build` is worked out from the Meadow.OS commit exactly as `build.sh` works it out: the number of
  commits since `version.txt` last changed.  You never type it.  The script also checks that the
  binary was stamped with the same number.
- If `y` is odd the release is a **Beta** and is published as a GitHub pre-release.  If `y` is even
  (or 0) it is a **Full** release, unless `release.yaml` has `Type: Beta`, which makes it a Beta
  (a pre-release).  The script warns, and asks you to confirm before it goes on; the default is no.
- After a release the version moves on: odd `y` goes up by 2, even `y` by 1, so the next build is a
  beta.  The script does this for you (see "The version bump").

## Choosing the commits

The commit must be one that GitHub Actions built when it was merged.  The script finds the build by
the commit hash and downloads its binaries, so a commit with no successful build cannot be released.

- Meadow.OS builds on pushes to `main` (and `MergeManagedCode`): the workflow `Build OS and RT`.
- Meadow-ESP32 builds on pushes to `develop`: the workflow `Build`.

Pull request builds do not count, because they build the merge of the pull request, not the commit.
Build artifacts expire after 90 days, so release soon after the merge.

### The last 5 merge commits

A repository that merges with merge commits shows them with `--merges`.  Fetch first so you see
what is on GitHub:

```bash
git -C <Meadow.OS clone> fetch origin
git -C <Meadow.OS clone> log origin/main --merges -5 --format='%H %ad %s' --date=short

git -C <Meadow-ESP32 clone> fetch origin
git -C <Meadow-ESP32 clone> log origin/develop --merges -5 --format='%H %ad %s' --date=short
```

A pull request merged with "Rebase and merge" leaves no merge commit either, so `--merges` misses it
too.  `get_commit_hashes.py` asks GitHub instead, so it sees every pull request however it was
merged.  For every clone that sits beside this repository (`Rebase`, `Meadow.OS`, `Legacy`, `Meadow`
and `Meadow-ESP32`) it lists the last pull requests merged into the default branch of the clone's
origin on GitHub.  Each line gives the commit at the top of the branch after the merge (the commit
GitHub Actions built, the one to pin in `release.yaml`), the merge date, the pull request number,
the title and the branch.  A repository that is not cloned is skipped:

```bash
./get_commit_hashes.py     # the last 5 merged pull requests in each repository
./get_commit_hashes.py 10  # the last 10
```

### The last 5 squash (or any) commits

A squash merge leaves one ordinary commit, which `--merges` does not list.  To see everything that
landed on the branch, whichever way it was merged, follow the first parent only:

```bash
git -C <Meadow.OS clone> log origin/main --first-parent -5 --format='%H %ad %s' --date=short

git -C <Meadow-ESP32 clone> log origin/develop --first-parent -5 --format='%H %ad %s' --date=short
```

Both commands print the full hash (`%H`), the date and the subject.

Without a clone, GitHub can list the last 5 merge commits (commits with two parents).  It cannot
separate squash commits from the commits inside a merged pull request, so for squash merges use a
clone and `--first-parent`:

```bash
gh api 'repos/WildernessLabs/Meadow.OS/commits?sha=main&per_page=50' \
    --jq '[.[] | select((.parents | length) > 1)][:5][] | "\(.sha) \(.commit.message | split("\n")[0])"'
gh api 'repos/WildernessLabs/Meadow-ESP32/commits?sha=develop&per_page=50' \
    --jq '[.[] | select((.parents | length) > 1)][:5][] | "\(.sha) \(.commit.message | split("\n")[0])"'
```

### Which commits were built

Pick a commit from the lists above that also appears here with a `success` result:

```bash
gh run list -R WildernessLabs/Meadow.OS --workflow "Build OS and RT" --event push --branch main -L 10 \
    --json headSha,conclusion,createdAt --jq '.[] | "\(.headSha) \(.conclusion) \(.createdAt)"'

gh run list -R WildernessLabs/Meadow-ESP32 --workflow Build --event push --branch develop -L 10 \
    --json headSha,conclusion,createdAt --jq '.[] | "\(.headSha) \(.conclusion) \(.createdAt)"'
```

## Making a release

1. Choose the commits (above) and put them in `release.yaml`, with the `Version` (`major.minor.y`)
   and a `Description`.
2. Commit and push `release.yaml`.  The tag points at the commit holding it.
3. Do a dry run.  It runs every check and builds the release assets, but publishes nothing and
   changes nothing on GitHub:

   ```bash
   ./create_release.py --dry-run
   ```

   Read the output.  Every line is `ok`, `WARN` or `ERROR`; an error stops the release.  The staged
   assets are left in `work/<tag>/<timestamp>/release/` so you can inspect them.  Use
   `--skip-sources` to skip the large source archives while testing.
4. When the dry run is clean, make the release:

   ```bash
   ./create_release.py
   ```

   It repeats all the checks, prints a summary and asks you to type the tag to confirm.  Then it
   creates the GitHub Release (a beta is a pre-release), tags the source commits, and does the version
   bump.

The release notes are the `Notes` in `release.yaml`, unless you give a Markdown file with
`--release-note`, which is used instead (use it on both the dry run and the real run):

```bash
./create_release.py --dry-run --release-note=DraftReleaseNote.md
./create_release.py --release-note=DraftReleaseNote.md
```

If there is a `DraftReleaseNote.md` beside the script and you leave out `--release-note`, the dry run
warns that it is not used, and the real run also asks whether to go on (`--yes` skips the question).
The draft is never used by itself, because git ignores it and it may be left from an earlier release.
Delete it when you no longer need it.

The body of the GitHub Release is the `Description`, the notes, then the version and the source
commits.  The dry run leaves it in `work/<tag>/<timestamp>/release/notes.md` to check.

Each run works in a new timestamped folder under `work/`, which git ignores.  Delete old ones when
you no longer need them.

### What the script checks

- The release file is complete and the version is valid.
- `Type` (if given) matches `y`.
- Both commits exist, and the Meadow.OS and Meadow-ESP32 versions match `release.yaml`.  A `Legacy`
  release uses the ESP32 firmware of the current line, so a different Meadow-ESP32 version is only a
  warning.
- The build number derived from the Meadow.OS commit matches any build number you typed.
  (Not for `Legacy`: the Meadow repository holds the runtime in its own tree.)
- Your login can write to this repository, and the tag and release do not already exist.
- A `DraftReleaseNote.md` is not left unused (a warning, and a question in a real run).
- The release notes are at most 125,000 characters, the most GitHub accepts.
- `release.yaml` is committed and pushed (a warning in a dry run, an error in a real one).
- You can write to Meadow.OS and Meadow-ESP32, and neither has the release tag on a different commit.
- A successful push build exists for each commit, and its artifacts have not expired.
- The binaries came from the commits: the OS `build-info.json` and the build stamp in
  `Meadow.OS.Update.bin`, the build hash in `MeadowComms.bin`, and the ESP32 `.md5` files.
- The runtime commit recorded in `build-info.json` exists, and `meadow_assemblies` was built from the
  same one.  (OS commits that still have `MONO_RUNTIME_COMMIT` are checked against that instead.)

### What a release contains

| Asset | Contents |
|-------|----------|
| `Meadow.OS.zip` | `Meadow.OS.bin`, `Meadow.OS.Update.bin`, `Meadow.OS.Runtime.bin`, `meadow_assemblies/` |
| `Meadow.Network.zip` | `bootloader.bin`, `partition-table.bin`, `MeadowComms.bin` and their `.md5` files |
| `Meadow.Debug.zip` | ELF and map files for the OS, bootloader and ESP32 |
| `manifest.json` | Generated: version, type, generation (`3.0`, or `legacy` for a Legacy release), the SHA-256 of every file, and the full source commits |
| `release.yaml` | The release file that was used |
| `sources-*.tar.gz` | The Meadow.OS and Meadow-ESP32 sources at the released commits |

## Tagging the source commits

After the release is published the script tags the released commit in each source repository with
the release tag, for example `2.999.51.3`, so a release can be found from the source.  The tag is an
annotated tag whose message links to the release.  Tags are created in Meadow.OS and Meadow-ESP32,
not in Meadow-ESP32's other branches or in the runtime.

- A tag that already exists on the same commit is left alone.
- A tag that exists on a different commit is an error: tags are never moved.  The dry run reports
  it before anything is published.
- Tagging happens before the version bump.  The tags are on branch commits, so they do not start the
  build workflows, which run on branch pushes only.  (A commit that is tagged is reported with its
  tag instead of its branch name in the build info of any later build of it.)

If tagging fails after the release was published, the release stands.  Fix the cause and repeat just
the tagging:

```bash
./create_release.py --tag-only --dry-run      # see what it would do
./create_release.py --tag-only                # do it (asks you to type the tag)
```

## The version bump

After the release the script moves `version.txt` on in both source repositories, so the next build
is a beta.  Set `BumpVersion: false` in the `OS` or `ESP32` section of `release.yaml` to leave that
repository alone, for example `ESP32.BumpVersion: false` for a `Legacy` release, whose Meadow-ESP32
commit belongs to the current line.

| Repository | Base branch |
|------------|-------------|
| Meadow.OS | `main` |
| Meadow-ESP32 | `develop` |
| Meadow (Legacy) | `main` |

For each one it creates a branch `meadow-<new version>` from the base branch, commits the new
`version.txt`, and opens a pull request.  A repository is skipped, with a message, if its base
branch is already at the new version, its `version.txt` is not what was expected, or the pull
request already exists.  Review and merge the pull requests as normal.

The bump is safe to repeat.  If it fails after the release was published, the release stands.  Fix
the cause and run just the bump again:

```bash
./create_release.py --bump-only --dry-run     # see what it would do
./create_release.py --bump-only               # do it (asks you to type 'bump')
```

## If something goes wrong

| Message | Cause and fix |
|---------|---------------|
| `no successful 'Build ...' push run for ...` | The commit was never built on merge.  Choose a commit from the "Which commits were built" lists. |
| `artifact ... has expired` | The build is more than 90 days old.  Rebuild the commit, or release a newer one. |
| `release.yaml says version ... but the derived version is ...` | You typed a build number that does not match.  Leave it out (`major.minor.y`). |
| `version.txt is ..., but release.yaml says ...` | The commit is on a different version line from the one you asked for. |
| `Type ... does not match version` | An odd `y` is always a Beta, so it cannot have `Type: Full`. |
| `... already has a tag ... on a different commit` | A source repository already has the release tag on another commit.  Tags are not moved; check the version and the commits. |
| `a tag named ... already exists` | That version was already released.  Releases are never replaced; choose a new commit and version. |
| `release.yaml has uncommitted changes` | Commit and push it before a real release. |
| `Meadow.OS.Update.bin is not stamped with build ...` | The CI build counted a different build number.  Do not release that commit. |

## Importing historical releases

`import_history.py` adds old firmware releases to this repository so the CLI can download them.  Put
each version in its own folder, in the layout the Meadow CLI keeps its downloaded firmware in
(`work/History/<version>/`; `work/` is not tracked by git, so the history folder stays on your
machine):

```
work/History/1.0.0.0/
    Meadow.OS.bin  Meadow.OS.Update.bin  Meadow.OS.Runtime.bin
    bootloader.bin  partition-table.bin  MeadowComms.bin
    build-info.json                      (optional, records the OS commit and build date)
    meadow_assemblies/                   (the .dll and .pdb files)
work/History/1.0.0.0.md                  (optional release notes, in Markdown)
```

The release notes file sits beside the folder and has the same name plus `.md`.  If it is there its
contents go into the body of the release, after the description.  A notes file with no folder of
the same name (a misnamed file, for example) is reported as a warning and not used.

Then:

```bash
./import_history.py --dry-run          # check everything and stage the assets, publish nothing
./import_history.py                    # the same, then create the releases (asks you to type 'import')
```

For each version it creates a release named after the folder, in the same form as a new release:
`Meadow.OS.zip`, `Meadow.Network.zip`, `manifest.json`, `build-info.json`, and the OS source archive
when the commit is known.  The manifest says `"generation": "legacy"` and `"imported": true`.
Historical releases are never marked as the latest release.  Options: `--version V` (repeatable) to
import some versions only, `--skip-existing` to carry on after a failure or a re-run, `--skip-sources`
to leave out the large source archive (the 1.0.0.0 one is about 145 MB), and `--info FILE`.

### What a historical release does not have

- **The ESP32 source commit** is not in the binaries, so the manifest records it as `null` and the
  ESP32 source is not saved.  If you know it, add it to `history.yaml`.
- **The OS source** is saved only if `build-info.json` is there and the commit is in
  `WildernessLabs/Meadow` (the repository the historical OS was built from).  Submodule contents
  are not included, as for new releases.
- **No debug symbols**, no `.md5` files for the ESP32 binaries, and no runtime pin: none of these
  were saved with the old builds.
- **The minimum CLI version** is not recorded anywhere, so it is `0.0.0` (any CLI) unless you give it.
- **The date.**  GitHub dates a release when it is created, so the release shows the day you
  imported it.  The real build date is in the manifest (`buildDate`) and the release notes.
- Each tag points at the current pushed commit of this repository, not at the original source.

### history.yaml

Facts that the folders do not hold go in an optional `work/History/history.yaml` (or the file named
by `--info`).  Every field is optional:

```yaml
Releases:
    1.0.0.0:
        Description: Meadow 1.0
        Type: Full                  # Beta or Full; default Full
        MinCLIVersion: 1.0.0
        OS:
            Commit: <full commit in WildernessLabs/Meadow>     # overrides build-info.json
        ESP32:
            Commit: <full commit in WildernessLabs/Meadow-ESP32>
```

A version tag such as `1.0.0.0` cannot clash with new releases, which have versions like `2.999.51.3`.
Check the dry run output before the real run: it lists every warning (for example the unknown ESP32
commit) and tells you if a tag or release already exists.

## Drafting the release notes

`create_draft_release_note.py` lists what has changed since the last Full release, up to now, as a
starting point for the `Notes` in `release.yaml`.  It writes `DraftReleaseNote.md` (ignored by git):

```bash
./create_draft_release_note.py                     # since the last Full release, up to the branch heads
./create_draft_release_note.py --release-yaml      # up to the commits pinned in release.yaml
./create_draft_release_note.py --since 2.999.51.1  # since a given release or tag (--base is the same)
```

The last Full release is the newest published release here that is not a pre-release.  Its
*operating system date* is the date of the Meadow.OS commit in its `manifest.json`.  `--since` (or
`--base`) starts from another release here, or from a tag in Meadow.OS, instead.

Each repository starts from the most exact point it has:

| Repository | Starts at | Ends at |
| --- | --- | --- |
| Meadow.OS, Meadow-ESP32 | the commit in the release's `manifest.json`, else the release's tag in the repository, else the operating system date | `main` / `develop` (or the `release.yaml` commits) |
| runtime | the commit in the `manifest.json`, else the commit `MONO_RUNTIME_COMMIT` pins at the starting Meadow.OS commit (if it has that file), else the operating system date | the head of `meadow-3.0` (or the commit pinned in `MONO_RUNTIME_COMMIT`, if the Meadow.OS commit has that file) |
| Meadow.Core, Meadow.Contracts, Meadow.Units, Meadow.Logging, Meadow.Foundation | the operating system date (they are not tagged with the releases) | the default branch |

The runtime is a fork of dotnet/runtime: commits that came from upstream are left out, and the note
says how many.

The note has these sections:

- **Highlights**: "User to complete".
- **Version Information**: `OS and Runtime: a.b.c.d` and `Coprocessor: a.b.c.d`.  Leave the
  placeholders: `create_release.py` replaces them with the release version (for example
  `2.999.59.12`) and the Meadow-ESP32 version (its `version.txt` with its own build number).
- **Repository Overview**: where each repository's changes start and end, and how many commits.
- **Issues Resolved**, in three groups: *Operating System* (Meadow.OS, Meadow-ESP32 and the
  runtime), *Meadow.Core* (Meadow.Core, Meadow.Contracts, Meadow.Units and Meadow.Logging) and
  *Meadow.Foundation*.
  Each group lists the issues its merged pull requests close (linked issues, or a "Fixes #12" in the
  title or description) with the pull requests that fix them, then its pull requests without an
  issue.  An issue that is still open (for example one closed from a branch that is not the default)
  is marked.
- **Commits Without a Pull Request**: commits pushed straight to a branch, by repository (merge
  commits are left out; long lists are folded).

Version bump pull requests are left out.

Edit the draft (fill in the Highlights, remove the draft lines), then pass it to the release with
`./create_release.py --release-note=DraftReleaseNote.md`.

GitHub accepts at most 125,000 characters of release notes.  If the draft is longer, start it from a
later release with `--since`, or cut it down; the dry run reports notes that are too long.

## Changing the script

`create_release.py` is typed and documented.  The logic that needs no network has unit tests:

```bash
python3 -m unittest -v
```

The settings for the linters (ruff and pylint) are in `pyproject.toml`; the script is checked with
ruff, pylint and `mypy --strict`.  After a change, run the tests, then a `--dry-run` against a real
release file.

## Not done yet

- The Meadow CLI still reads the old S3 location.  It must be changed to download from these
  releases and to check the SHA-256 values in `manifest.json`.
- Tag and release creation is not yet restricted to release managers on GitHub.  This repository
  needs a tag ruleset limiting who can create, move or delete release tags, review (CODEOWNERS) of
  `release.yaml` and the script, and GitHub's immutable releases setting.
