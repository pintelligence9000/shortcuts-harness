"""Regression tests drive the actual generated plist with a simulated runtime."""

import json
import plistlib
import unittest

from simulator import Simulator

from agent import NAME, RECENT_HEADER, Agent
from fixtures import SOURCES
from inspect_workflow import ACTIONS, ID, PARAM, PREFIX, ORIGINAL, load
from validate import validate
from workflow import token

PASS = dict(status="PASS", feedback="OK", contract="export f", report="open locally")
FIX = dict(status="FIX", feedback="fix function f", slot="1")
BAD = dict(status="BLOCKED", question="Choose an option?")
PLAN = dict(paths="a.js", plan="A small project")
NAME += "/Projects"
ACTIVE = NAME + "/Active.json"
RECENT = NAME + "/Recent.txt"
WORK = NAME + "/Demo"
FIRST = "20260101-010101-100"
NEXT = "20260101-010102-100"
THIRD = "20260101-010103-100"


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = plistlib.loads(plistlib.dumps(Agent().build().w, fmt=plistlib.FMT_BINARY))

    def play(self, *responses, files=None, **opts):
        self.sim = Simulator(self.w, files)
        self.sim.run(model=iter(responses), **opts)
        self.files = self.sim.files
        self.state = json.loads(self.files.get(ACTIVE, "{}"))
        return self.state

    def test_structure(self):
        self.assertEqual(validate(self.w)[0], [])
        if ORIGINAL.exists():
            self.assertEqual(len(validate(load(), legacy=True)[0]), 6)
        self.assertEqual(token("🚀 @{x}")["Value"]["attachmentsByRange"].keys(), {"{3, 1}"})
        for action in self.w[ACTIONS]:
            self.assertNotIn("mobilenotes", str(action).lower())
            self.assertNotIn("storedcontent", str(action))
            if action[ID] == PREFIX + "conditional":
                self.assertIn(action[PARAM].get("WFCondition"), (None, 100, 101))

    def test_english_interface_and_explicit_chatgpt(self):
        for action in self.w[ACTIONS]:
            # Non-English service error patterns are internal, never displayed.
            params = {k: v for k, v in action[PARAM].items() if k != "WFMatchTextPattern"}
            self.assertNotRegex(str(params), r"[А-Яа-яЁё]|in Russian")
        self.play(PLAN, "answer", PASS, PASS, engine="ChatGPT")
        self.assertEqual(self.sim.engines, ["ChatGPT"] * 4)
        self.assertIn("ChatGPT · Share task and code with the extension", self.sim.menus[-1][1])
        report = self.files[f"{WORK}/{FIRST}/REPORT.md"]
        self.assertIn("## How to run and test", report)
        self.assertIn("## Missing files\nNone", report)
        self.assertIn("Static review passed", self.sim.alerts[-1])

    def test_recent_switch_and_read_only_details(self):
        self.play(PLAN, "A", PASS, PASS)
        self.play(PLAN, "B", PASS, PASS, title="Café 2", files=self.files, session=NEXT)
        old = self.files.copy()
        self.play(files=self.files, mode="recent", project="Demo", action="history")
        self.assertEqual(self.sim.projects, ["Café 2", "Demo"])
        self.assertIn("Current project · Café 2", self.sim.menus[0][0])
        self.assertIn("Demo · COMPLETE", self.sim.menus[1][0])
        self.assertIn(f"{WORK}/{FIRST}", self.sim.alerts[-1])
        self.assertFalse(self.sim.calls or self.sim.writes)
        state = self.play(files=self.files, mode="recent", project="Demo", session=THIRD)
        self.assertEqual((state["Parent"], state["body1"]), (FIRST, "A"))
        self.assertEqual(self.files[RECENT].splitlines(), [
            RECENT_HEADER, f"Demo|{THIRD}", f"Café 2|{NEXT}"
        ])
        self.assertEqual(self.files[f"{WORK}/{FIRST}/state.json"], old[f"{WORK}/{FIRST}/state.json"])
        self.assertEqual(self.sim.writes.count(RECENT), 1)
        self.assertFalse(self.sim.calls)

    def test_export_other_project_keeps_active_and_recent(self):
        self.play(PLAN, "A", PASS, PASS)
        self.play(PLAN, "B", PASS, PASS, title="Second", files=self.files, session=NEXT)
        old = self.files.copy()
        self.play(files=self.files, mode="recent", project="Demo", action="export", session=THIRD)
        self.assertEqual(self.files[f"{WORK}/{THIRD}/Demo.zip"], {"a.js": "A"})
        self.assertEqual({k: self.files[k] for k in old}, old)
        self.assertFalse(self.sim.calls)

    def test_empty_snapshot_export_points_to_session(self):
        self.play(PLAN, "", "", "")
        self.play(files=self.files, mode="export", session=NEXT)
        self.assertIn("No files to zip", self.sim.alerts[-1])
        self.assertNotIn(f"{WORK}/{NEXT}/Project", self.sim.alerts[-1])
        self.assertFalse(any(path.endswith(".zip") for path in self.sim.writes))

    def test_recent_limits_and_duplicate_names(self):
        files = {}
        for i in range(21):
            self.play(PLAN, str(i), PASS, PASS, files=files, title=f"Project {i}")
        self.play(PLAN, "a", PASS, PASS, files=files, title="PROJECT 4", session=NEXT)
        self.play(files=files, mode="recent", project="PROJECT 4", action="history")
        self.assertEqual(self.sim.projects, ["PROJECT 4"] + [
            f"Project {i}" for i in range(20, 0, -1) if i != 4
        ])
        self.assertIn(f"{NAME}/Project 0/{FIRST}/state.json", files)

    def test_recent_invalid_or_missing(self):
        self.play(mode="recent")
        self.assertIn("No recent projects", self.sim.alerts[-1])
        for index in ("foreign", RECENT_HEADER + "\n../bad|" + FIRST,
                      RECENT_HEADER + "\nDemo|../bad", RECENT_HEADER + "\nGone|" + FIRST):
            files = {RECENT: index}
            self.play(files=files, mode="recent")
            self.assertFalse(self.sim.writes or self.sim.calls)
            self.assertIn("Files", self.sim.alerts[-1])
        self.play(PLAN, "A", PASS, PASS, files={RECENT: "foreign"})
        self.assertEqual(self.files[RECENT], "foreign")
        self.assertEqual(self.state["Status"], "COMPLETE")

    def test_recent_restore_revalidates_identity_and_paths(self):
        state = self.play(PLAN, "A", PASS, PASS)
        for field, value in (("Paths", "../x.js"), ("Session", NEXT), ("ProjectName", "Other")):
            files = self.files.copy()
            files[f"{WORK}/{FIRST}/state.json"] = json.dumps({**state, field: value})
            self.play(files=files, mode="recent", session=THIRD)
            self.assertFalse(self.sim.writes or self.sim.calls)

    def test_interrupted_project_visible_and_editable_by_name(self):
        with self.assertRaises(StopIteration):
            self.play(PLAN, "first")
        files = self.sim.files
        self.assertEqual(files[RECENT], RECENT_HEADER + "\nDemo|" + FIRST)
        state = self.play("fixed", PASS, PASS, mode="recent", action="edit", session=NEXT,
                          change="a.js\nFix it", files=files, engine="ChatGPT")
        self.assertEqual((state["body1"], state["prior1"]), ("fixed", "first"))
        self.assertEqual(self.sim.engines, ["ChatGPT"] * 3)

    def test_open_legacy_snapshot_without_index(self):
        state = self.play(PLAN, "A", PASS, PASS)
        del state["ProjectName"]
        state["Schema"] = "NoteCode5"
        result = self.play(PASS, mode="open", choice="old.json", files={"old.json": json.dumps(state)})
        self.assertEqual(result["ProjectName"], "Imported Project")
        self.assertEqual(self.files[RECENT], RECENT_HEADER + "\nImported Project|" + FIRST)

    def test_previous_checkpoint_and_copy(self):
        self.play(PLAN, "A", PASS, PASS)
        self.play(files=self.files, mode="recover", action="history")
        self.assertIn("Step 2", self.sim.alerts[-1])
        self.assertFalse(self.sim.writes or self.sim.calls)
        self.play(files=self.files, mode="rename", title="demo", session=NEXT)
        self.assertFalse(self.sim.writes)

    def test_native_variants_never_fall_back_to_production(self):
        for variant in ("fixture", "fixture-resume", "neon", "neon-resume"):
            workflow = Agent(variant).build().w
            self.assertEqual(validate(workflow)[0], [])
            for action in workflow[ACTIONS]:
                if action[ID] in (PREFIX + "documentpicker.open", PREFIX + "documentpicker.save"):
                    self.assertIn("Iphone-VideCode-Tests/", str(action[PARAM]))
        first = Simulator(Agent("fixture").build().w).run()
        resumed = Simulator(Agent("fixture-resume").build().w, first.files).run(mode="recent", session=NEXT)
        self.assertEqual((first.v["Step"], resumed.v["Step"]), ("1", "7"))
        self.assertEqual(resumed.v["Status"], "COMPLETE")
        self.assertFalse(first.calls or resumed.calls)

    def test_bad_plans(self):
        for bad in [
            None,
            "",
            "not a dictionary",
            [],
            {},
            dict(plan="abc"),
            dict(paths="a.js"),
            dict(PLAN, paths=" "),
            dict(PLAN, paths="../a.js"),
            dict(PLAN, paths="/a.js"),
            dict(PLAN, paths="a.js\nA.JS"),
            dict(PLAN, paths="a.js\nb.js\na.js"),
            dict(PLAN, paths=["x.js"] * 13),
        ]:
            with self.subTest(bad=bad):
                self.play(bad, bad, bad)
                self.assertEqual(self.sim.writes, [f"{WORK}/{FIRST}/Request.txt"])
                self.assertEqual(len(self.sim.calls), 3)

    def test_formats_and_retry(self):
        for paths in [["a.js", "src/a.css"], "a.js\nsrc/a.css", " a.js\r\nsrc/a.css "]:
            state = self.play(None, {}, dict(PLAN, paths=paths), "x", "y", PASS, PASS, PASS)
            self.assertEqual(state["Status"], "COMPLETE")
            self.assertEqual(state["Paths"], "a.js\nsrc/a.css")

    def test_empty_and_doctype(self):
        state = self.play(dict(PLAN, paths="index.html"), "", "  ", "<!DOCTYPE html>")
        self.assertEqual(state["Status"], "PAUSED")
        self.assertNotIn("body1", state)
        self.assertIn("index.html", self.files[f"{WORK}/{FIRST}/REPORT.md"])

    def test_duplicate_and_rollback(self):
        state = self.play(PLAN, "A", FIX, "A", FIX, "B", FIX, "A", "A")
        self.assertEqual(state["body1"], "B")
        self.assertEqual(state["prior1"], "A")
        self.assertEqual(state["Status"], "PAUSED")
        self.assertEqual(self.files[f"{WORK}/{FIRST}/History/1/a.js"], "A")
        self.assertIn("fix function f", self.sim.calls[3])

    def test_multifile_export(self):
        state = self.play(dict(PLAN, paths=list(SOURCES)), *SOURCES.values(), PASS, PASS, PASS, PASS)
        self.assertEqual((state["Step"], state["Status"]), ("7", "COMPLETE"))
        self.assertEqual(
            {k.split("/Project/")[1]: v for k, v in self.files.items() if "/Project/" in k}, SOURCES
        )
        self.assertTrue(all("Act as the developer" in c for c in self.sim.calls[1:4]))

    def test_fences_and_unicode(self):
        code = '  // α 🚀\n    let x = "Ё";\n'
        state = self.play(PLAN, "```js\n" + code + "\n```", PASS, PASS)
        self.assertEqual(state["body1"], code)
        self.assertNotIn("prior1", state)

    def test_interruption_resume(self):
        with self.assertRaises(StopIteration):
            self.play(dict(PLAN, paths="a.js\nb.js"), "A")
        files = self.sim.files
        self.assertEqual(json.loads(files[ACTIVE])["Step"], "1")
        state = self.play("B", PASS, PASS, PASS, files=files, mode="resume", session=NEXT)
        self.assertEqual((state["Step"], state["body1"], state["Status"]), ("5", "A", "COMPLETE"))
        self.assertEqual(files[f"{WORK}/{NEXT}/Project/a.js"], "A")

    def test_missing_body_despite_complete(self):
        state = self.play(PLAN, "A", PASS, PASS)
        del state["body1"]
        self.files[ACTIVE] = json.dumps(state)
        state = self.play("B", PASS, PASS, files=self.files, mode="resume", session=NEXT)
        self.assertEqual(state["body1"], "B")
        self.assertEqual(state["ok1"], "yes")

    def test_premature_pass_and_blocked(self):
        state = self.play(
            PLAN, "A", BAD, {"status": "PASS"}, PASS, BAD, dict(status="PASS", feedback="ok"), PASS
        )
        self.assertEqual((state["Step"], state["Status"]), ("7", "COMPLETE"))

    def test_integration_repair(self):
        state = self.play(PLAN, "A", PASS, dict(FIX, slot="12"), FIX, "B", PASS, PASS)
        self.assertEqual((state["Step"], state["body1"], state["Status"]), ("7", "B", "COMPLETE"))

    def test_sync_and_history(self):
        self.play(PLAN, "A", PASS, PASS)
        self.files[f"{WORK}/{FIRST}/Project/a.js"] = "external"
        state = self.play(PASS, PASS, files=self.files, mode="sync", session=NEXT)
        self.assertEqual((state["body1"], state["prior1"]), ("external", "A"))
        self.assertEqual(state["Parent"], FIRST)

    def test_export_and_recover(self):
        self.play(PLAN, "A", PASS, PASS)
        del self.files[f"{WORK}/{FIRST}/Project/a.js"]
        old = self.files[ACTIVE]
        self.play(files=self.files, mode="export", session=NEXT)
        self.assertEqual(self.files[ACTIVE], old)
        self.assertEqual(self.files[f"{WORK}/{NEXT}/Project/a.js"], "A")
        self.assertEqual(self.files[f"{WORK}/{NEXT}/Demo.zip"], {"a.js": "A"})
        self.assertFalse(self.sim.calls)

    def test_update(self):
        self.play(PLAN, "A", PASS, PASS)
        state = self.play(FIX, "B", PASS, PASS, files=self.files, mode="edit", session=NEXT)
        self.assertEqual(state["prior1"], "A")
        self.assertIn("Fix appearance", state["Goal"])

    def test_direct_edit(self):
        self.play(PLAN, "function example() {}", PASS, PASS)
        state = self.play(
            "function example() { return 1 }",
            PASS,
            PASS,
            files=self.files,
            mode="edit",
            session=NEXT,
            change="a.js\nReturn 1",
        )
        self.assertIn("Act as the developer", self.sim.calls[0])
        self.assertIn("Declarations found by text search: function example", self.sim.calls[1])
        self.assertEqual(state["Status"], "COMPLETE")

    def test_refusals_never_replace_source(self):
        refusals = (
            "I'm sorry, but I can't assist with that request.",
            "I\u2019m sorry, but I can\u2019t help with that.",
            "I can\u2019t assist with that.",
            "I cannot help you with that.",
            "I'm unable to provide this file.",
            "Unfortunately, I am not able to do that.",
            "Sorry, I won't write this.",
            "As an AI, I cannot create that.",
            "Here is a.js:\n```js\nB\n```",
            "Sure!\n\n```\nB\n```\nThis fixes it.",
        )
        for reply in refusals:
            with self.subTest(reply=reply):
                state = self.play(PLAN, "A", FIX, reply, "B", PASS, PASS)
                self.assertEqual((state["Status"], state["body1"], state["prior1"]), ("COMPLETE", "B", "A"))
                self.assertFalse(any(reply == body for body in self.files.values()))

    def test_source_that_resembles_a_refusal(self):
        for body in ('const sorry = "I cannot help";', "// Sorry state, see below\nlet a;",
                     "I = 5\n", "# Here is the plan\n\n```\nnpm start\n```\nDone.",
                     "<p>Unfortunately, we can't ship there.</p>"):
            with self.subTest(body=body):
                self.assertEqual(self.play(PLAN, body, PASS, PASS)["body1"], body)

    def test_repeated_rollback_recovers_good_source(self):
        state = self.play(PLAN, "GOOD", FIX, "unusable", FIX, "GOOD", "GOOD", PASS, PASS)
        self.assertEqual((state["Status"], state["body1"], state["prior1"]), ("COMPLETE", "GOOD", "unusable"))

    def test_named_file_can_be_reverted(self):
        self.play(PLAN, "V1", FIX, "V2", PASS, PASS)
        state = self.play("V1", PASS, PASS, files=self.files, mode="edit", session=NEXT,
                          change="a.js\nUndo the last change")
        self.assertEqual((state["Status"], state["body1"]), ("COMPLETE", "V1"))

    def test_edit_path_case_and_spaces(self):
        self.play(dict(PLAN, paths="a.js\nsrc/b.css"), "A", "B", PASS, PASS, PASS)
        files = self.files
        for i, line in enumerate(("Src/b.css", "src/B.CSS  ", "\n src/b.css\r")):
            with self.subTest(line=line):
                state = self.play("C", PASS, PASS, PASS, files=files.copy(), mode="edit",
                                  session=f"20260102-01010{i}-100", change=line + "\nBigger text")
                self.assertIn("Act as the developer", self.sim.calls[0])
                self.assertEqual((state["body1"], state["body2"], state["Status"]), ("A", "C", "COMPLETE"))

    def test_edit_unknown_path_offers_files(self):
        self.play(dict(PLAN, paths="a.js\nb.js"), "A", "B", PASS, PASS, PASS)
        state = self.play("C", PASS, PASS, PASS, files=self.files, mode="edit", session=NEXT,
                          change="bb.js\nFix it", project="b.js")
        self.assertEqual(self.sim.projects, ["a.js", "b.js"])
        self.assertEqual((state["body2"], state["Status"]), ("C", "COMPLETE"))

    def test_edit_without_change_is_not_complete(self):
        self.play(PLAN, "A", PASS, PASS)
        files = self.files
        for replies, change in (((PASS, PASS), "Bigger text"), (("A", PASS, PASS), "a.js\nBigger text")):
            with self.subTest(change=change):
                state = self.play(*replies, files=files.copy(), mode="edit", session=NEXT, change=change)
                self.assertEqual((state["Status"], state["body1"]), ("PAUSED", "A"))
                self.assertIn("was not applied", self.sim.alerts[-1])
                self.assertIn("was not applied", self.files[f"{WORK}/{NEXT}/REPORT.md"])
                state = self.play(PASS, files=self.files, mode="resume", session=THIRD)
                self.assertEqual(state["Status"], "COMPLETE")
                self.assertNotIn("was not applied", self.sim.alerts[-1])

    def test_edit_of_named_file_tracks_that_file(self):
        self.play(dict(PLAN, paths="a.js\nb.js"), "A", "B", PASS, PASS, PASS)
        state = self.play("B", FIX, "A2", PASS, PASS, PASS, files=self.files, mode="edit",
                          session=NEXT, change="b.js\nBigger text")
        self.assertEqual((state["body1"], state["body2"], state["Status"]), ("A2", "B", "PAUSED"))

    def test_unapplied_edit_survives_interruption(self):
        self.play(PLAN, "A", PASS, PASS)
        with self.assertRaises(StopIteration):
            self.play(PASS, files=self.files, mode="edit", session=NEXT)
        state = self.play(PASS, files=self.sim.files, mode="resume", session=THIRD)
        self.assertEqual(state["Status"], "PAUSED")

    def test_snapshot_without_edit_tracking_still_opens(self):
        state = self.play(PLAN, "A", PASS, PASS)
        del state["Unapplied"]
        files = {ACTIVE: json.dumps(state)}
        self.assertEqual(self.play(files=files, mode="resume", session=NEXT)["Status"], "COMPLETE")
        state = self.play("B", PASS, PASS, files=files, mode="edit", session=THIRD, change="a.js\nFix it")
        self.assertEqual((state["Status"], state["body1"]), ("COMPLETE", "B"))

    def test_duplicate_triggers_review(self):
        state = self.play(PLAN, "A", FIX, "A", PASS, PASS)
        self.assertIn("reproduced existing code", self.sim.calls[4])
        self.assertEqual(state["Status"], "COMPLETE")
        self.assertNotIn("prior1", state)

    def test_no_overwrite_on_bad_plan(self):
        self.play(PLAN, "A", PASS, PASS)
        old = self.files.copy()
        self.play(None, None, None, files=self.files, session=NEXT)
        self.assertEqual({k: self.files[k] for k in old}, old)

    def test_settings_and_partial_export(self):
        self.play(mode="settings", choice="6")
        self.play(dict(PLAN, paths=list(SOURCES)), *SOURCES.values(), PASS, PASS, PASS, files=self.files)
        self.assertEqual(self.state["Status"], "PAUSED")
        self.assertEqual(self.state["Step"], "6")
        self.play(PASS, files=self.files, mode="resume", session=NEXT)
        self.assertEqual(self.state["Status"], "COMPLETE")

    def test_select_model(self):
        from models import MODELS

        for name, value in MODELS.items():
            state = self.play(PLAN, "A", PASS, PASS, title="Мой проект 7", engine=name)
            self.assertEqual(self.sim.engines, [value] * 4)
            self.assertEqual(state["Engine"], name)
            self.assertIn(f"{NAME}/Мой проект 7/{FIRST}/Project/a.js", self.files)

    def test_local_review_preserves_all_chunks(self):
        body = "a" * 3200 + "b" * 3200 + "last 🚀"
        state = self.play(
            PLAN, body, PASS, PASS, PASS, PASS, engine="On-Device", goal="task " * 300 + "latest change"
        )
        chunks = [c.split("Excerpt:\n")[1] for c in self.sim.calls if "Excerpt:\n" in c]
        self.assertEqual(len(chunks), 3)
        self.assertEqual("".join(chunks), body)
        self.assertIn("latest change", self.sim.calls[2])
        self.assertIn("module summaries", state["Report"])
        self.assertEqual(state["Status"], "COMPLETE")

    def test_local_pause_keeps_repair_for_cloud(self):
        body = "x" * 7800
        state = self.play(PLAN, body, PASS, FIX, engine="On-Device")
        self.assertEqual(len(self.sim.calls), 4)
        self.assertEqual((state["Status"], state["body1"], state["ok1"]), ("PAUSED", body, "no"))
        self.assertIn("Cloud Pro", self.files[f"{WORK}/{FIRST}/REPORT.md"])
        self.assertEqual(state["Feedback"], FIX["feedback"])
        state = self.play(
            "new", PASS, PASS, files=self.files, engine="Cloud Pro", mode="resume", session=NEXT
        )
        self.assertIn(body, self.sim.calls[0])
        self.assertEqual((state["Status"], state["prior1"]), ("COMPLETE", body))

    def test_local_too_long_to_review(self):
        state = self.play(PLAN, "x" * 19201, *([PASS] * 6), engine="On-Device")
        self.assertEqual((state["Status"], state["ok1"]), ("PAUSED", "no"))
        self.assertIn("Cloud Pro", self.sim.alerts[-1])

    def test_local_oversize_task_saved_before_planning(self):
        goal = "x" * 8000
        self.play(engine="On-Device", goal=goal)
        self.assertFalse(self.sim.calls)
        self.assertIn(goal, self.files[f"{WORK}/{FIRST}/Request.txt"])
        self.assertNotIn(ACTIVE, self.files)

    def test_fallback_is_opt_in(self):
        state = self.play({}, PLAN, "A", PASS, PASS, engine="Auto")
        self.assertEqual(self.sim.engines, ["Apple Intelligence"] + ["Apple Intelligence on Device"] * 4)
        self.assertEqual(state["Engine"], "On-Device")
        state = self.play(PLAN, "Too many requests", "A", PASS, PASS, engine="Cloud Pro")
        self.assertEqual(self.sim.engines, ["Apple Intelligence Pro"] * 5)
        self.assertEqual(state["body1"], "A")

    def test_request_survives_provider_failure(self):
        with self.assertRaises(StopIteration):
            self.play(engine="ChatGPT", title="Моя игра")
        files = self.sim.files
        self.assertNotIn(ACTIVE, files)
        state = self.play(
            PLAN,
            "A",
            PASS,
            PASS,
            mode="open",
            files=files,
            session=NEXT,
            choice=f"{NAME}/Моя игра/{FIRST}/Request.txt",
        )
        self.assertEqual(state["ProjectName"], "Моя игра")
        self.assertEqual(state["Engine"], "Cloud")

    def test_restore_and_rename(self):
        self.play(PLAN, "A", PASS, PASS)
        previous = self.files[NAME + "/Previous.json"]
        self.assertEqual(json.loads(previous)["Step"], "2")
        state = self.play(files=self.files, mode="rename", session=NEXT, title="Копия")
        self.assertEqual(state["ProjectName"], "Копия")
        self.assertFalse(self.sim.calls)
        self.assertIn(f"{NAME}/Копия/{NEXT}/Project/a.js", self.files)

    def test_unsafe_titles_and_foreign_files(self):
        for bad in ["../bad", "C:/bad", ".hidden", "~user", "a" * 57]:
            self.play(title=bad)
            self.assertFalse(self.sim.writes)
        files = {ACTIVE: "unrelated", NAME + "/Previous.json": "other"}
        self.sim = Simulator(self.w, files).run(model=iter([PLAN, "A", PASS, PASS]))
        self.assertEqual(files[ACTIVE], "unrelated")
        self.assertEqual(files[NAME + "/Previous.json"], "other")

    def test_auto_recovers_interrupted_cloud_locally(self):
        with self.assertRaises(StopIteration):
            self.play(PLAN, "A", engine="Cloud Pro")
        files = self.sim.files
        self.assertIn("state.json", files[f"{WORK}/{FIRST}/REPORT.md"])
        state = self.play(PASS, PASS, mode="resume", engine="Auto", files=files, session=NEXT)
        self.assertEqual(self.sim.engines, ["Apple Intelligence on Device"] * 2)
        self.assertEqual(state["Status"], "COMPLETE")
