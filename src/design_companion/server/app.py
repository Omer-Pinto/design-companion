"""The real server: every address of contract.py answers from the design's folder and the round engine.

Stateless: the browser names the project folder on every call. The only thing kept in memory is the live line
of a running round (and which rounds this server started). A round runs in a background thread; its truth is the state file.
"""
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as AnyHTTPException

from design_companion import rounds
from design_companion.store import STEPS, Design, StoreError, list_designs, results

from .contract import (DesignList, DesignState, DesignSummary, LiveStatus, Log, ModeChoice, NewDesign, ProjectInfo,
                       Restore, Round, Step, StepResult, StepState, Stream)
from .skeleton import _check_contract, browse

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
HELP = ROOT / "docs" / "mocks" / "card-explained.html"


# what reading a round and building its page can raise when the round's file is broken or of an unknown shape
UNREADABLE = (StoreError, KeyError, ValueError, TypeError, AttributeError, OSError)


def why(e: Exception) -> str:
    return f"the round has no {e}" if isinstance(e, KeyError) else str(e) or type(e).__name__


def create_app(**run_kw) -> FastAPI:
    """`run_kw` (plugin, model, call) goes to the round engine, for rounds and for recovery; the defaults are the engine's."""
    app = FastAPI(title="Design Companion")
    live: dict[Path, str | None] = {}  # design folder -> live line, for every round this server runs
    recovered: set[Path] = set()
    lock = threading.Lock()

    @app.exception_handler(AnyHTTPException)  # also Starlette's own 404 and 405
    async def refusal(_: Request, e: AnyHTTPException):
        return JSONResponse({"error": e.detail}, status_code=e.status_code)

    @app.exception_handler(RequestValidationError)
    async def bad_call(_: Request, e: RequestValidationError):
        faults = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return JSONResponse({"error": faults}, status_code=422)

    @app.exception_handler(StoreError)
    async def not_there(_: Request, e: StoreError):
        return JSONResponse({"error": str(e)}, status_code=404)

    @app.exception_handler(rounds.RoundError)
    async def not_now(_: Request, e: rounds.RoundError):
        return JSONResponse({"error": str(e)}, status_code=409)

    def recover_once(project: Path) -> None:
        """F17: recover blocks while it waits or reruns, so it runs in a thread, once per folder per server life.
        Meanwhile the state file says running, and that is what the status link answers."""
        with lock:
            if project in recovered:
                return
            recovered.add(project)

        def work() -> None:
            try:
                rounds.recover(project, **run_kw)
            except Exception as e:  # a daemon thread would die unseen
                print(f"recovery of {project} failed: {e!r}", flush=True)

        threading.Thread(target=work, daemon=True).start()

    def folder(project: str) -> Path:
        """A far machine may name any absolute path that is a folder on this machine (one trusted owner, F13)."""
        p = Path(project)
        if not p.is_absolute():
            raise HTTPException(400, "Type the folder's full path, starting with /.")
        p = p.resolve()  # one key per real folder, so /a/../b and /b recover once
        if not p.exists():
            raise HTTPException(404, "That folder does not exist.")
        if not p.is_dir():
            raise HTTPException(400, "That is a file, not a folder.")
        recover_once(p)
        return p

    def design_of(design: str, project: Path = Depends(folder)) -> Design:
        return Design(project, design)

    def project_of(d: Design) -> Path:
        return d.dir.parents[1]

    def is_running(d: Design) -> bool:
        return d.dir in live or any(s["status"] == "running" for s in d.state()["steps"].values())

    def not_running(d: Design) -> None:
        if is_running(d):
            raise HTTPException(409, "A round is running. Stop it first, or wait for it.")

    def at_step(d: Design, step: str) -> None:
        if d.state()["step"] != step:
            raise HTTPException(409, "The design is on another step now. Reload the page.")

    def latest(d: Design, step: str) -> int:
        return max(rounds.step_rounds(d, step), default=0)

    def good(d: Design, step: str) -> int:
        """The round the pages work on: after a failed round the newest file is not it."""
        return rounds.last_good(d, step) or 0

    def reattach(session: str | None) -> str | None:
        return f"claude --resume {session}" if session else None

    def state_of(d: Design) -> DesignState:
        s = d.state()
        steps = {}
        for step in STEPS:
            st = s["steps"][step]
            steps[step] = StepState(
                status="accepted" if st.get("accepted") else "open" if s["step"] == step else "not_started",
                rounds=rounds.step_rounds(d, step), session_id=st["session_id"],
                reattach_command=reattach(st["session_id"]),
                has_result=bool(st.get("accepted")) and step != "zones" and results.page_path(d, step).is_file())
        return DesignState(id=d.dir.name, title=s["title"], feature=d.idea, mode=s["mode"], step=s["step"], steps=steps)

    def status_of(d: Design) -> LiveStatus:
        s = d.state()
        st = s["steps"].get(s["step"])  # none when the design is at mode or done
        running = d.dir in live or bool(st) and st["status"] == "running"
        return LiveStatus(
            state="running" if running else st["status"] if st else "idle", step=s["step"],
            latest_round={step: latest(d, step) for step in STEPS},
            started_at=st["started_at"] if running else None,
            session_id=st["session_id"] if st else None, reattach_command=reattach(st["session_id"]) if st else None,
            live_line=live.get(d.dir) if running else None,
            faults=st["faults"] if st and st["status"] == "failed" else [])

    def round_of(d: Design, step: str, n: int) -> Round:
        if n not in rounds.step_rounds(d, step):
            raise HTTPException(404, f"There is no round {n} in this step.")
        faults, content = d.read_faults(step, n), d.read_round(step, n)
        return Round(step=step, round=n, failed=bool(faults), faults=faults, content=content,
                     answers_comment=not faults and not content.get("restored_from") and answers_comment(d, step, n))

    def answers_comment(d: Design, step: str, n: int) -> bool:
        """The review round n was made from (the one of the last good round before it) carried a general comment."""
        good = [k for k in rounds.step_rounds(d, step) if k < n and not d.read_faults(step, k)]
        try:
            review = d.read_review(step, good[-1])
        except (IndexError, OSError, ValueError):  # the first round, or a round nothing was sent on (brought back)
            return False
        return isinstance(review, dict) and bool(str(review.get("comment") or "").strip())

    @app.get("/api/project")
    def open_project(path: str) -> ProjectInfo:
        p = Path(path)
        ok = p.is_absolute() and p.resolve().is_dir()
        if ok:
            recover_once(p.resolve())
        return ProjectInfo(path=path, exists=ok)

    @app.get("/api/designs")
    def list_all(project: Path = Depends(folder)) -> DesignList:
        found = [Design(project, i) for i in list_designs(project)]
        return DesignList(designs=[DesignSummary(id=d.dir.name, title=d.state()["title"], step=d.state()["step"], running=is_running(d))
                                   for d in found])

    app.get("/api/browse")(browse)

    @app.post("/api/designs")
    def create_design(new: NewDesign, project: Path = Depends(folder)) -> DesignState:
        design_id = "-".join(new.name.lower().split())
        if design_id in list_designs(project):
            raise HTTPException(409, "A design with this name already exists. Give it another name.")
        try:
            return state_of(Design.create(project, design_id, new.name, new.feature))
        except StoreError as e:
            raise HTTPException(422, "This name cannot be used. Use letters, digits and spaces, and start with a letter or a digit.") from None

    @app.delete("/api/designs/{design}")
    def delete_design(d: Design = Depends(design_of), project: Path = Depends(folder)) -> DesignList:
        with lock:  # with Run Round's claim: a round cannot start on a folder that is being removed
            if is_running(d):
                raise HTTPException(409, "A round is running. Stop it first.")
            d.delete()
        return list_all(project)

    @app.get("/api/designs/{design}/state")
    def get_state(d: Design = Depends(design_of)) -> DesignState:
        return state_of(d)

    @app.put("/api/designs/{design}/mode")
    def put_mode(choice: ModeChoice, d: Design = Depends(design_of)) -> DesignState:
        not_running(d)
        d.update_state(mode=choice.mode, **({"step": "zones"} if d.state()["step"] == "mode" else {}))
        return state_of(d)

    @app.get("/api/designs/{design}/status")
    def get_status(d: Design = Depends(design_of)) -> LiveStatus:
        return status_of(d)

    @app.get("/api/designs/{design}/log")
    def get_log(d: Design = Depends(design_of)) -> Log:
        return Log(lines=d.read_log())

    @app.get("/api/designs/{design}/stream")
    def get_stream(after: int = 0, d: Design = Depends(design_of)) -> Stream:
        return Stream(**d.read_stream(after))

    @app.get("/api/designs/{design}/steps/{step}/rounds/{n}")
    def get_round(step: Step, n: int, d: Design = Depends(design_of)) -> Round:
        return round_of(d, step, n)

    @app.post("/api/designs/{design}/steps/{step}/rounds/{n}/restore")
    def restore(step: Step, n: int, body: Restore, d: Design = Depends(design_of)) -> Round:
        not_running(d)
        at_step(d, step)
        round_of(d, step, n)  # 404 if it is not a round of this session
        return round_of(d, step, d.restore(step, n, body.note))

    @app.get("/api/designs/{design}/steps/{step}/changes")
    def get_changes(step: Step, d: Design = Depends(design_of)) -> dict:
        saved = d.read_changes(step)
        if saved:
            return saved
        if step == "tasks":
            return {"layout": "waves", "comment": ""}
        return {"map_id": d.dir.name, "round": good(d, step), "sent_by": "human",
                "settings": {}, "restored_from": None, "zones": [], "decisions": []}

    @app.put("/api/designs/{design}/steps/{step}/changes")
    def put_changes(step: Step, changes: dict = Body(...), d: Design = Depends(design_of)) -> dict:
        not_running(d)
        at_step(d, step)
        if d.state()["steps"][step]["status"] == "failed":  # the pages allow only Run Round here
            raise HTTPException(409, "The last round failed. Press Run first.")
        # a stale tab must not write old marks onto a newer round (last writer wins otherwise)
        if step != "tasks" and changes.get("round") != good(d, step):
            raise HTTPException(409, "A newer round has arrived. Reload the page, then make the change again.")
        d.save_changes(step, changes)
        return changes

    @app.post("/api/designs/{design}/steps/{step}/run")
    def run(step: Step, d: Design = Depends(design_of)) -> LiveStatus:
        project = project_of(d)
        with lock:  # check and claim in one hold: two clicks cannot both start a round
            not_running(d)
            at_step(d, step)
            rounds.limits_ready()  # said to the human now, not lost in the thread
            live[d.dir] = None

        def work() -> None:
            try:
                rounds.run_round(project, d.dir.name, step, on_line=lambda line: live.__setitem__(d.dir, line), **run_kw)
            finally:
                live.pop(d.dir, None)

        threading.Thread(target=work, daemon=True).start()
        return status_of(d)

    @app.post("/api/designs/{design}/steps/{step}/stop")
    def stop(step: Step, d: Design = Depends(design_of)) -> LiveStatus:
        at_step(d, step)
        rounds.stop_round(project_of(d), d.dir.name, step)
        return status_of(d)

    @app.post("/api/designs/{design}/steps/{step}/accept")
    def accept(step: Step, d: Design = Depends(design_of)) -> DesignState:
        # the page first, so a page that cannot be built leaves the step open; a wrong step or a running round
        # skips it, and the engine refuses with its usual words
        if step != "zones" and d.state()["step"] == step and not is_running(d):
            # everything that can fail is built and written before the step is closed: a round that cannot be read
            # (a broken file, a field of the wrong kind) leaves the step open with a plain reason, never half closed
            try:
                results.write_result(d, step)  # the tasks step: the plan's files, then its two pages; all or nothing
            except UNREADABLE as e:
                raise HTTPException(409, f"The step was not accepted: its result page could not be written ({why(e)}).") from None
        rounds.accept(project_of(d), d.dir.name, step)
        return state_of(d)

    @app.post("/api/designs/{design}/steps/{step}/reopen")
    def reopen(step: Step, d: Design = Depends(design_of)) -> DesignState:
        not_running(d)
        rounds.reopen(project_of(d), d.dir.name, step)
        return state_of(d)

    @app.get("/api/designs/{design}/steps/{step}/result")
    def result(step: Step, project: Path = Depends(folder), d: Design = Depends(design_of)) -> StepResult:
        ready = step != "zones" and state_of(d).steps[step].has_result
        return StepResult(step=step, url=f"/result-pages/{d.dir.name}/{step}.html?project={quote(str(project), safe='')}" if ready else None)

    def plan_page(d: Design, page: str, round: str | None):
        """One of the plan's two pages ("tasks": the task breakdown, "progress")."""
        if round == "latest":  # the plan as it stands, to read before Accept
            try:
                return HTMLResponse(results.plan_page(d, page))
            except UNREADABLE as e:  # a round that cannot be read: say so plainly
                raise HTTPException(409, f"The plan cannot be shown: {why(e)}.") from None
        if not results.page_path(d, "tasks").is_file():
            raise HTTPException(404, "This step has no result page yet.")
        try:  # the accepted plan, with the status and the ledger as the design's files hold them at this very load
            return HTMLResponse(results.plan_page(d, page, live=True))
        except UNREADABLE as e:  # the saved file if that fails
            if not results.page_path(d, page).is_file():
                raise HTTPException(409, f"The plan cannot be shown: {why(e)}.") from None
            return FileResponse(results.page_path(d, page))

    @app.get("/result-pages/{design}/progress.html")  # before the address below, which would take "progress" for a step
    def progress_page(round: str | None = None, d: Design = Depends(design_of)):
        return plan_page(d, "progress", round)

    @app.get("/result-pages/{design}/{step}.html")
    def result_page(step: Step, round: str | None = None, d: Design = Depends(design_of)):
        if step == "tasks":
            return plan_page(d, "tasks", round)
        if step == "zones" or not results.page_path(d, step).is_file():
            raise HTTPException(404, "This step has no result page yet.")
        return FileResponse(results.page_path(d, step))

    @app.get("/help")
    def help_page():
        return FileResponse(HELP)

    @app.get("/")
    def home():
        return RedirectResponse("/map/")

    for name in ("map", "app", "results"):
        app.mount(f"/{name}", Fresh(directory=WEB / name, html=True), name=name)
    return app


class Fresh(StaticFiles):
    """The site's own pages, never from the browser's old copy: it asks every time, and gets the file only when it changed."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app = create_app()
_check_contract(app)
