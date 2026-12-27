"""Unit tests for create_release.py.

These cover the logic that needs no network: version rules, release.yaml handling, and the tag and
version bump decisions with the GitHub calls replaced.  Run them from this directory with

    python3 -m unittest -v
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import create_release as cr


def quiet_report() -> cr.Report:
    """Return a Report whose output is not printed."""
    with mock.patch.object(cr, "say"):
        return cr.Report()


class VersionRules(unittest.TestCase):
    """The small functions that implement the version rules."""

    def test_parse_version(self) -> None:
        """A dotted numeric version is split into integers."""
        self.assertEqual(cr.parse_version("2.999.51"), [2, 999, 51])
        self.assertEqual(cr.parse_version(" 3.0.1.412 \n"), [3, 0, 1, 412])

    def test_parse_version_rejects_bad_text(self) -> None:
        """Too few parts, or anything not a number, is an error."""
        for text in ("3.0", "3.0.beta", "3.0.1-beta5", ""):
            with self.assertRaises(ValueError, msg=text):
                cr.parse_version(text)

    def test_format_version(self) -> None:
        """Parts are joined with dots."""
        self.assertEqual(cr.format_version([3, 0, 1, 4]), "3.0.1.4")

    def test_release_type(self) -> None:
        """An odd y is a beta; an even y, including 0, is a full release."""
        self.assertEqual(cr.release_type(51), "Beta")
        self.assertEqual(cr.release_type(50), "Full")
        self.assertEqual(cr.release_type(0), "Full")

    def test_next_y(self) -> None:
        """After a beta y goes up by 2, after a full release by 1, so the next build is a beta."""
        self.assertEqual(cr.next_y(51), 53)
        self.assertEqual(cr.next_y(50), 51)
        self.assertEqual(cr.next_y(0), 1)

    def test_first_line(self) -> None:
        """Only the first line counts, stripped; blank text gives an empty string."""
        self.assertEqual(cr.first_line("2.999.51\nignored\n"), "2.999.51")
        self.assertEqual(cr.first_line("  \n"), "")


class ReleaseFile(unittest.TestCase):
    """Reading and checking release.yaml."""

    def load(self, text: str) -> cr.ReleaseSpec:
        """Write `text` to a temporary release.yaml and load it."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release.yaml"
            path.write_text(text, encoding="utf-8")
            return cr.load_release_file(path)

    def test_values_stay_text(self) -> None:
        """A commit made only of digits is not turned into a number."""
        spec = self.load("Release:\n  Version: 2.999.51\n  OS:\n    Source: Rebase\n    Commit: 12345678\n"
                         "  ESP32:\n    Commit: abcdef01\n")
        self.assertEqual(spec.os_commit, "12345678")
        self.assertEqual(spec.version, "2.999.51")
        self.assertEqual(spec.min_cli_version, cr.DEFAULT_MIN_CLI_VERSION)

    def test_multiline_notes(self) -> None:
        """Notes written as a YAML block keep their lines, so Markdown survives."""
        spec = self.load("Release:\n  Version: 2.999.51\n  Notes: |\n    ## Highlights\n    - NuttX 12\n\n"
                         "    ## Known issues\n    - None\n")
        self.assertEqual(spec.notes, "## Highlights\n- NuttX 12\n\n## Known issues\n- None")
        self.assertEqual(self.load("Release:\n  Version: 2.999.51\n").notes, "")

    def test_release_notes(self) -> None:
        """The release body is the description, the notes, then the version and commits."""
        spec = self.load("Release:\n  Version: 2.999.51\n  Description: Beta 1\n  Notes: |\n    - NuttX 12\n")
        sources = cr.Sources("WildernessLabs/Meadow.OS", "a" * 40, "b" * 40, [2, 999, 51, 3], kind="Beta")
        self.assertEqual(cr.release_notes(spec, sources),
                         f"Beta 1\n\n- NuttX 12\n\nVersion 2.999.51.3 (Beta)\n\n"
                         f"- Meadow.OS {'a' * 40}\n- Meadow-ESP32 {'b' * 40}\n- runtime unknown\n")

    def test_release_notes_legacy(self) -> None:
        """A Legacy release names the Meadow repository, which holds the runtime."""
        spec = self.load("Release:\n  Version: 2.5.7\n")
        sources = cr.Sources("WildernessLabs/Meadow", "a" * 40, "b" * 40, [2, 5, 7, 0], kind="Beta")
        self.assertEqual(cr.release_notes(spec, sources),
                         f"Version 2.5.7.0 (Beta)\n\n"
                         f"- Meadow {'a' * 40}\n- Meadow-ESP32 {'b' * 40}\n- runtime in Meadow\n")

    def test_version_information(self) -> None:
        """The Version Information lines get the OS and ESP32 versions; other sections are left alone."""
        notes = ("## Highlights\n\nOS and Runtime: stays\n\n## Version Information\n\n"
                 "OS and Runtime: a.b.c.d\n- coprocessor:a.b.c.d\n\n## Repository Overview\n\nCoprocessor: stays")
        spec = self.load("Release:\n  Version: 2.999.51\n")
        spec.notes = notes
        sources = cr.Sources("WildernessLabs/Meadow.OS", "a" * 40, "b" * 40, [2, 999, 51, 3],
                             kind="Beta", esp_version=[2, 999, 51, 7])
        filled, labels = cr.fill_version_information(notes, sources)
        self.assertEqual(filled, notes.replace("OS and Runtime: a.b.c.d", "OS and Runtime: 2.999.51.3")
                         .replace("- coprocessor:a.b.c.d", "- coprocessor:2.999.51.7"))
        self.assertEqual(labels, ["OS and Runtime", "coprocessor"])
        self.assertIn("OS and Runtime: 2.999.51.3\n- coprocessor:2.999.51.7", cr.release_notes(spec, sources))
        self.assertEqual(cr.fill_version_information("- NuttX 12", sources), ("- NuttX 12", []))

    def test_read_release_note(self) -> None:
        """A release note file is read as Markdown and stripped; a missing or empty one is an error."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "DraftReleaseNote.md"
            path.write_text("\n## Highlights\n\n- Cell networking\n\n", encoding="utf-8")
            self.assertEqual(cr.read_release_note(path), "## Highlights\n\n- Cell networking")
            path.write_text(" \n\n", encoding="utf-8")
            with self.assertRaisesRegex(cr.ReleaseFileError, "is empty"):
                cr.read_release_note(path)
            with self.assertRaisesRegex(cr.ReleaseFileError, "cannot read"):
                cr.read_release_note(Path(folder) / "missing.md")

    def test_release_note_option(self) -> None:
        """--release-note replaces the Notes in release.yaml, and a bad file stops the run before any check."""
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "release.yaml"
            release.write_text("Release:\n  Version: 2.999.51\n  Notes: from yaml\n", encoding="utf-8")
            note = Path(folder) / "note.md"
            note.write_text("from file\n", encoding="utf-8")
            seen: list[str] = []
            with mock.patch.object(cr, "validate_spec", side_effect=lambda spec, report: seen.append(spec.notes)), \
                    mock.patch.object(cr, "say"):
                cr.main([str(release), "--release-note", str(note)])
                cr.main([str(release)])
                self.assertEqual(cr.main([str(release), "--release-note", str(Path(folder) / "missing.md")]), 1)
            self.assertEqual(seen, ["from file", "from yaml"])

    def test_unused_draft(self) -> None:
        """A draft that is not used warns, and only a real release asks whether to go on (default no)."""
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder) / "DraftReleaseNote.md"
            with mock.patch.object(cr, "DRAFT_NOTE", draft), mock.patch.object(cr, "say"):
                with mock.patch("builtins.input", side_effect=AssertionError("asked")):
                    report = quiet_report()
                    self.assertTrue(cr.confirm_unused_draft(cr.parse_args([]), report))
                    self.assertEqual(report.warnings, [])
                    draft.write_text("- NuttX 13", encoding="utf-8")
                    for option, warnings in (("--release-note=other.md", 0), ("--tag-only", 0),
                                             ("--dry-run", 1), ("--yes", 1)):
                        report = quiet_report()
                        self.assertTrue(cr.confirm_unused_draft(cr.parse_args([option]), report), option)
                        self.assertEqual(len(report.warnings), warnings, option)
                for answer, expected in (("y", True), ("Yes", True), ("", False), ("n", False)):
                    report = quiet_report()
                    with mock.patch("builtins.input", return_value=answer):
                        self.assertEqual(cr.confirm_unused_draft(cr.parse_args([]), report), expected, answer)
                    self.assertEqual(len(report.warnings), 1)

    def test_declined_draft_stops_the_release(self) -> None:
        """Answering no to the unused draft question stops before the sources are checked."""
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "release.yaml"
            release.write_text("Release:\n  Version: 2.999.51\n  OS:\n    Source: Rebase\n    Commit: a\n"
                               "  ESP32:\n    Commit: b\n", encoding="utf-8")
            draft = Path(folder) / "DraftReleaseNote.md"
            draft.write_text("- NuttX 13", encoding="utf-8")
            with mock.patch.object(cr, "DRAFT_NOTE", draft), mock.patch.object(cr, "say"), \
                    mock.patch("builtins.input", return_value=""), \
                    mock.patch.object(cr, "check_sources") as check_sources:
                self.assertEqual(cr.main([str(release)]), 1)
            check_sources.assert_not_called()

    def test_notes_length(self) -> None:
        """Notes up to GitHub's limit pass; one character more is an error, found while staging."""
        spec = self.load("Release:\n  Version: 2.999.51\n")
        sources = cr.Sources("WildernessLabs/Meadow.OS", "a" * 40, "b" * 40, [2, 999, 51, 3], kind="Beta")
        spec.notes = "x"
        room = cr.MAX_NOTES_LENGTH - len(cr.release_notes(spec, sources)) + 1
        for length, errors in ((room, 0), (room + 1, 1)):
            spec.notes = "x" * length
            report = quiet_report()
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(cr, "say"), \
                    mock.patch.object(cr, "stage_zips", return_value=[]), \
                    mock.patch.object(cr, "stage_sources", return_value=[]), \
                    mock.patch.object(cr, "build_manifest", return_value={}):
                spec.path = Path(folder) / "release.yaml"
                spec.path.write_text("Release:\n", encoding="utf-8")
                cr.stage_assets(spec, sources, mock.Mock(), Path(folder), True, report)
            self.assertEqual(len(report.errors), errors)

    def test_bump_version(self) -> None:
        """BumpVersion defaults to true, takes true/false (or yes/no), and rejects anything else."""
        base = "Release:\n  Version: 2.5.7\n  OS:\n    Commit: a\n{os}  ESP32:\n    Commit: b\n{esp}"
        spec = self.load(base.format(os="", esp=""))
        self.assertEqual((spec.os_bump, spec.esp32_bump), (True, True))
        spec = self.load(base.format(os="    BumpVersion: true\n", esp="    BumpVersion: False\n"))
        self.assertEqual((spec.os_bump, spec.esp32_bump), (True, False))
        spec = self.load(base.format(os="    BumpVersion: no\n", esp="    BumpVersion: yes\n"))
        self.assertEqual((spec.os_bump, spec.esp32_bump), (False, True))
        with self.assertRaises(cr.ReleaseFileError):
            self.load(base.format(os="    BumpVersion: maybe\n", esp=""))

    def test_missing_release_section(self) -> None:
        """A file without a Release section is reported, not a traceback."""
        with self.assertRaises(cr.ReleaseFileError):
            self.load("something: else\n")

    def test_validate_reports_missing_fields(self) -> None:
        """Every missing field is named."""
        report = quiet_report()
        with mock.patch.object(cr, "say"):
            self.assertIsNone(cr.validate_spec(self.load("Release:\n  Version: 2.999.51\n"), report))
        self.assertEqual(len(report.errors), 3)

    def test_validate_accepts_three_or_four_parts(self) -> None:
        """The build number is optional in release.yaml."""
        for version, parts in (("2.999.51", 3), ("2.999.51.7", 4)):
            spec = self.load(f"Release:\n  Version: {version}\n  OS:\n    Source: Rebase\n    Commit: a\n"
                             "  ESP32:\n    Commit: b\n")
            checked = cr.validate_spec(spec, quiet_report())
            self.assertIsNotNone(checked)
            assert checked is not None
            self.assertEqual(len(checked[0]), parts)
            self.assertEqual(checked[1], "WildernessLabs/Meadow.OS")

    def test_validate_accepts_legacy_source(self) -> None:
        """Legacy releases are built from the Meadow repository."""
        spec = self.load("Release:\n  Version: 2.5.7\n  OS:\n    Source: Legacy\n    Commit: a\n"
                         "  ESP32:\n    Commit: b\n")
        checked = cr.validate_spec(spec, quiet_report())
        assert checked is not None
        self.assertEqual(checked[1], "WildernessLabs/Meadow")

    def test_validate_rejects_unknown_source(self) -> None:
        """An OS source that is not known is an error."""
        spec = self.load("Release:\n  Version: 2.999.1\n  OS:\n    Source: Elsewhere\n    Commit: a\n"
                         "  ESP32:\n    Commit: b\n")
        report = quiet_report()
        with mock.patch.object(cr, "say"):
            self.assertIsNone(cr.validate_spec(spec, report))
        self.assertEqual(len(report.errors), 1)

    def test_type_must_agree_with_y(self) -> None:
        """A declared Type that contradicts y is an error; the old names only warn."""
        with mock.patch.object(cr, "say"):
            report = quiet_report()
            cr.check_type("Full", [2, 999, 51], report)
            self.assertEqual(len(report.errors), 1)
            report = quiet_report()
            self.assertEqual(cr.check_type("Internal", [2, 999, 51], report), "Beta")
            self.assertEqual((len(report.errors), len(report.warnings)), (0, 1))

    def test_beta_with_an_even_y(self) -> None:
        """An even y is a Full release, unless release.yaml says Beta, which warns."""
        with mock.patch.object(cr, "say"):
            for declared, kind, warnings in (("Beta", "Beta", 1), ("Full", "Full", 0), ("", "Full", 0)):
                report = quiet_report()
                self.assertEqual(cr.check_type(declared, [3, 0, 0], report), kind)
                self.assertEqual((len(report.errors), len(report.warnings)), (0, warnings))

    def test_even_beta_is_confirmed(self) -> None:
        """Only a real release of a Beta with an even y asks, and only y or yes is a yes."""
        for answer, expected in (("y", True), ("Yes", True), ("", False), ("n", False), ("3.0.0", False)):
            with mock.patch("builtins.input", return_value=answer) as ask:
                self.assertEqual(cr.confirm_even_beta("Beta", [3, 0, 0], cr.parse_args([])), expected)
                ask.assert_called_once()
        with mock.patch("builtins.input", side_effect=AssertionError("asked")):
            for kind, version, options in (("Full", [3, 0, 0], []), ("Beta", [3, 0, 1], []),
                                           ("Beta", [3, 0, 0], ["--dry-run"]), ("Beta", [3, 0, 0], ["--tag-only"]),
                                           ("Beta", [3, 0, 0], ["--yes"])):
                self.assertTrue(cr.confirm_even_beta(kind, version, cr.parse_args(options)))


