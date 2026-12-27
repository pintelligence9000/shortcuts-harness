"""Generate the Shortcuts-harness workflow and isolated native test variants."""

import prompts
from models import CHOICES, MODELS, call
from workflow import ROOT, Flow, attachment, token

PROJECT_NAME = "Shortcuts-harness"
VERSION = "2.2"
# Keep the published workflow and existing iCloud project folders compatible.
NAME = "Iphone-VideCode"
RELEASE = f"{NAME} {VERSION}"
SCHEMA = "Iphone-VideCode/1"
TITLE_BODY = r"[\w-](?:[\w -]{0,54}[\w-])?"
TITLE = rf"\A{TITLE_BODY}\z"
MARKER = r'(?s)\A\s*\{.*"Schema"\s*:\s*"Iphone-VideCode\\?/1".*\}\s*\z'
SESSION_BODY = r"[0-9]{8}-[0-9]{6}-[0-9]{3}"
SESSION = rf"\A{SESSION_BODY}\z"
RECENT_HEADER = "Iphone-VideCode/Recent/1"
RECENT_FORMAT = rf"\A{RECENT_HEADER}(?:\n{TITLE_BODY}\|{SESSION_BODY}){{0,20}}\z"
PATH = r"(?:[a-zA-Z0-9_-]{1,48}/){0,4}[a-zA-Z0-9_-]{1,48}(?:\.[a-zA-Z0-9_-]{1,24}){1,4}"
PATHS = rf"\A{PATH}(?:\n{PATH}){{0,11}}\z"
DUPE = r"(?im)^([^\n]+)$(?:\n[^\n]*)*\n\1$"
FENCE = r"(?s)\A\s*```[a-zA-Z0-9_+#.-]*[ \t]*\r?\n(.*?)\r?\n```\s*\z"
# Replies that apologize or decline instead of returning source.
REFUSAL = (
    r"(?i)\A\s*(?:rate limit exceeded|usage limit reached|too many requests|service unavailable|достигнут лимит|сервис недоступен"
    r"|I(?: can(?:no|['’])t| am unable to| am not able to|['’]m unable to|['’]m not able to) (?:\w+ ){0,2}"
    r"(?:assist|help|fulfil|provide|comply|create|generate|write|complete|do)"
    r"|(?:(?:I['’]m|I am) )?(?:(?:so|very) )?(?:sorry|I apologi[sz]e|unfortunately|as an AI)\b[^\n]{0,80}"
    r"\b(?:can(?:no|['’])t|won['’]t|unable to|not able to|not something I can)\b)"
)
WRAPPER = r"(?i)\A\s*(?:(?:here(?:['’]s| is| are)|sure|certainly|of course|below is)\b[^\n]*\n\s*)?```"
DEFAULTS = dict(
    Step="0",
    Operation="scan",
    Status="WORKING",
    Feedback="Implement the next planned file.",
    Report="Project review is still in progress.",
    FixSlot="0",
    # An edit waiting for its first accepted write: a file number, "any" or "0".
    Unapplied="0",
)
UNAPPLIED = (
    "The review passed, but your requested change was not applied. Open the project again. "
    "Choose Make Changes with a file path on the first line, or Continue to keep it as it is."
)
MENU = {
    "New Project": "new",
    "Current Project": "current",
    "Recent Projects": "recent",
    "Open from Files": "open",
    "Settings & Tools": "tools",
}
PROJECT = {
    "Continue": "resume",
    "Make Changes": "edit",
    "Export ZIP": "export",
    "Project Details": "history",
    "Save a Copy": "rename",
    "Import File Edits": "sync",
}
TOOLS = {
    "Previous Checkpoint": "recover",
    "Step Limit": "settings",
    "Test File Access": "test",
}
PROMPTS = dict(
    Plan=prompts.PLAN, Write=prompts.WRITE, Review=prompts.REVIEW, Integrate=prompts.INTEGRATE
)


