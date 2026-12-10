import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.core.database import get_db
from app.core.security import hash_token, reset_rate_limiter_for_tests
from app.main import create_app
from app.models.auth import AuthSession
from app.services.ingestion.storage import LocalStorageBackend
from app.workers.job_worker import BoundedJobWorker
from tests.conftest import make_digital_pdf_bytes


@contextmanager
def _build_fresh_client(test_settings: Settings, db_session_factory):
    from app.api.deps import get_storage

    storage = LocalStorageBackend(test_settings.storage_path)
    worker = BoundedJobWorker(db_session_factory, test_settings, storage)
    app = create_app()

    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app, raise_server_exceptions=False) as client:
        # Assign test worker AFTER lifespan runs so jobs query test DB, not default DB
        app.state.worker = worker
        yield client
    worker.shutdown(wait=True)


def _register_and_login(
    client: TestClient, *, email: str, password: str, display_name: str, workspace_name: str | None = None
) -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": display_name,
            "workspace_name": workspace_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    client.headers["X-CSRF-Token"] = data["csrf_token"]
    return data


def test_authentication_lifecycle_csrf_expiry_revocation_and_rate_limit(
    test_settings: Settings, db_session_factory
) -> None:
    reset_rate_limiter_for_tests()
    tight_settings = test_settings.model_copy(
        update={"LOGIN_RATE_LIMIT_MAX_ATTEMPTS": 3, "LOGIN_RATE_LIMIT_WINDOW_SECONDS": 60}
    )

    with _build_fresh_client(tight_settings, db_session_factory) as anon:
        # Unauthenticated requests blocked across protected routes
        assert anon.get("/api/v1/auth/me").status_code == 401
        assert anon.get("/api/v1/workspaces").status_code == 401
        assert anon.get("/api/v1/documents").status_code == 401
        assert anon.post("/api/v1/rag/search", json={"query": "test"}).status_code == 401

        # Registration succeeds & stores Argon2id hash (never plaintext password or session)
        reg = _register_and_login(
            anon,
            email="sec-owner@cipher.local",
            password="StrongPass!987",
            display_name="Sec Owner",
            workspace_name="Security WS",
        )
        ws_id = reg["memberships"][0]["workspace_id"]
        anon.headers["X-Workspace-Id"] = ws_id

        db = db_session_factory()
        try:
            from app.repositories.auth_repo import UserRepository

            u = UserRepository(db).get_by_email("sec-owner@cipher.local")
            assert u is not None
            assert u.password_hash.startswith("$argon2id$")
            assert u.password_hash != "StrongPass!987"
        finally:
            db.close()

        # CSRF check: missing or wrong X-CSRF-Token on POST/PATCH/DELETE -> 403
        bad_csrf_headers = {"X-CSRF-Token": "wrong-token"}
        csrf_fail = anon.post(
            "/api/v1/workspaces",
            json={"name": "No CSRF", "slug": "no-csrf"},
            headers=bad_csrf_headers,
        )
        assert csrf_fail.status_code == 403
        assert csrf_fail.json()["code"] == "csrf_invalid"

        # GET /auth/me works across session persistence
        me = anon.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["user"]["email"] == "sec-owner@cipher.local"

        # Logout revokes session & clears cookie -> protected routes return 401
        logout_resp = anon.post("/api/v1/auth/logout")
        assert logout_resp.status_code == 204
        assert anon.get("/api/v1/auth/me").status_code == 401
        assert anon.get("/api/v1/documents").status_code == 401

    # Invalid login & rate limit check + generic error non-disclosure
    with _build_fresh_client(tight_settings, db_session_factory) as brute:
        r1 = brute.post(
            "/api/v1/auth/login",
            json={"email": "sec-owner@cipher.local", "password": "wrong"},
        )
        r2 = brute.post(
            "/api/v1/auth/login",
            json={"email": "does-not-exist@cipher.local", "password": "wrong"},
        )
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r1.json()["message"] == r2.json()["message"]  # Generic error message

        brute.post("/api/v1/auth/login", json={"email": "sec-owner@cipher.local", "password": "w"})
        brute.post("/api/v1/auth/login", json={"email": "sec-owner@cipher.local", "password": "w"})
        r4 = brute.post(
            "/api/v1/auth/login",
            json={"email": "sec-owner@cipher.local", "password": "StrongPass!987"},
        )
        assert r4.status_code == 429

    # Session expiration & manual session revocation
    reset_rate_limiter_for_tests()
    with _build_fresh_client(tight_settings, db_session_factory) as sclient:
        login_res = sclient.post(
            "/api/v1/auth/login",
            json={"email": "sec-owner@cipher.local", "password": "StrongPass!987"},
        )
        assert login_res.status_code == 200
        sclient.headers["X-CSRF-Token"] = login_res.json()["csrf_token"]
        sess_cookie = sclient.cookies.get(tight_settings.SESSION_COOKIE_NAME)
        assert sess_cookie

        sessions_list = sclient.get("/api/v1/auth/sessions").json()
        cur = next(s for s in sessions_list if s["is_current"])

        # Simulate expired session in DB
        db = db_session_factory()
        try:
            row = db.query(AuthSession).filter(AuthSession.token_hash == hash_token(sess_cookie)).one()
            row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
            db.commit()
        finally:
            db.close()
        assert sclient.get("/api/v1/auth/me").status_code == 401

        # Re-login and test self-revocation via endpoint
        login2 = sclient.post(
            "/api/v1/auth/login",
            json={"email": "sec-owner@cipher.local", "password": "StrongPass!987"},
        )
        assert login2.status_code == 200
        sclient.headers["X-CSRF-Token"] = login2.json()["csrf_token"]
        cur2 = next(s for s in sclient.get("/api/v1/auth/sessions").json() if s["is_current"])
        assert cur2["id"] != cur["id"]
        assert sclient.post(f"/api/v1/auth/sessions/{cur2['id']}/revoke").status_code == 204
        assert sclient.get("/api/v1/auth/me").status_code == 401


