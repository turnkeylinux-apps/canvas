"""Exercise Canvas transfers on a disposable appliance using the v19 login."""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import is_zipfile

ORIGIN = "https://localhost"
FILE = "turnkey-attachment.txt"
DATA = b"Canvas attachment round trip\n"
QUIZ = "TurnKey transfer quiz"
QUESTION = "Which number is even?"


def local_url(url):
    # Never forward credentials or follow a remote upload/redirect target.
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "localhost":
        raise ValueError("Expected a local Canvas attachment URL")
    return url


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


class Canvas:
    def __init__(self, cookie, csrf):
        self.cookie = cookie
        self.csrf = csrf

    def request(self, url, *args, timeout=60):
        result = subprocess.run([
            "curl", "-q", "-kfsS", "--noproxy", "*", "--max-time", str(timeout), "-b", self.cookie,
            "-c", self.cookie, "-H", "Accept: application/json",
            *args, local_url(url)
        ], stdout=subprocess.PIPE)
        check(result.returncode == 0,
              f"{urlsplit(url).path} failed (curl status {result.returncode})")
        return result.stdout

    def upload(self, pre, source):
        args = []
        for key, value in pre["upload_params"].items():
            args.extend(["--form-string", f"{key}={value}"])
        redirect = self.request(pre["upload_url"], *args, "-F", f"file=@{source}",
                                "-o", "/dev/null", "-w", "%{redirect_url}").decode()
        if redirect:
            self.request(redirect)

    def download(self, url, destination):
        for _ in range(4):
            redirect = self.request(url, "-o", str(destination), "-w", "%{redirect_url}").decode()
            if not redirect:
                return
            url = redirect
        raise RuntimeError("Too many Canvas download redirects")

    def api(self, path, timeout=60, payload=None, **fields):
        args = []
        if payload is not None:
            args.extend(["-H", "X-CSRF-Token: " + self.csrf, "-H", "Content-Type: application/json",
                         "--data-binary", json.dumps(payload)])
        elif fields:
            args.extend(["-H", "X-CSRF-Token: " + self.csrf])
            for key, value in fields.items():
                args.extend(["--data-urlencode", f"{key}={value}"])
        return json.loads(self.request(ORIGIN + "/api/v1/" + path, *args, timeout=timeout))

    def wait(self, path, expected, limit=180):
        start = time.monotonic()
        state = None
        while True:
            remaining = limit - (time.monotonic() - start)
            check(remaining > 0, f"{path} stalled in {state} after {limit}s")
            result = self.api(path, timeout=min(remaining, 60))
            if state != result["workflow_state"]:
                state = result["workflow_state"]
                print(f"{path} {state} after {time.monotonic()-start:.1f}s", flush=True)
            if state == expected:
                return result
            check(state in ("created", "queued", "exporting", "pre_processing",
                            "pre_processed", "running", "importing"),
                  f"{path} unexpected state {state}")
            time.sleep(2)

    def seed(self, course):
        pre = self.api(course + "/files", name=FILE, size=len(DATA),
                       content_type="text/plain", parent_folder_path="/")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / FILE
            source.write_bytes(DATA)
            self.upload(pre, source)
        self.verify_file(course)
        quiz = self.api(course + "/quizzes", **{"quiz[title]": QUIZ,
                                                "quiz[quiz_type]": "assignment"})
        self.api(f"{course}/quizzes/{quiz['id']}/questions", payload={"question": {
            "question_text": QUESTION, "points_possible": 1,
            "question_type": "multiple_choice_question",
            "answers": [{"answer_text": "4", "answer_weight": 100},
                        {"answer_text": "3", "answer_weight": 0}],
        }})
        self.verify_quiz(course)

    def verify_file(self, course):
        files = self.api(course + "/files?search_term=" + FILE)
        found = [item for item in files if item["display_name"] == FILE]
        check(len(found) == 1, f"{course} missing or duplicate attachment")
        check(self.request(found[0]["url"]) == DATA, f"{course} attachment bytes changed")

    def verify_quiz(self, course):
        quizzes = self.api(course + "/quizzes")
        found = [q for q in quizzes if q["title"] == QUIZ]
        check(len(found) == 1, f"{course} missing or duplicate quiz")
        questions = self.api(f"{course}/quizzes/{found[0]['id']}/questions")
        check(len(questions) == 1 and QUESTION in questions[0]["question_text"],
              f"{course} quiz question changed")
        answers = questions[0]["answers"]
        check({a["text"]: a["weight"] for a in answers} == {"4": 100, "3": 0},
              f"{course} quiz grading changed")

    def transfer(self, course, kind, importer):
        exports = course + "/content_exports"
        job = self.api(exports, export_type=kind)
        exported = self.wait(f"{exports}/{job['id']}", "exported")
        destination = self.api("accounts/1/courses", **{
            "course[name]": "TurnKey import " + kind, "course[course_code]": "TKL-" + kind})
        target = f"courses/{destination['id']}"
        check(target != course, "Expected an empty destination course")
        migrations = target + "/content_migrations"
        settings = {}
        if importer == "zip_file_importer":
            folder = self.api(target + "/folders/root")
            settings["settings[folder_id]"] = folder["id"]
        extension = "imscc" if kind == "common_cartridge" else "zip"
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / f"{kind}.{extension}"
            self.download(exported["attachment"]["url"], package)
            check(is_zipfile(package), f"{exports}/{job['id']} did not return a ZIP archive")
            migration = self.api(migrations, migration_type=importer, selective_import="false",
                                 **{"pre_attachment[name]": package.name,
                                    "pre_attachment[size]": package.stat().st_size, **settings})
            self.upload(migration["pre_attachment"], package)
        result = self.wait(f"{migrations}/{migration['id']}", "completed")
        check(result.get("migration_issues_count", 0) == 0, f"{migrations} reported issues")
        return target

    def run(self, course, page):
        self.seed(course)
        target = self.transfer(course, "common_cartridge", "canvas_cartridge_importer")
        check("Stateful Canvas v19 content round trip" in self.api(target + "/pages/" + page)["body"],
              "Imported page content changed")
        self.verify_file(target)
        self.verify_quiz(target)
        self.verify_file(self.transfer(course, "zip", "zip_file_importer"))
        self.verify_quiz(self.transfer(course, "qti", "qti_converter"))


if __name__ == "__main__":
    Canvas(sys.argv[1], sys.stdin.readline().strip()).run("courses/" + sys.argv[2], sys.argv[3])