class Reporting(unittest.TestCase):
    """The Report summary."""

    def test_finish_status(self) -> None:
        """Finishing returns 1 only when there is an error."""
        with mock.patch.object(cr, "say"):
            report = cr.Report()
            report.warn("careful")
            self.assertEqual(report.finish(), 0)
            report.fail("broken")
            self.assertEqual(report.finish(), 1)

    def test_problem_is_error_or_warning(self) -> None:
        """A problem is reported as an error or a warning, as asked."""
        with mock.patch.object(cr, "say"):
            report = cr.Report()
            report.problem("a", True)
            report.problem("b", False)
        self.assertEqual((report.errors, report.warnings), (["a"], ["b"]))


class RuntimeSource(unittest.TestCase):
    """Finding the runtime a build used."""

    def source(self, git: dict, assemblies: str, gh_json: mock.Mock, pin: mock.Mock) -> tuple:
        """Run runtime_source on a build with these records; return its result and the report."""
        report = cr.Report()
        with tempfile.TemporaryDirectory() as folder:
            info, bcl = Path(folder, "build-info.json"), Path(folder, "build-info.txt")
            info.write_text(json.dumps({"git": git}), encoding="utf-8")
            bcl.write_text(assemblies, encoding="utf-8")
            binaries = mock.Mock(os_files={"build-info.json": info}, bcl_files=[bcl])
            sources = mock.Mock(os_repo=cr.OS_REPO, os_sha="a" * 40)
            with mock.patch.object(cr, "say"), mock.patch.object(cr, "gh_json", gh_json), \
                    mock.patch.object(cr, "runtime_pin", pin):
                return cr.runtime_source(binaries, sources, report), report.finish()

    def test_recorded_in_the_build(self) -> None:
        """The commit in build-info.json is used, without looking for a pin."""
        pin = mock.Mock()
        found = mock.Mock(return_value={"commit": {"tree": {"sha": "tree1"}}})
        runtime, status = self.source({"runtime": "rt1"}, "runtime_commit=rt1\n", found, pin)
        self.assertEqual(runtime, {"repository": f"https://github.com/{cr.RUNTIME_REPO}", "commit": "rt1",
                                   "tree": "tree1"})
        self.assertEqual(status, 0)
        pin.assert_not_called()

    def test_assemblies_from_another_runtime(self) -> None:
        """An OS and assemblies built from different runtimes are refused."""
        found = mock.Mock(return_value={"commit": {"tree": {"sha": "tree1"}}})
        self.assertEqual(self.source({"runtime": "rt1"}, "runtime_commit=rt2\n", found, mock.Mock())[1], 1)
        self.assertEqual(self.source({"runtime": "rt1"}, "framework=11\n", found, mock.Mock())[1], 1)

    def test_unknown_commit(self) -> None:
        """A runtime commit that is not in the repository is refused."""
        missing = mock.Mock(side_effect=cr.GhError("HTTP 404"))
        self.assertEqual(self.source({"runtime": "rt1"}, "runtime_commit=rt1\n", missing, mock.Mock()), (None, 1))

    def test_older_commit_with_a_pin(self) -> None:
        """A build that does not record the runtime uses MONO_RUNTIME_COMMIT."""
        pinned = {"repository": "r", "commit": "rt1", "tree": "t"}
        runtime, status = self.source({}, "runtime_commit=rt1\n", mock.Mock(), mock.Mock(return_value=pinned))
        self.assertEqual((runtime, status), (pinned, 0))