def test_rbac_roles_populated_cross_workspace_isolation_and_audit(
    test_settings: Settings, db_session_factory
) -> None:
    reset_rate_limiter_for_tests()
    mock_settings = test_settings.model_copy(update={"LLM_PROVIDER": "mock"})

    with (
        _build_fresh_client(mock_settings, db_session_factory) as owner_a,
        _build_fresh_client(mock_settings, db_session_factory) as analyst_a,
        _build_fresh_client(mock_settings, db_session_factory) as viewer_a,
        _build_fresh_client(mock_settings, db_session_factory) as outsider_b,
    ):
        o_reg = _register_and_login(
            owner_a,
            email="owner-a@cipher.local",
            password="Password!123",
            display_name="Owner A",
            workspace_name="Populated WS A",
        )
        ws_a = o_reg["memberships"][0]["workspace_id"]
        owner_a.headers["X-Workspace-Id"] = ws_a

        a_reg = _register_and_login(
            analyst_a,
            email="analyst-a@cipher.local",
            password="Password!123",
            display_name="Analyst A",
            workspace_name="Analyst Personal",
        )
        analyst_id = a_reg["user"]["id"]

        v_reg = _register_and_login(
            viewer_a,
            email="viewer-a@cipher.local",
            password="Password!123",
            display_name="Viewer A",
            workspace_name="Viewer Personal",
        )
        viewer_id = v_reg["user"]["id"]

        b_reg = _register_and_login(
            outsider_b,
            email="owner-b@cipher.local",
            password="Password!123",
            display_name="Owner B",
            workspace_name="Populated WS B",
        )
        ws_b = b_reg["memberships"][0]["workspace_id"]
        outsider_b.headers["X-Workspace-Id"] = ws_b

        # Owner A adds Analyst A and Viewer A to WS A; creates invitation token too
        assert (
            owner_a.post(
                f"/api/v1/workspaces/{ws_a}/members",
                json={"email": "analyst-a@cipher.local", "role": "analyst"},
            ).status_code
            == 201
        )
        assert (
            owner_a.post(
                f"/api/v1/workspaces/{ws_a}/members",
                json={"email": "viewer-a@cipher.local", "role": "viewer"},
            ).status_code
            == 201
        )

        # Last-owner protection: cannot demote or remove Owner A
        owner_uid = o_reg["user"]["id"]
        assert (
            owner_a.patch(
                f"/api/v1/workspaces/{ws_a}/members/{owner_uid}",
                json={"role": "viewer"},
            ).status_code
            == 409
        )
        assert (
            owner_a.delete(f"/api/v1/workspaces/{ws_a}/members/{owner_uid}").status_code == 409
        )

        # Populate BOTH WS A and WS B with distinct expired synthetic documents
        pdf_a = make_digital_pdf_bytes([
            [
                "VENDOR CERTIFICATE",
                "Document ID: VC-WSA-2020-01",
                "Organization: Alpha Synthetic Labs",
                "Effective Date: 2020-01-01",
                "Expiration Date: 2022-01-01",
                "Secret Alpha Marker: ALPHA_ONLY_991",
            ]
        ])
        pdf_b = make_digital_pdf_bytes([
            [
                "VENDOR CERTIFICATE",
                "Document ID: VC-WSB-2020-02",
                "Organization: Beta Synthetic Labs",
                "Effective Date: 2020-01-01",
                "Expiration Date: 2022-01-01",
                "Secret Beta Marker: BETA_ONLY_772",
            ]
        ])

        up_a = owner_a.post(
            "/api/v1/documents/upload",
            files=[("files", ("ws_a_cert.pdf", pdf_a, "application/pdf"))],
        )
        assert up_a.status_code == 202
        doc_a = up_a.json()["results"][0]["document_id"]
        job_a = up_a.json()["results"][0]["job_id"]

        up_b = outsider_b.post(
            "/api/v1/documents/upload",
            files=[("files", ("ws_b_cert.pdf", pdf_b, "application/pdf"))],
        )
        assert up_b.status_code == 202
        doc_b = up_b.json()["results"][0]["document_id"]
        job_b = up_b.json()["results"][0]["job_id"]

        import time

        for cli, jid in ((owner_a, job_a), (outsider_b, job_b)):
            for _ in range(100):
                st = cli.get(f"/api/v1/jobs/{jid}").json()["status"]
                if st in ("SUCCEEDED", "FAILED"):
                    assert st == "SUCCEEDED"
                    break
                time.sleep(0.1)

        findings_a = owner_a.get(f"/api/v1/documents/{doc_a}/findings").json()["items"]
        assert findings_a
        finding_a_id = findings_a[0]["id"]

        qa_a = owner_a.post(
            "/api/v1/rag/query",
            json={"question": "What is in VC-WSA-2020-01?", "strategy": "hybrid_rrf"},
        )
        assert qa_a.status_code == 200
        query_a_id = qa_a.json()["query_id"]
        trace_a_id = qa_a.json()["trace"]["trace_id"]

        # 1. Cross-workspace isolation against POPULATED Workspace B
        assert outsider_b.get(f"/api/v1/documents/{doc_a}", headers={"X-Workspace-Id": ws_a}).status_code == 403
        assert outsider_b.get(f"/api/v1/documents/{doc_a}/file", headers={"X-Workspace-Id": ws_a}).status_code == 403
        assert outsider_b.get(f"/api/v1/rag/queries/{query_a_id}", headers={"X-Workspace-Id": ws_a}).status_code == 403
        assert outsider_b.get(f"/api/v1/rag/traces/{trace_a_id}", headers={"X-Workspace-Id": ws_a}).status_code == 403
        # Even querying inside Outsider B's own workspace cannot touch doc_a / finding_a (IDOR 404)
        assert outsider_b.get(f"/api/v1/documents/{doc_a}").status_code == 404
        assert outsider_b.get(f"/api/v1/documents/{doc_a}/file").status_code == 404
        assert outsider_b.get(f"/api/v1/rag/queries/{query_a_id}").status_code == 404
        assert outsider_b.get(f"/api/v1/rag/traces/{trace_a_id}").status_code == 404
        assert outsider_b.get(f"/api/v1/workspaces/{ws_a}/audit-events").status_code == 403

        # Owner A downloads PDF safely
        pdf_dl = owner_a.get(f"/api/v1/documents/{doc_a}/file")
        assert pdf_dl.status_code == 200
        assert pdf_dl.content.startswith(b"%PDF-")

        # 2. Viewer permissions inside WS A
        viewer_a.headers["X-Workspace-Id"] = ws_a
        assert viewer_a.get("/api/v1/documents").status_code == 200
        assert viewer_a.get(f"/api/v1/documents/{doc_a}/file").status_code == 200
        assert viewer_a.get("/api/v1/compliance/findings").status_code == 200
        vq = viewer_a.post(
            "/api/v1/rag/query",
            json={"question": "What organization issued VC-WSA-2020-01?", "strategy": "hybrid_rrf"},
        )
        assert vq.status_code == 200
        assert vq.json()["trace"] is None  # Trace stripped for Viewer!

        # Viewer restrictions (403 Forbidden)
        assert (
            viewer_a.post(
                "/api/v1/documents/upload",
                files=[("files", ("x.pdf", pdf_a, "application/pdf"))],
            ).status_code
            == 403
        )
        assert viewer_a.delete(f"/api/v1/documents/{doc_a}").status_code == 403
        assert (
            viewer_a.patch(
                f"/api/v1/compliance/findings/{finding_a_id}",
                json={"review_status": "APPROVED"},
            ).status_code
            == 403
        )
        assert (
            viewer_a.post(
                "/api/v1/evaluations/comparative", json={"strategies": ["keyword"]}
            ).status_code
            == 403
        )
        assert viewer_a.get(f"/api/v1/rag/traces/{trace_a_id}").status_code == 403
        assert viewer_a.get(f"/api/v1/workspaces/{ws_a}/audit-events").status_code == 403
        # Privilege escalation attempt by Viewer
        assert (
            viewer_a.patch(
                f"/api/v1/workspaces/{ws_a}/members/{viewer_id}",
                json={"role": "owner"},
            ).status_code
            == 403
        )

        # 3. Analyst permissions inside WS A
        analyst_a.headers["X-Workspace-Id"] = ws_a
        assert (
            analyst_a.patch(
                f"/api/v1/compliance/findings/{finding_a_id}",
                json={"review_status": "APPROVED", "reviewer_notes": "Analyst checked"},
            ).status_code
            == 200
        )
        assert analyst_a.get(f"/api/v1/rag/traces/{trace_a_id}").status_code == 200
        # Analyst restrictions (cannot delete docs, manage members, manage rules, view audit)
        assert analyst_a.delete(f"/api/v1/documents/{doc_a}").status_code == 403
        assert (
            analyst_a.patch(
                "/api/v1/compliance/rules/OVERDUE_REVIEW", json={"enabled": False}
            ).status_code
            == 403
        )
        assert analyst_a.get(f"/api/v1/workspaces/{ws_a}/audit-events").status_code == 403
        assert (
            analyst_a.patch(
                f"/api/v1/workspaces/{ws_a}/members/{analyst_id}", json={"role": "owner"}
            ).status_code
            == 403
        )

        # 4. Membership revocation takes immediate effect
        assert (
            owner_a.delete(f"/api/v1/workspaces/{ws_a}/members/{viewer_id}").status_code == 204
        )
        assert viewer_a.get("/api/v1/documents").status_code == 403

        # 5. Owner audit trail captures uploads, finding reviews, member add/remove
        audits = owner_a.get(f"/api/v1/workspaces/{ws_a}/audit-events")
        assert audits.status_code == 200
        actions = {e["action"] for e in audits.json()["items"]}
        assert "document.uploaded" in actions
        assert "compliance.finding_reviewed" in actions
        assert "workspace.member_added" in actions
        assert "workspace.member_removed" in actions

        # 6. Owner deletes document cleanly
        assert owner_a.delete(f"/api/v1/documents/{doc_a}").status_code == 204
        assert owner_a.get(f"/api/v1/documents/{doc_a}").status_code == 404
        assert owner_a.get(f"/api/v1/documents/{doc_a}/file").status_code == 404

        # Cross-workspace outsider still cannot touch doc_b vs ws_a mix
        assert outsider_b.get(f"/api/v1/documents/{doc_b}").status_code == 200
        assert owner_a.get(f"/api/v1/documents/{doc_b}").status_code == 404
        _ = uuid.UUID(ws_b)
