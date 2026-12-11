"""Phase 8 mobile API, authentication, security, and integration tests."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from mcai.config import MobileSettings, Settings, load_settings
from mcai.errors import ConfigError, MobileError
from mcai.improve.models import ExperimentRecord, FileChange, ImprovementProposal
from mcai.improve.repository import ImprovementRepository
from mcai.mobile.auth import SESSION_COOKIE, AuthManager
from mcai.mobile.errors import ConflictError
from mcai.mobile.models import TaskOutcome, TaskSubmission
from mcai.mobile.security import RateLimiter, RequestSecurity
from mcai.mobile.server import MobileServer
from mcai.mobile.service import MobileService
from mcai.mobile.store import MobileStore
from mcai.mobile.tasks import TaskManager
from mcai.runtime.models import RuntimeRun, ScreenshotRecord

from improve_helpers import copy_project, make_report

TOKEN = "test-mobile-token-1234567890"
FIXTURES = Path(__file__).parent / "fixtures"


@dataclass
class ApiResponse:
    status: int
    body: object
    headers: dict[str, str]
    raw: bytes


class Client:
    def __init__(self, server: MobileServer) -> None:
        self.server = server
        self.host = f"127.0.0.1:{server.port}"
        self.origin = f"http://127.0.0.1:{server.port}"

    def request(
        self,
        method: str,
        path: str,
        *,
        body: object = None,
        cookie: str | None = None,
        csrf: str | None = None,
        origin: str | None = "",
        host: str | None = None,
        content_type: str = "application/json",
    ) -> ApiResponse:
        import http.client

        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        headers = {"Host": host or self.host}
        if origin is not None:
            headers["Origin"] = self.origin if origin == "" else origin
        if cookie:
            headers["Cookie"] = cookie
        if csrf:
            headers["X-CSRF-Token"] = csrf
        payload = None
        if method == "POST":
            payload = json.dumps(body if body is not None else {}).encode("utf-8")
            headers["Content-Type"] = content_type
            headers["Content-Length"] = str(len(payload))
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        parsed: object = raw
        if response_headers.get("content-type", "").startswith("application/json"):
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = {}
        connection.close()
        return ApiResponse(response.status, parsed, response_headers, raw)

    def get(self, path: str, **kwargs) -> ApiResponse:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, body: object = None, **kwargs) -> ApiResponse:
        return self.request("POST", path, body=body, **kwargs)


def mobile_settings(project: Path, *, runtime_root: Path | None = None, **kwargs) -> Settings:
    settings = Settings(
        mobile=MobileSettings(
            project_root=project,
            state_root=".mcai/mobile",
            **kwargs,
        )
    )
    if runtime_root is not None:
        settings = replace(
            settings,
            runtime=replace(settings.runtime, runtime_root=runtime_root),
        )
    return settings


def mobile_env() -> dict[str, str]:
    return {
        "MCAI_MOBILE_TOKEN": TOKEN,
        "PATH": "/usr/bin:/bin",
        "HOME": "/tmp",
    }


def start_server(project: Path, *, runtime_root: Path | None = None, **kwargs):
    settings = mobile_settings(project, runtime_root=runtime_root, **kwargs)
    service = MobileService(settings, env=mobile_env())
    server = MobileServer(settings, service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return settings, service, server, thread, Client(server)


def stop_server(server: MobileServer, thread: threading.Thread) -> None:
    server.shutdown()
    server.close()
    thread.join(timeout=3)


def login(client: Client) -> tuple[str, str]:
    response = client.post("/api/auth/login", {"token": TOKEN})
    assert response.status == 200, response.body
    assert isinstance(response.body, dict)
    cookie = response.headers["set-cookie"].split(";", 1)[0]
    return cookie, response.body["csrf_token"]


@pytest.fixture
def live_server(tmp_path):
    project = copy_project(tmp_path)
    settings, service, server, thread, client = start_server(
        project, runtime_root=tmp_path / "runtime"
    )
    try:
        yield project, settings, service, server, client
    finally:
        stop_server(server, thread)


def test_mobile_config_defaults_and_env_override(tmp_path):
    settings = load_settings(env={})
    assert settings.mobile.host == "127.0.0.1"
    assert settings.mobile.port == 8765
    assert settings.mobile.allow_lan is False
    assert settings.mobile.auth_token_env == "MCAI_MOBILE_TOKEN"

    path = tmp_path / "mcai.toml"
    path.write_text(
        "[mobile]\nhost = \"127.0.0.1\"\nport = 9000\nallow_lan = false\n",
        encoding="utf-8",
    )
    loaded = load_settings(
        path,
        env={
            "MCAI_MOBILE_PORT": "9001",
            "MCAI_MOBILE_TASK_TIMEOUT": "12.5",
            "MCAI_MOBILE_ALLOWED_ORIGINS": "http://127.0.0.1:9001",
        },
    )
    assert loaded.mobile.port == 9001
    assert loaded.mobile.task_timeout_seconds == 12.5
    assert loaded.mobile.allowed_origins == ("http://127.0.0.1:9001",)


def test_mobile_config_rejects_public_bind_without_lan():
    with pytest.raises(ConfigError):
        MobileSettings(host="0.0.0.0", allow_lan=False)
    with pytest.raises(ConfigError):
        MobileSettings(host="0.0.0.0", allow_lan=True)
    allowed = MobileSettings(
        host="0.0.0.0",
        allow_lan=True,
        allowed_origins=("http://192.168.1.10:8765",),
    )
    assert allowed.allow_lan is True


def test_auth_login_expiry_and_logout():
    now = [100.0]
    settings = MobileSettings(session_ttl_seconds=10)
    auth = AuthManager(settings, env={"MCAI_MOBILE_TOKEN": TOKEN}, clock=lambda: now[0])
    assert auth.login("wrong") is None
    session = auth.login(TOKEN)
    assert session is not None
    cookie = auth.session_cookie(session).split(";", 1)[0]
    assert auth.authenticate(cookie) is not None
    assert auth.validate_csrf(session, session.csrf_token) is True
    assert auth.validate_csrf(session, "wrong") is False
    now[0] = 110.0
    assert auth.authenticate(cookie) is None
    second = auth.login(TOKEN)
    assert second is not None
    auth.logout(second)
    assert auth.authenticate(auth.session_cookie(second).split(";", 1)[0]) is None


def test_auth_requires_configured_token():
    with pytest.raises(MobileError):
        AuthManager(MobileSettings(), env={})
    with pytest.raises(MobileError):
        AuthManager(MobileSettings(), env={"MCAI_MOBILE_TOKEN": "short"})


def test_security_origins_hosts_and_rate_limit():
    settings = MobileSettings(
        allowed_origins=("https://phone.example",),
        rate_limit_per_minute=2,
        login_rate_limit_per_minute=1,
    )
    security = RequestSecurity(settings, port=8765)
    assert security.host_allowed("127.0.0.1:8765")
    assert security.host_allowed("phone.example")
    assert not security.host_allowed("evil.example")
    assert security.origin_allowed("https://phone.example")
    assert not security.origin_allowed("https://evil.example")
    assert not security.origin_allowed(None)
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert limiter.check("a").allowed is True
    assert limiter.check("a").allowed is True
    blocked = limiter.check("a")
    assert blocked.allowed is False
    assert blocked.retry_after >= 1
    now[0] = 61.0
    assert limiter.check("a").allowed is True


def test_server_health_auth_and_static_security_headers(live_server):
    _project, _settings, _service, _server, client = live_server
    health = client.get("/api/health", origin=None)
    assert health.status == 200
    assert health.body["status"] == "ok"
    assert client.get("/api/dashboard").status == 401
    assert client.post("/api/auth/login", {"token": "wrong"}).status == 401
    index = client.get("/", origin=None)
    assert index.status == 200
    assert b"Minecraft AI Engineer" in index.raw
    assert "content-security-policy" in index.headers
    assert "frame-ancestors 'none'" in index.headers["content-security-policy"]


def test_server_login_cookie_csrf_and_logout(live_server):
    _project, _settings, _service, _server, client = live_server
    cookie, csrf = login(client)
    assert SESSION_COOKIE in cookie
    response = client.post("/api/auth/login", {"token": TOKEN})
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=Strict" in response.headers["set-cookie"]
    session = client.get("/api/auth/session", cookie=cookie)
    assert session.status == 200
    assert session.body["csrf_token"] == csrf
    dashboard = client.get("/api/dashboard", cookie=cookie)
    assert dashboard.status == 200
    assert dashboard.body["project"]["name"]
    logout = client.post("/api/auth/logout", {}, cookie=cookie, csrf=csrf)
    assert logout.status == 200
    assert client.get("/api/dashboard", cookie=cookie).status == 401


def test_server_rejects_bad_host_origin_content_type_and_csrf(live_server):
    _project, _settings, _service, _server, client = live_server
    assert client.get("/api/health", host="evil.example", origin=None).status == 403
    assert client.post(
        "/api/auth/login", {"token": TOKEN}, origin="https://evil.example"
    ).status == 403
    assert client.post(
        "/api/auth/login", {"token": TOKEN}, origin=None
    ).status == 403
    assert client.post(
        "/api/auth/login", {"token": TOKEN}, content_type="text/plain"
    ).status == 415
    cookie, _csrf = login(client)
    response = client.post("/api/tasks", {"kind": "inspect"}, cookie=cookie)
    assert response.status == 403
    assert response.body["error"]["code"] == "csrf_failed"


def test_server_request_size_limit(tmp_path):
    project = copy_project(tmp_path)
    settings, service, server, thread, client = start_server(
        project, runtime_root=tmp_path / "runtime", request_body_limit=64
    )
    try:
        response = client.post(
            "/api/auth/login",
            {"token": TOKEN, "padding": "x" * 200},
        )
        assert response.status == 413
    finally:
        stop_server(server, thread)


def test_task_validation_and_queue_monitor(live_server):
    _project, _settings, _service, _server, client = live_server
    cookie, csrf = login(client)
    for body in (
        {"kind": "improve", "goal": ""},
        {"kind": "build", "goal": "build"},
        {"kind": "unknown", "goal": "x"},
        {"kind": "inspect", "goal": "x", "approve": True},
    ):
        response = client.post("/api/tasks", body, cookie=cookie, csrf=csrf)
        assert response.status == 400, (body, response.body)
    submitted = client.post(
        "/api/tasks", {"kind": "inspect", "goal": "inspect"}, cookie=cookie, csrf=csrf
    )
    assert submitted.status == 202
    task_id = submitted.body["task"]["task_id"]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        task = client.get(f"/api/tasks/{task_id}", cookie=cookie)
        if task.body["task"]["status"] not in {"queued", "running"}:
            break
        time.sleep(0.05)
    assert task.body["task"]["status"] == "completed"
    assert task.body["task"]["result"]["project"]["name"]
    listing = client.get("/api/tasks?limit=5", cookie=cookie)
    assert listing.status == 200
    assert any(item["task_id"] == task_id for item in listing.body["tasks"])


def test_task_manager_queue_is_bounded():
    release = threading.Event()
    started = threading.Event()

    def execute(task):
        started.set()
        release.wait(2)
        return TaskOutcome(status="completed")

    manager = TaskManager(execute, max_queued_tasks=1)
    first = manager.submit(TaskSubmission(kind="inspect", goal="one"))
    assert started.wait(2)
    second = manager.submit(TaskSubmission(kind="inspect", goal="two"))
    with pytest.raises(ConflictError):
        manager.submit(TaskSubmission(kind="inspect", goal="three"))
    release.set()
    assert manager.wait_for(first.task_id, timeout=3).status == "completed"
    assert manager.wait_for(second.task_id, timeout=3).status == "completed"
    manager.close()


def test_proposal_list_detail_and_explicit_approval(live_server):
    project, _settings, service, _server, client = live_server
    repository: ImprovementRepository = service.repository
    change = FileChange(
        path="src/main/java/com/example/forge/worldgen/ExampleTreeFeature.java",
        content="class ExampleTreeFeature {}\n",
        diff="--- a/example.java\n+++ b/example.java\n@@ -1 +1 @@\n-old\n+new\n",
        changed=True,
        rationale="Test proposal.",
    )
    proposal = ImprovementProposal(
        proposal_id="proposal-mobile-1",
        plan_id="plan-mobile-1",
        created_at="2026-12-11T00:00:00Z",
        summary="Improve tree placement",
        changes=(change,),
        reviewed=True,
    )
    repository.save_proposal(proposal)

    cookie, csrf = login(client)
    listing = client.get("/api/proposals", cookie=cookie)
    assert listing.status == 200
    assert listing.body["proposals"][0]["proposal_id"] == proposal.proposal_id
    detail = client.get(f"/api/proposals/{proposal.proposal_id}", cookie=cookie)
    assert detail.status == 200
    assert detail.body["proposal"]["changes"][0]["diff"].startswith("---")

    class FakeImprovement:
        def __init__(self):
            self.calls = []

        def apply(self, proposal, approve=True):
            self.calls.append((proposal.proposal_id, approve))
            experiment = ExperimentRecord(
                experiment_id="experiment-mobile-1",
                created_at="2026-12-11T00:00:00Z",
                updated_at="2026-12-11T00:00:01Z",
                goal="Improve tree placement",
                project_name="project",
                project_root=str(project),
                loader="forge",
                minecraft_version="1.20.1",
                loader_version="47.2.0",
                proposal_id=proposal.proposal_id,
                status="applied",
                files_changed=(change.path,),
                outcome="applied",
            )
            return proposal, (), experiment

    fake = FakeImprovement()
    service.improvement = fake  # type: ignore[assignment]
    approved = client.post(
        f"/api/proposals/{proposal.proposal_id}/approve",
        {"approve": True, "note": "reviewed on phone"},
        cookie=cookie,
        csrf=csrf,
    )
    assert approved.status == 200, approved.body
    assert approved.body["decision"]["decision"] == "approved"
    assert fake.calls == [(proposal.proposal_id, True)]
    decision_file = project / ".mcai/mobile/decisions.json"
    assert decision_file.is_file()
    assert proposal.proposal_id in decision_file.read_text(encoding="utf-8")
    again = client.post(
        f"/api/proposals/{proposal.proposal_id}/approve",
        {"approve": True},
        cookie=cookie,
        csrf=csrf,
    )
    assert again.status == 409


def test_proposal_review_required_and_rejection(live_server):
    _project, _settings, service, _server, client = live_server
    proposal = ImprovementProposal(
        proposal_id="proposal-mobile-unreviewed",
        plan_id="plan-mobile-1",
        created_at="2026-12-11T00:00:00Z",
        summary="Unreviewed proposal",
        reviewed=False,
    )
    service.repository.save_proposal(proposal)
    cookie, csrf = login(client)
    response = client.post(
        f"/api/proposals/{proposal.proposal_id}/approve",
        {"approve": True},
        cookie=cookie,
        csrf=csrf,
    )
    assert response.status == 409
    rejected = client.post(
        f"/api/proposals/{proposal.proposal_id}/reject",
        {"note": "not useful"},
        cookie=cookie,
        csrf=csrf,
    )
    assert rejected.status == 200
    assert rejected.body["decision"]["decision"] == "rejected"


def _write_runtime_evidence(service: MobileService, project: Path, runtime_root: Path):
    run_id = "run-mobile-1"
    run_dir = runtime_root / "runs" / run_id
    snapshot = run_dir / "project"
    screenshots = snapshot / "screenshots"
    screenshots.mkdir(parents=True)
    (run_dir / "logs").mkdir()
    (run_dir / "logs" / "latest.log").write_text(
        "[12:00:00] [Render thread/INFO]: Minecraft started\n",
        encoding="utf-8",
    )
    image = FIXTURES / "vision" / "sample.png"
    (screenshots / "shot.png").write_bytes(image.read_bytes())
    run = RuntimeRun(
        run_id=run_id,
        project_name=service.project.name,
        project_root=str(project),
        loader="forge",
        minecraft_version="1.20.1",
        loader_version="47.2.0",
        side="client",
        world_name="testworld",
        seed="12345",
        image="test-image",
        engine="docker",
        container_name="mcai-test",
        runtime_dir=str(run_dir),
        project_snapshot="project",
        command=("docker", "run"),
        state="running",
        created_at="2026-12-11T00:00:00Z",
        updated_at="2026-12-11T00:00:01Z",
        backend="container",
        launched_at="2026-12-11T00:00:00Z",
        screenshots=(
            ScreenshotRecord(
                path="screenshots/shot.png",
                captured_at="2026-12-11T00:00:02Z",
                source="minecraft_f2",
                width=64,
                height=48,
                size_bytes=(screenshots / "shot.png").stat().st_size,
            ),
        ),
    )
    (run_dir / "run.json").write_text(
        json.dumps(run.to_dict(), indent=2), encoding="utf-8"
    )
    return run


def test_screenshot_gallery_and_access_confinement(live_server, tmp_path):
    project, _settings, service, _server, client = live_server
    _write_runtime_evidence(service, project, tmp_path / "runtime")
    cookie, _csrf = login(client)
    listing = client.get("/api/screenshots", cookie=cookie)
    assert listing.status == 200
    assert len(listing.body["screenshots"]) == 1
    shot = listing.body["screenshots"][0]
    assert shot["run_id"] == "run-mobile-1"
    assert shot["width"] == 64
    detail = client.get(f"/api/screenshots/{shot['screenshot_id']}", cookie=cookie)
    assert detail.status == 200
    assert detail.body["screenshot"]["screenshot_id"] == shot["screenshot_id"]
    encoded = client.get(
        f"/api/screenshots/{shot['screenshot_id'].replace(':', '%3A')}", cookie=cookie
    )
    assert encoded.status == 200
    image = client.get(shot["image_url"], cookie=cookie)
    assert image.status == 200
    assert image.headers["content-type"] == "image/png"
    assert image.raw.startswith(b"\x89PNG")
    assert client.get("/api/screenshots/run-mobile-1:99", cookie=cookie).status == 404
    assert client.get("/api/screenshots/../../etc/passwd", cookie=cookie).status == 404


def test_build_reports_dashboard_and_secret_redaction(live_server):
    project, _settings, service, _server, client = live_server
    report = make_report(
        success=False,
        diagnostics=(),
    )
    report = replace(
        report,
        warnings=("api_key=super-secret-value",),
        run_id="build-mobile-1",
    )
    run_dir = service.build.runs_root / report.run_id
    run_dir.mkdir(parents=True)
    (run_dir / "report.json").write_text(
        json.dumps(report.to_dict(), indent=2), encoding="utf-8"
    )
    (run_dir / "stdout.log").write_text(
        "BUILD FAILED\napi_key=super-secret-value\n", encoding="utf-8"
    )
    cookie, _csrf = login(client)
    dashboard = client.get("/api/dashboard", cookie=cookie)
    assert dashboard.status == 200
    assert "super-secret-value" not in json.dumps(dashboard.body)
    listing = client.get("/api/build/reports", cookie=cookie)
    assert listing.status == 200
    assert listing.body["reports"][0]["run_id"] == "build-mobile-1"
    detail = client.get("/api/build/reports/build-mobile-1", cookie=cookie)
    assert detail.status == 200
    assert "super-secret-value" not in json.dumps(detail.body)
    assert "stdout_tail" in detail.body["logs"]


def test_dashboard_redacts_task_goals_in_recent_operations(live_server):
    _project, _settings, _service, _server, client = live_server
    cookie, csrf = login(client)
    secret = "api_key=dashboard-secret-123"
    submitted = client.post(
        "/api/tasks",
        {"kind": "inspect", "goal": secret},
        cookie=cookie,
        csrf=csrf,
    )
    assert submitted.status == 202
    dashboard = client.get("/api/dashboard", cookie=cookie)
    assert dashboard.status == 200
    assert secret not in json.dumps(dashboard.body)


def test_experiment_history_and_verification(live_server):
    _project, _settings, service, _server, client = live_server
    record = ExperimentRecord(
        experiment_id="experiment-mobile-history",
        created_at="2026-12-11T00:00:00Z",
        updated_at="2026-12-11T00:00:01Z",
        goal="Improve rivers",
        project_name="project",
        project_root=str(service.project.root),
        loader="forge",
        minecraft_version="1.20.1",
        loader_version="47.2.0",
        status="applied",
        outcome="applied",
        files_changed=("src/main/java/example.java",),
    )
    service.repository.save_experiment(record)
    cookie, _csrf = login(client)
    listing = client.get("/api/experiments", cookie=cookie)
    assert listing.status == 200
    assert listing.body["experiments"][0]["verification"] == "applied_terrain_unverified"
    detail = client.get(
        "/api/experiments/experiment-mobile-history", cookie=cookie
    )
    assert detail.status == 200
    assert detail.body["experiment"]["goal"] == "Improve rivers"


def test_mobile_store_confines_state_to_project(tmp_path):
    project = copy_project(tmp_path)
    store = MobileStore(project, ".mcai/mobile")
    assert store.root.is_relative_to(project)
    with pytest.raises(MobileError):
        MobileStore(project, "../outside")


def test_lan_bind_requires_explicit_lan_flag(tmp_path):
    project = copy_project(tmp_path)
    settings = mobile_settings(project)
    service = MobileService(settings, env=mobile_env())
    with pytest.raises(MobileError):
        MobileServer(settings, service, host="0.0.0.0", port=0)