class Zips(unittest.TestCase):
    """Zip files are reproducible."""

    def test_same_inputs_same_zip(self) -> None:
        """Writing the same files twice, in any order, gives identical bytes."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.bin").write_bytes(b"alpha")
            (root / "b.bin").write_bytes(b"beta")
            cr.write_zip(root / "one.zip", [("b.bin", root / "b.bin"), ("a.bin", root / "a.bin")])
            cr.write_zip(root / "two.zip", [("a.bin", root / "a.bin"), ("b.bin", root / "b.bin")])
            self.assertEqual((root / "one.zip").read_bytes(), (root / "two.zip").read_bytes())


class Publishing(unittest.TestCase):
    """The Releases repository checks and creating the release."""

    def check(self, releases: list[dict[str, object]]) -> cr.Report:
        """Run check_new_release with no tag or release, and `releases` as the release list."""
        def fake_json(path: str) -> object:
            if path.endswith("per_page=100"):
                return releases
            raise cr.GhError("Not Found")

        report = quiet_report()
        with mock.patch.object(cr, "gh_json", side_effect=fake_json), \
                mock.patch.object(cr, "has_write_access", return_value=True), \
                mock.patch.object(cr, "say"):
            cr.check_new_release("o/r", "2.999.51.1", report)
        return report

    def test_draft_left_behind_is_an_error(self) -> None:
        """A draft for the tag, left by a failed attempt, stops the release; other drafts do not."""
        self.assertEqual(self.check([{"draft": True, "tag_name": "2.999.51.0", "html_url": "u0"}]).errors, [])
        errors = self.check([{"draft": True, "tag_name": "2.999.51.1", "html_url": "u1"}]).errors
        self.assertEqual(len(errors), 1)
        self.assertIn("u1", errors[0])

    def test_failed_create_stops_before_tagging(self) -> None:
        """If creating the release fails, nothing is tagged or bumped and the result is 1."""
        sources = cr.Sources("WildernessLabs/Meadow.OS", "a" * 40, "b" * 40, [2, 999, 51, 1], tag="2.999.51.1",
                             kind="Beta")
        staged = cr.Staged(Path("out"), [], Path("notes.md"), "title")
        with mock.patch.object(cr, "gh", side_effect=cr.GhError("HTTP 502")), \
                mock.patch.object(cr, "do_tag") as do_tag, mock.patch.object(cr, "do_bump") as do_bump, \
                mock.patch.object(cr, "say"):
            self.assertEqual(cr.publish(sources, staged, [], "o/r", "c" * 40, quiet_report()), 1)
        do_tag.assert_not_called()
        do_bump.assert_not_called()


class Tagging(unittest.TestCase):
    """Deciding whether a source commit needs the release tag."""

    SHA = "a" * 40

    def state(self, ref: object) -> object:
        """Return tag_state with the tag lookup replaced by `ref` (an exception means no tag)."""
        def fake_json(path: str) -> object:
            if isinstance(ref, Exception):
                raise ref
            if "git/tags/" in path:
                return {"object": {"sha": self.SHA}}
            return {"object": ref}
        with mock.patch.object(cr, "gh_json", side_effect=fake_json), mock.patch.object(cr, "say"):
            return cr.tag_state("o/r", "1.2.3.4", self.SHA, cr.Report())

    def test_no_tag(self) -> None:
        """A missing tag is created."""
        self.assertEqual(self.state(cr.GhError("Not Found")), "create")

    def test_lightweight_tag_on_commit(self) -> None:
        """A tag already on the commit is left alone."""
        self.assertEqual(self.state({"type": "commit", "sha": self.SHA}), "exists")

    def test_annotated_tag_on_commit(self) -> None:
        """An annotated tag is followed to the commit it points at."""
        self.assertEqual(self.state({"type": "tag", "sha": "t" * 40}), "exists")

    def test_tag_on_other_commit(self) -> None:
        """A tag on a different commit is an error and is never moved."""
        self.assertIsNone(self.state({"type": "commit", "sha": "b" * 40}))


class VersionBump(unittest.TestCase):
    """Deciding what the version bump still has to do."""

    def plan(self, base_version: str, branch_exists: bool, pull_request: str = "",
             branch_version: str = "") -> cr.BumpPlan:
        """Return plan_bump for Meadow.OS with the GitHub calls replaced."""
        def fake_json(path: str) -> object:
            if "git/ref/heads/main" in path:
                return {"object": {"sha": "c" * 40}}
            if branch_exists:
                return {"object": {"sha": "d" * 40}}
            raise cr.GhError("Not Found")

        def fake_raw(_repo: str, _path: str, ref: str) -> str:
            return (branch_version if ref.startswith("meadow-") else base_version) + "\n"

        with mock.patch.object(cr, "gh_json", side_effect=fake_json), \
                mock.patch.object(cr, "gh_raw", side_effect=fake_raw), \
                mock.patch.object(cr, "gh", return_value=pull_request):
            return cr.plan_bump("WildernessLabs/Meadow.OS", "2.999.51", "2.999.53")

    def test_bump_version_false_skips_the_repository(self) -> None:
        """A section with BumpVersion: false is planned as skipped, without asking GitHub."""
        spec = cr.ReleaseSpec(Path("release.yaml"), "", "2.5.7", "", "", "", "", "Legacy", "a", "b",
                              os_bump=True, esp32_bump=False)
        with mock.patch.object(cr, "plan_bump", side_effect=lambda repo, *_: repo) as plan_bump:
            plans = cr.bump_plans(spec, [2, 5, 7, 30], "WildernessLabs/Meadow")
        plan_bump.assert_called_once_with("WildernessLabs/Meadow", "2.5.7", "2.5.9")
        self.assertEqual(plans[0], "WildernessLabs/Meadow")
        assert isinstance(plans[1], cr.BumpPlan)
        self.assertEqual((plans[1].repo, plans[1].skip),
                         ("WildernessLabs/Meadow-ESP32", "ESP32.BumpVersion is false in release.yaml"))

    def test_everything_needed(self) -> None:
        """At the released version with no branch: branch, commit and pull request."""
        plan = self.plan("2.999.51", False)
        self.assertIsNone(plan.skip)
        self.assertEqual((plan.need_branch, plan.need_commit, plan.need_pr), (True, True, True))
        self.assertEqual((plan.base, plan.branch), ("main", "meadow-2.999.53"))

    def test_already_bumped(self) -> None:
        """If the base branch already has the new version nothing is done."""
        self.assertIsNotNone(self.plan("2.999.53", False).skip)

    def test_unexpected_version(self) -> None:
        """A version.txt that is neither the old nor the new version is left alone."""
        self.assertIn("expected", self.plan("2.999.99", False).skip or "")

    def test_pull_request_exists(self) -> None:
        """An existing pull request means the bump is done."""
        self.assertIn("already exists", self.plan("2.999.51", True, "https://example/pull/1").skip or "")

    def test_resume_after_branch_created(self) -> None:
        """A branch with no commit yet only needs the commit and the pull request."""
        plan = self.plan("2.999.51", True, branch_version="2.999.51")
        self.assertEqual((plan.need_branch, plan.need_commit, plan.need_pr), (False, True, True))

    def test_resume_after_commit(self) -> None:
        """A branch that already has the new version only needs the pull request."""
        plan = self.plan("2.999.51", True, branch_version="2.999.53")
        self.assertEqual((plan.need_branch, plan.need_commit, plan.need_pr), (False, False, True))


if __name__ == "__main__":
    unittest.main()