class Agent(Flow):
    def __init__(self, variant="main"):
        super().__init__()
        self.variant = variant
        self.root = (
            NAME + "/Projects"
            if variant == "main"
            else f"{NAME}-Tests/" + ("Neon" if variant.startswith("neon") else "Fixture")
        )
        self.folder = self.root + "/@{ProjectName}/@{Session}"
        self.active = self.root + "/Active.json"

    def tell(self, s):
        if self.variant == "main":
            self.add(
                "alert",
                WFAlertActionTitle=NAME,
                WFAlertActionMessage=token(s),
                WFAlertActionCancelButtonShown=False,
            )
        else:
            self.text(s)

    def stop(self, s):
        self.tell(s)
        self.add("exit")

    def require(self, var, pattern, message):
        with self.when(self.match(var, pattern), 101):
            self.stop(message)

    def default(self, var, value):
        with self.when(self.match(var, r"\S"), 101):
            self.let(var, value)

    def short(self, var, source, n):
        self.bind(var, self.replace(source, rf"(?s)\A(.{{1,{n}}}).*\z", "$1"))

    def brief(self):
        # Preserve the latest change request, which is appended to the task.
        self.bind("Brief", self.replace("Goal", r"(?s)\A(.{400}).{5,}(.{295})\z", "$1 ... $2"))

    def checked_save(self, var, leaf, path):
        with self.when(self.save(var, leaf, path), 101):
            self.stop("Could not save " + path + ". Check iCloud Drive and available storage.")

    def dispatch(self, role, prompt=None):
        """A build-time test double replaces only model actions, never agent decisions."""
        if self.variant.startswith("fixture"):
            from fixtures import respond

            respond(self, role)
        else:
            self.let("Prompt", prompt or PROMPTS[role])
            with self.eq("Engine", "On-Device"):
                if role == "Write":
                    with self.when(self.match("Prompt", r"(?s)\A.{6001}")):
                        self.brief()
                        self.short("Instructions", "Feedback", 600)
                        self.let("Prompt", prompts.LOCAL_WRITE)
                with self.when(self.match("Prompt", r"(?s)\A.{7501}")):
                    if role == "Plan":
                        self.stop(
                            "This task is too long for On-Device. Open Request.txt in "
                            + self.folder
                            + " and choose Cloud or Cloud Pro."
                        )
                    else:
                        self.let("ContextLimit", "yes")
            self.let("Reply", "")
            with self.eq("ContextLimit", "no"):
                for model in MODELS:
                    with self.eq("Engine", model):
                        call(self, model, "Text" if role == "Write" else "Dictionary")

    def choose_model(self):
        if self.variant == "main":
            self.menu("Model", CHOICES, "@{ProjectName} · Choose a model for this run")
        else:
            self.let("Model", "Cloud Pro" if self.variant in ("neon", "neon-edit") else "Cloud")
        self.let("Engine", "@{Model}")
        with self.eq("Model", "Auto"):
            self.let("Engine", "Cloud")
            with self.eq("Interrupted", "yes"):
                self.let("Engine", "On-Device")

    def fallback(self):
        with self.eq("Model", "Auto"):
            self.let("Engine", "On-Device")

    def check_folder(self):
        self.require(
            "ProjectName",
            TITLE,
            "Use 1–56 letters, digits, spaces, hyphens or underscores. Start and end with a non-space character.",
        )
        with self.when(self.file(self.folder)):
            self.stop("This session folder already exists. Run the shortcut again.")

    def ask_name(self):
        self.ask("ProjectName", "Project name in Files, for example Neon Escape")
        self.bind("ProjectName", self.replace("ProjectName", r"\A\s+|\s+\z", ""))
        self.default("ProjectName", "Project @{Session}")

    def fields(self, names):
        # A non-object result never reaches Get Dictionary Value.
        for field in names:
            self.let("R" + field, "")
        with self.when("Reply"):
            self.as_text("Object", "Reply")
            with self.when(self.match("Object", r"(?s)\A\s*\{.*\}\s*\z")):
                for field in names:
                    self.get("Field", field, "Reply")
                    self.let("R" + field, "@{Field}")

    def home(self):
        # A damaged snapshot must not prevent starting a different project.
        self.let("Home", RELEASE)
        with self.when(self.match("Active", MARKER)):
            self.bind("Label", self.match("Active", rf'"ProjectName"\s*:\s*"{TITLE_BODY}"'))
            self.bind("Label", self.replace("Label", r'\A"ProjectName"\s*:\s*"|"\z', ""))
            with self.when(self.match("Label", TITLE)):
                self.let("Home", RELEASE + "\nCurrent project · @{Label}")
        self.menu("Mode", MENU, "@{Home}")
        with self.eq("Mode", "tools"):
            self.menu("Mode", TOOLS, "Settings & Tools")

    def recent_projects(self):
        self.let("Recent", RECENT_HEADER)
        with self.when(self.file(self.root + "/Recent.txt")):
            self.as_text("Recent", self.file(self.root + "/Recent.txt"))
        with self.eq("Mode", "recent"):
            self.require("Recent", RECENT_FORMAT,
                         "Recent.txt has an unsupported format. Use Open from Files and select state.json.")
            self.bind("Titles", self.match("Recent", rf"(?m)^{TITLE_BODY}(?=\|)"))
            self.require("Titles", r"\S",
                         "No recent projects yet. Start a new project or open a saved state.json from Files.")
            self.choose("Selected", "Titles", "Recent Projects · Most recent first")
            self.require("Selected", TITLE, "Choose a project name from the list.")
            # Compare as text using a backreference. Never interpolate a title into a pattern.
            self.let("Lookup", "@{Selected}\n@{Recent}")
            self.bind("SelectedSession", self.replace(
                "Lookup", rf"(?s)\A({TITLE_BODY})\n.*?\n\1\|({SESSION_BODY})(?:\n.*)?\z", "$2"
            ))
            self.require("SelectedSession", SESSION, "This project is no longer in Recent Projects.")
            self.as_text("Raw", self.file(self.root + "/@{Selected}/@{SelectedSession}/state.json"))
            self.require("Raw", r"\S",
                         "This session is unavailable. Check iCloud Drive or open another state.json from Files.")

    def remember_project(self):
        # Only the first successful checkpoint changes the index. The same
        # session's state.json continues to receive every later checkpoint.
        with self.when("Mode", 5, "export"):
            with self.when(self.match("Recent", RECENT_FORMAT)) as foreign:
                self.bind("Rows", self.replace("Recent", rf"\A{RECENT_HEADER}", ""))
                self.let("Rows", "@{ProjectName}|@{Session}@{Rows}")
                self.bind("Rows", self.replace(
                    "Rows", r"(?i)\A([^\n|]+)(\|[^\n]*(?:\n[^\n]*)*)\n\1\|[^\n]*", "$1$2"
                ))
                self.bind("Rows", self.replace("Rows", r"(?s)\A((?:[^\n]+\n){19}[^\n]+)\n.*\z", "$1"))
                self.let("Index", RECENT_HEADER + "\n@{Rows}")
                self.require("Index", RECENT_FORMAT, "Could not update Recent Projects. Your session is saved.")
                self.checked_save("Index", "Recent.txt", self.root + "/Recent.txt")
                foreign()
                self.tell("Recent.txt has an unsupported format and was left unchanged. Your session is saved.")

    def project_menu(self):
        with self.eq("Mode", "recent"):
            with self.when("ProjectName", 5, "@{Selected}"):
                self.stop("The project name does not match the saved session. Open state.json from Files.")
            with self.when("Parent", 5, "@{SelectedSession}"):
                self.stop("The session ID does not match the folder. Open state.json from Files.")
        with self.when(self.match("Mode", r"\A(?:current|recent|open|recover)\z")):
            self.menu("Mode", PROJECT, "@{ProjectName} · @{Status}\nStep @{Step} · @{Engine}")
        with self.eq("Mode", "history"):
            self.stop(
                "@{ProjectName} · @{Status} · Step @{Step}\nModel · @{Engine}\n\n@{Paths}\n\n"
                "Files → iCloud Drive → Shortcuts → " + self.root + "/@{ProjectName}/@{Parent}\n"
                "Open Project for source files, History for earlier drafts or REPORT.md for details."
            )
        with self.eq("Mode", "sync"):
            self.require("Parent", SESSION, "This snapshot has no valid session folder for importing edits.")
        with self.eq("Mode", "rename"):
            self.let("OriginalName", "@{ProjectName}")
            self.ask_name()
            self.let("Names", "@{OriginalName}\n@{ProjectName}")
            with self.when(self.match("Names", r"(?i)\A([^\n]+)\n\1\z")):
                self.stop("Choose a different name for the copy.")

    def start(self):
        self.add(
            "comment",
            WFCommentActionText=NAME
            + " · Files → iCloud Drive → Shortcuts → "
            + self.root
            + "\nEach run saves a new folder. Use Current Project, Recent Projects or Open from Files. Run one copy at a time.",
        )
        self.let("Budget", "36")
        self.let("ContextLimit", "no")
        self.as_text("Active", self.file(self.active))
        if self.variant == "main":
            self.home()
            self.as_text("Limit", self.file(self.root + "/Budget.txt"))
            with self.when(self.match("Limit", r"\A(?:6|12|24|36|60)\z")):
                self.let("Budget", "@{Limit}")
            with self.eq("Mode", "settings"):
                with self.when("Limit"):
                    self.require(
                        "Limit",
                        r"\A(?:6|12|24|36|60)\z",
                        "Budget.txt contains an unsupported value. The file was left unchanged.",
                    )
                self.menu("Budget", {f"{n} steps": str(n) for n in (6, 12, 24, 36, 60)},
                          "Step Limit · Currently @{Budget} per run")
                self.checked_save("Budget", "Budget.txt", self.root + "/Budget.txt")
                self.stop("Each run is limited to @{Budget} steps. Planning is separate.")
        else:
            self.let("Mode", {"neon-edit": "edit", "neon-resume": "resume",
                              "fixture-resume": "recent"}.get(self.variant, "new"))
            if self.variant == "fixture":
                self.let("Budget", "1")
        self.session_label()
        self.require("Session", SESSION, "Could not create a session folder name.")
        with self.eq("Mode", "test"):
            self.let("ProjectName", "Diagnostics")
            self.check_folder()
            self.let("Probe", "  // File check 🚀\n    const test = true;\n")
            dest = self.folder + "/src/probe.js"
            self.checked_save("Probe", "probe.js", dest)
            self.as_text("Result", self.file(dest))
            with self.eq("Result", "@{Probe}"):
                self.stop("File saved and read back successfully.\n" + dest)
            self.stop("The saved text differs from the original.")
        self.let("Parent", "—")
        self.let("Interrupted", "no")
        self.let("Model", "Cloud")
        self.let("Engine", "Cloud")
        self.let("Publish", "yes")
        self.let("Backup", "yes")
        with self.when(self.file(self.root + "/Previous.json")):
            self.as_text("Older", self.file(self.root + "/Previous.json"))
            with self.when(self.match("Older", MARKER), 101):
                self.let("Backup", "no")
        with self.when(self.file(self.active)):
            with self.when(self.match("Active", MARKER), 101):
                self.let("Publish", "no")
                self.let("Active", "")
                self.tell(
                    "Active.json has an unsupported format. It will be left unchanged. Use Open from Files and select state.json in a project folder."
                )
        with self.eq("Mode", "open"):
            self.as_text("Raw", self.output("file.select", "File", SelectMultiple=False))
            with self.when(self.match("Raw", r"\AIphone-VideCode Request\n")):
                self.let("Mode", "retry")
        if self.variant == "main" or self.variant.startswith("fixture"):
            self.recent_projects()
        with self.when(self.match("Mode", r"\A(?:new|retry)\z")) as other:
            self.create()
            other()
            self.restore()
            if self.variant in ("main", "fixture-resume"):
                self.project_menu()
            self.check_folder()
        self.require("Paths", PATHS, "The project file list contains an invalid path.")
        with self.when(self.match("Paths", DUPE)):
            self.stop("The project file list contains duplicate paths.")
        self.bind("Files", self.match("Paths", r"(?m)^[^\n]+$"))
        self.require("Step", r"\A[0-9]{1,8}\z", "Invalid step number.")
        with self.eq("Mode", "edit"):
            if self.variant == "neon-edit":
                self.let("Change", (ROOT / "tests/neon-change.txt").read_text())
            else:
                self.ask(
                    "Change",
                    "What should change? To edit one file, put its path on the first line.\n@{Paths}",
                )
            self.require("Change", r"\S", "Describe the change before continuing.")
            self.find_edit_path()
            self.let("Goal", "@{Goal}\nLatest requested change (takes priority): @{Change}")
            self.let("Feedback", "Apply this change where relevant: @{Change}")
            self.let("Operation", "scan")
            self.let("FixSlot", "0")
            self.let("Status", "WORKING")
            self.let("Report", DEFAULTS["Report"])
            self.let("Unapplied", "any")
        self.let("Running", "yes")
        with self.when(self.match("Mode", r"\A(?:export|rename)\z")):
            self.let("Running", "no")
        self.prepare_files()
        for key in ("Session", "Parent", "ProjectName", "Goal", "Plan", "Paths"):
            self.put(key, "@{" + key + "}")
        with self.eq("Status", "COMPLETE"):
            self.let("Running", "no")
        with self.eq("Running", "yes"):
            self.let("Status", "WORKING")
            with self.when(self.match("Mode", r"\A(?:new|retry)\z"), 101):
                self.choose_model()
        self.checkpoint()
        if self.variant == "main" or self.variant.startswith("fixture"):
            self.remember_project()

    def find_edit_path(self):
        # Keyboards capitalize the first letter and leave trailing spaces.
        self.bind("EditPath", self.match("Change", r"\A\s*[^\r\n]+"))
        self.bind("EditPath", self.replace("EditPath", r"\A\s+|\s+\z", ""))
        with self.when(self.match("EditPath", rf"\A{PATH}\z")):
            self.let("Lookup", "@{EditPath}\n@{Paths}")
            with self.when(self.match("Lookup", r"(?i)\A([^\n]+)\n(?:[^\n]+\n)*\1(?:\n|\z)"), 101):
                self.choose("EditPath", "Files", "@{EditPath} is not in this project. Which file should change?")

    def create(self):
        if self.variant == "main":
            with self.eq("Mode", "retry") as fresh:
                self.bind("ProjectName", self.replace("Raw", r"(?s)\A[^\n]*\n([^\n]+)\n.*\z", "$1"))
                self.bind("Goal", self.replace("Raw", r"\A[^\n]*\n[^\n]+\n", ""))
                fresh()
                self.ask_name()
                self.ask(
                    "Goal",
                    "What should @{ProjectName} do? Include key features, required files and how to test it.",
                )
        elif self.variant.startswith("neon"):
            self.let("ProjectName", "Neon Escape")
            self.let("Goal", (ROOT / "tests/neon.txt").read_text())
        else:
            self.let("ProjectName", "Fixture 2")
            self.let("Goal", "Make three local test files")
        self.require("Goal", r"\S", "Enter a task to continue.")
        self.check_folder()
        self.let("Request", "Iphone-VideCode Request\n@{ProjectName}\n@{Goal}")
        self.checked_save("Request", "Request.txt", self.folder + "/Request.txt")
        self.choose_model()
        self.let("Ready", "no")
        self.let("Hint", "Return exactly plan and paths.")
        with self.group("repeat.count", WFRepeatCount=3.0):
            with self.eq("Ready", "no"):
                self.dispatch("Plan")
                self.fields(["plan", "paths"])
                self.let("Plan", "@{Rplan}")
                self.bind("Paths", self.replace("Rpaths", r"\r\n?", "\n"))
                self.bind("Paths", self.replace("Paths", r"\A\s+|\s+\z", ""))
                self.let(
                    "Hint",
                    "Invalid response. Include a nonempty plan and unique paths as lines, no bullets or fences.",
                )
                with self.when(self.match("Plan", r"\S")):
                    with self.when(self.match("Paths", PATHS)):
                        with self.when(self.match("Paths", DUPE), 101):
                            self.let("Ready", "yes")
                with self.eq("Ready", "no"):
                    self.fallback()
        with self.eq("Ready", "no"):
            self.stop(
                "The planner did not provide 1–12 unique file paths. Open Request.txt in "
                + self.folder
                + " and try another model. Your previous project is unchanged."
            )
        self.empty_dict("State")
        self.put("Schema", SCHEMA)
        for k, v in DEFAULTS.items():
            self.let(k, v)

    def restore(self):
        with self.when(self.match("Mode", r"\A(?:open|recent|recover)\z"), 101):
            self.let("Raw", "@{Active}")
            if self.root == NAME + "/Projects":
                with self.when("Raw", 101):
                    self.as_text("Raw", self.file(NAME + "/Active.json"))
        with self.eq("Mode", "recover"):
            self.as_text("Raw", self.file(self.root + "/Previous.json"))
        self.require(
            "Raw", r"(?s)\A\s*\{.+\}\s*\z", "No saved project found. Choose New Project or open state.json from Files."
        )
        self.bind("State", self.output("detect.dictionary", "Dictionary", WFInput=attachment("Raw")))
        self.get("Schema", "Schema")
        self.require(
            "Schema", r"\A(?:Iphone-VideCode/1|NoteCode5)\z", "This state.json format is unsupported."
        )
        self.get("Parent", "Session")
        self.default("Parent", "—")
        self.get("ProjectName", "ProjectName")
        self.default("ProjectName", "Imported Project")
        self.get("Model", "Model")
        self.default("Model", "Cloud")
        self.get("Engine", "Engine")
        self.default("Engine", "Cloud")
        for k in ("Goal", "Plan", "Paths", "Step"):
            self.get(k, k)
            self.require(k, r"\S", "Missing field in state.json — " + k + ".")
        for k, v in DEFAULTS.items():
            if k != "Step":
                self.get(k, k)
                self.default(k, v)
        with self.eq("Status", "WORKING"):
            with self.when(self.match("Engine", r"\A(?:Cloud|Cloud Pro|ChatGPT)\z")):
                self.let("Interrupted", "yes")
        with self.eq("Schema", "NoteCode5"):
            self.let("Status", "WORKING")
        self.put("Schema", SCHEMA)

    def each(self):
        self.let("N", "0")
        return self.group("repeat.each", WFInput=attachment("Files"))

    def file_body(self, initial=False):
        self.number_up("N")
        if initial:
            self.let("Name", "@{Repeat Item}")
        else:
            self.get("Name", "path@{N}")
        self.get("Body", "body@{N}")
        self.get("OK", "ok@{N}")

    def file_save(self, var, path, area="Project"):
        self.bind("Leaf", self.replace(path, "^.*/", ""))
        self.let("Source", "@{" + var + "}")
        self.checked_save("Source", "@{Leaf}", self.folder + "/" + area + "/@{" + path + "}")

    def prepare_files(self):
        # A new folder per run keeps prior sessions and external edits intact.
        self.let("Restorable", "0")
        with self.each():
            self.file_body(initial=True)
            self.put("path@{N}", "@{Name}")
            with self.eq("Mode", "sync"):
                self.as_text("Disk", self.file(self.root + "/@{ProjectName}/@{Parent}/Project/@{Name}"))
                with self.when(self.match("Disk", r"\S")):
                    with self.when("Disk", 5, "@{Body}"):
                        self.remember_prior("N", "Body")
                        self.let("Body", "@{Disk}")
                        self.put("body@{N}", "@{Body}")
                        self.put("api@{N}", "External edit. Review required.")
                self.let("Operation", "scan")
                self.let("FixSlot", "0")
                self.let("OK", "no")
            with self.eq("Mode", "edit"):
                self.let("OK", "no")
                self.let("Names", "@{Name}\n@{EditPath}")
                with self.when(self.match("Names", r"(?i)\A([^\n]+)\n\1\z")):
                    self.let("FixSlot", "@{N}")
                    self.let("Operation", "write")
                    self.let("Unapplied", "@{N}")
                    self.let("Restorable", "@{N}")
            with self.when(self.match("Body", r"\S")) as missing:
                self.file_save("Body", "Name")
                missing()
                self.let("OK", "no")
            with self.when("OK", 5, "yes"):
                self.put("ok@{N}", "no")
                self.let("Status", "WORKING")
        self.let("Total", "@{N}")

    def remember_prior(self, slot, var):
        with self.when(self.match(var, r"\S")):
            self.put("prior@{" + slot + "}", "@{" + var + "}")

    def checkpoint(self):
        for k in (*DEFAULTS, "Model", "Engine"):
            self.put(k, "@{" + k + "}")
        self.as_text("Snapshot", "State")
        self.require("Snapshot", r"(?s)\A\s*\{.+\}\s*\z", "Could not create a JSON snapshot.")
        self.checked_save("Snapshot", "state.json", self.folder + "/state.json")
        with self.when("Mode", 5, "export"):
            with self.eq("Publish", "yes"):
                with self.eq("Backup", "yes"):
                    with self.when(self.match("Active", MARKER)):
                        self.checked_save("Active", "Previous.json", self.root + "/Previous.json")
                self.checked_save("Snapshot", "Active.json", self.active)
                self.let("Active", "@{Snapshot}")
        with self.eq("Status", "WORKING"):
            self.let(
                "Progress",
                """# @{ProjectName} · Step @{Step}
Saved checkpoint · @{Engine}

If interrupted, choose Open from Files and select this folder’s state.json.
Choose Continue to select a model or Export ZIP to copy files without using a model.

## Planned files
@{Paths}

## Last step
@{Feedback}""",
            )
            self.checked_save("Progress", "REPORT.md", self.folder + "/REPORT.md")

    def scan(self):
        for k in ("Absent", "Pending", "Repair", "Done"):
            self.let(k, "0")
        self.let("Catalog", "Files")
        self.let("Sources", "Sources")
        with self.each():
            self.file_body()
            self.get("Contract", "api@{N}")
            self.let("Catalog", "@{Catalog}\n[@{N}] @{Name} — @{Contract}")
            self.let("Sources", "@{Sources}\n--- @{Name} ---\n@{Body}")
            with self.when(self.match("Body", r"\S"), 101):
                with self.eq("Absent", "0"):
                    self.let("Absent", "@{N}")
            with self.eq("OK", "yes") as other:
                self.number_up("Done")
                other()
                with self.eq("Pending", "0"):
                    self.let("Pending", "@{N}")
                with self.eq("FixSlot", "@{N}"):
                    self.let("Repair", "@{N}")
        self.let("Slot", "@{Pending}")
        self.let("Stage", "review")
        with self.when("Repair", 5, "0"):
            self.let("Slot", "@{Repair}")
            self.let("Stage", "write")
        with self.when("Absent", 5, "0"):
            self.let("Slot", "@{Absent}")
            self.let("Stage", "write")
        with self.eq("Slot", "0") as other:
            self.let("Stage", "integration")
            self.let("Target", "Project integration")
            other()
            self.get("Target", "path@{Slot}")
            self.get("Current", "body@{Slot}")
            self.require("Target", rf"\A{PATH}\z", "Invalid file name.")
        if self.variant == "main":
            self.let("Activity", "Reviewing")
            with self.eq("Stage", "write"):
                self.let("Activity", "Writing")
            self.add(
                "notification",
                WFNotificationActionTitle=token("@{ProjectName} · Step @{Step} · @{Engine}"),
                WFNotificationActionBody=token("@{Activity} · @{Target} · Reviewed @{Done}/@{Total}"),
                WFNotificationActionSound=False,
            )

    def stall(self, message):
        self.fallback()
        self.number_up("Stalls")
        self.let("Feedback", message)
        with self.eq("Stalls", "3"):
            self.let("Status", "PAUSED")
            self.let("Running", "no")
            self.let("Feedback", "Paused after three steps without progress. @{Feedback}")

    def write_file(self):
        self.get("Tries", "tries@{Slot}", "Attempts")
        self.default("Tries", "0")
        self.number_up("Tries")
        self.put("tries@{Slot}", "@{Tries}", "Attempts")
        with self.eq("Tries", "5") as other:
            self.let("Status", "PAUSED")
            self.let("Running", "no")
            self.let("Feedback", "Reached the revision limit for @{Target}. @{Feedback}")
            other()
            self.get("Prior", "prior@{Slot}")
            self.let("Context", "Use the catalog for dependencies.")
            with self.when(self.match("Sources", r"(?s)\A.{10001}"), 101):
                with self.when("Current", 101):
                    self.let("Context", "@{Sources}")
            self.dispatch("Write")
            self.let("Candidate", "@{Reply}")
            with self.when(self.match("Candidate", FENCE)):
                self.bind("Candidate", self.replace("Candidate", FENCE, "$1"))
            self.let("Invalid", "no")
            with self.when(self.match("Candidate", r"\S"), 101):
                self.let("Invalid", "Empty response.")
            with self.when(self.match("Candidate", REFUSAL)):
                self.let("Invalid", "No source returned by the service.")
            with self.when(self.match("Candidate", WRAPPER)):
                self.let("Invalid", "Incomplete Markdown wrapper.")
            with self.when(self.match("Target", r"(?i)\.html?\z")):
                with self.when(self.match("Candidate", r"(?is)\A\s*<!doctype\s+html[^>]*>\s*\z")):
                    self.let(
                        "Invalid", "A doctype alone is not a page. Include body, UI and resource links."
                    )
            with self.when("Current"):
                with self.eq("Candidate", "@{Current}"):
                    self.let("Invalid", "Duplicate.")
            # Question a rollback once. A repeated one may be the only good version.
            with self.when("Prior"):
                with self.when("Restorable", 5, "@{Slot}"):
                    with self.eq("Candidate", "@{Prior}"):
                        self.let("Invalid", "Rollback to previous code.")
                        self.let("Restorable", "@{Slot}")
            with self.eq("Invalid", "no") as bad:
                self.remember_prior("Slot", "Current")
                self.put("body@{Slot}", "@{Candidate}")
                self.put("ok@{Slot}", "no")
                self.short("Preview", "Candidate", 440)
                self.put("api@{Slot}", "Draft — @{Preview}")
                self.let("Stalls", "0")
                self.let("FixSlot", "0")
                self.let("Operation", "scan")
                self.let("Feedback", DEFAULTS["Feedback"])
                self.let("Written", "yes")
                for pending in ("any", "@{Slot}"):
                    with self.eq("Unapplied", pending):
                        self.let("Unapplied", "0")
                bad()
                self.short("PreviousFeedback", "Feedback", 650)
                self.stall("@{Invalid} Return a different, complete @{Target}. @{PreviousFeedback}")
                with self.eq("Invalid", "Duplicate."):
                    self.let("FixSlot", "0")
                    self.let("Operation", "scan")
                    self.let(
                        "Feedback",
                        "Recheck the source independently. The proposed change reproduced existing code. Previous claim: @{PreviousFeedback}",
                    )

    def review(self):
        with self.eq("Stage", "integration") as single:
            self.let("Coverage", "Static review of the source files.")
            self.let("Scope", "@{Sources}")
            with self.when(self.match("Sources", r"(?s)\A.{24001}")):
                self.let(
                    "Scope",
                    "Review only the verified contracts. Full sources exceed the context budget.",
                )
                self.let(
                    "Coverage", "Reviewed module summaries only. The full source exceeded the model’s context limit."
                )
            with self.eq("Engine", "On-Device") as remote:
                self.brief()
                self.short("Interfaces", "Catalog", 2800)
                self.short("Design", "Plan", 800)
                with self.when(self.match("Sources", r"(?s)\A.{1501}")):
                    self.let("Scope", "Use only verified interfaces for integration.")
                    self.let("Coverage", "On-device integration review used module summaries.")
                self.dispatch("Integrate", prompts.LOCAL_INTEGRATE)
                remote()
                self.dispatch("Integrate")
            self.fields(["status", "slot", "feedback", "report", "question"])
            single()
            self.bind(
                "Symbols",
                self.match(
                    "Current",
                    r"\b(?:function|class|def|func|struct|interface|enum|fn)\s+[a-zA-Z_$][a-zA-Z0-9_$]*",
                ),
            )
            self.let("Names", "Declarations found by text search: @{Symbols}")
            self.short("Names", "Names", 1200)
            with self.eq("Engine", "On-Device") as remote:
                self.local_review()
                remote()
                self.dispatch("Review")
                self.fields(["status", "feedback", "contract"])
            for name in ("Rslot", "Rreport", "Rquestion"):
                self.let(name, "")
        self.let("Decision", "invalid")
        with self.when(self.match("Rfeedback", r"\S")):
            with self.eq("Rstatus", "PASS"):
                with self.eq("Stage", "integration") as file_review:
                    with self.eq("Done", "@{Total}"):
                        with self.when(self.match("Rreport", r"\S")):
                            self.let("Decision", "complete")
                    file_review()
                    with self.when(self.match("Rcontract", r"\S")):
                        self.let("Decision", "approve")
            with self.eq("Rstatus", "FIX"):
                with self.eq("Stage", "integration") as file_review:
                    with self.when(self.match("Rslot", r"\A(?:[1-9]|1[0-2])\z")):
                        # Accept only indices observed in this manifest, even on restore.
                        with self.each():
                            self.number_up("N")
                            with self.eq("Rslot", "@{N}"):
                                self.let("Slot", "@{N}")
                                self.let("Decision", "fix")
                    file_review()
                    self.let("Decision", "fix")
        with self.eq("Rstatus", "BLOCKED"):
            with self.eq("Stage", "integration"):
                with self.when(self.match("Rquestion", r"\S.+[?？]\s*\z")):
                    with self.eq("LastQuestion", "@{Rquestion}"):
                        self.let("Decision", "ask")
        self.let("LastQuestion", "—")
        with self.eq("Rstatus", "BLOCKED"):
            self.let("LastQuestion", "@{Rquestion}")
        with self.eq("Decision", "complete"):
            self.let("Report", "@{Coverage}\n@{Rreport}")
            self.let("Feedback", "@{Rfeedback}")
            self.let("Status", "COMPLETE")
            self.let("Running", "no")
            with self.when("Unapplied", 5, "0"):
                # Say so once. Continue then accepts the project as it is.
                self.let("Status", "PAUSED")
                self.let("Feedback", UNAPPLIED)
                self.let("Unapplied", "0")
                self.let("Unchanged", "yes")
        with self.eq("Decision", "approve"):
            self.short("Contract", "Rcontract", 600)
            self.put("api@{Slot}", "Interface — @{Contract}")
            self.put("ok@{Slot}", "yes")
            self.let("Feedback", "File passed. Review the next item.")
            self.let("Stalls", "0")
        with self.eq("Decision", "fix"):
            self.put("ok@{Slot}", "no")
            self.let("Operation", "write")
            self.let("FixSlot", "@{Slot}")
            self.let("Feedback", "@{Rfeedback}")
            self.let("Stalls", "0")
        with self.eq("Decision", "ask"):
            self.let("Status", "PAUSED")
            self.let("Running", "no")
            self.let("Feedback", "More information needed. @{Rquestion}")
        with self.eq("Decision", "invalid"):
            self.stall(
                "Review again. Explain a PASS or propose a specific FIX. @{Rquestion}"
            )

    def local_review(self):
        # Feed one bounded slice at a time. Never replace a file with a slice.
        self.brief()
        self.short("Design", "Plan", 450)
        self.let("Remaining", "@{Current}")
        self.let("Rollup", "Start of file.")
        self.let("Rstatus", "PASS")
        with self.group("repeat.count", WFRepeatCount=6.0):
            with self.eq("Rstatus", "PASS"):
                with self.when(self.match("Remaining", r"\S")):
                    self.short("Chunk", "Remaining", 3200)
                    self.let("Tail", "")
                    with self.when(self.match("Remaining", r"(?s)\A.{3201}")):
                        self.bind("Tail", self.replace("Remaining", r"(?s)\A.{3200}", ""))
                    self.dispatch("Review", prompts.LOCAL_REVIEW)
                    self.fields(["status", "feedback", "contract"])
                    with self.eq("Rstatus", "PASS"):
                        with self.when(self.match("Rcontract", r"\S"), 101):
                            self.let("Rstatus", "invalid")
                        with self.when(self.match("Rfeedback", r"\S"), 101):
                            self.let("Rstatus", "invalid")
                        self.let("Memory", "@{Rollup}\n@{Rcontract}")
                        self.short("Rollup", "Memory", 650)
                        self.let("Remaining", "@{Tail}")
        with self.eq("Rstatus", "PASS"):
            with self.when(self.match("Remaining", r"\S")):
                self.let("ContextLimit", "yes")
                self.let("Rstatus", "invalid")
            self.let("Rcontract", "@{Rollup}")

    def run(self):
        self.let("Stalls", "0")
        self.let("LastQuestion", "—")
        self.let("Unchanged", "no")
        self.empty_dict("Attempts")
        with self.when("Running", 4, "yes"):
            with self.group("repeat.count", WFRepeatCount=attachment("Budget")):
                with self.eq("Running", "yes"):
                    self.number_up("Step")
                    self.scan()
                    self.let("BeforeStep", "@{Feedback}")
                    self.let("Written", "no")
                    with self.eq("Stage", "write") as review:
                        self.write_file()
                        review()
                        self.review()
                    with self.eq("ContextLimit", "yes"):
                        self.let("Feedback", "@{BeforeStep}")
                        self.let("Status", "PAUSED")
                        self.let("Running", "no")
                        self.let(
                            "Report",
                            "@{Target} exceeds the on-device context limit. Your files are saved. Choose Continue, then Cloud Pro.",
                        )
                    self.checkpoint()
                    with self.eq("Written", "yes"):
                        self.file_save("Candidate", "Target", "History/@{Step}")
                        self.file_save("Candidate", "Target")
            with self.eq("Running", "yes"):
                self.let("Status", "PAUSED")
                self.checkpoint()

    def report(self):
        self.let("Listing", "")
        self.let("Missing", "")
        self.let("Saved", "0")
        with self.each():
            self.file_body()
            with self.when(self.match("Body", r"\S")) as missing:
                self.number_up("Saved")
                self.let("Listing", "@{Listing}\n- @{Name} · reviewed — @{OK}")
                missing()
                self.let("Missing", "@{Missing}\n- @{Name}")
        self.default("Missing", "None")
        self.let(
            "Summary",
            """# @{ProjectName}
Iphone-VideCode · @{Model} · Last model — @{Engine}
@{Status} · Step @{Step} · Files @{Saved}/@{Total}
Session @{Session} · Previous session @{Parent}

## Task
@{Goal}

## Files
@{Listing}

## Missing files
@{Missing}

## Last step
@{Feedback}

## How to run and test
@{Report}

## Plan
@{Plan}

The shortcut never runs your code. COMPLETE means it passed static review.
To resume, choose Current Project → Continue or open this folder’s state.json.
""",
        )
        self.checked_save("Summary", "REPORT.md", self.folder + "/REPORT.md")
        self.let(
            "Next", "See REPORT.md for details. Choose Continue or Make Changes from the project menu."
        )
        self.let("Location", self.folder + "/Project")
        with self.eq("Status", "COMPLETE"):
            self.let("Next", "Static review passed. See REPORT.md for launch instructions and manual checks.")
        with self.eq("Mode", "export"):
            self.let("Next", "Snapshot saved. The current project is unchanged.")
            with self.when("Saved", 5, "0"):
                folder = self.file(self.folder + "/Project")
                self.bind(
                    "Archive",
                    self.output(
                        "makezip",
                        "Archive",
                        WFInput=attachment(folder),
                        WFArchiveFormat=".zip",
                        WFZIPName="Project",
                    ),
                )
                self.checked_save("Archive", "@{ProjectName}.zip", self.folder + "/@{ProjectName}.zip")
                self.let(
                    "Next",
                    "Saved @{ProjectName}.zip next to the Project folder. The current project is unchanged.",
                )
        with self.eq("Saved", "0"):
            self.let("Location", self.folder)
            self.let(
                "Next",
                "No source files yet. Open this folder’s state.json and choose Continue.",
            )
            with self.eq("Mode", "export"):
                self.let("Next", "No files to zip yet. Snapshot saved. The current project is unchanged.")
        with self.eq("Publish", "no"):
            self.let("Next", "To continue, choose Open from Files and select state.json.")
        with self.eq("ContextLimit", "yes"):
            self.let("Next", "@{Report}")
            with self.eq("Publish", "no"):
                self.let(
                    "Next",
                    "On-device context limit reached. Open this session’s state.json and choose Cloud Pro.",
                )
        with self.eq("Unchanged", "yes"):
            self.let("Next", UNAPPLIED)
        self.tell(
            "@{ProjectName} · @{Status} · Step @{Step} · Files @{Saved}/@{Total}\n"
            "Files → iCloud Drive → Shortcuts → @{Location}\n\n@{Next}"
        )

    def build(self):
        self.start()
        self.run()
        self.report()
        return self
