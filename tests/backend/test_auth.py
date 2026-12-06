import sys
import time
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

APP_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = APP_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, get_db
from app.core.security import get_password_hash, verify_password, verify_token
from app.main import app


def test_bcrypt_hash_and_verify_handles_long_passwords() -> None:
    hashed = get_password_hash("StrongPassword123!" * 6)  # >72 bytes must not crash bcrypt
    assert verify_password("StrongPassword123!" * 6, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_register_and_login_end_to_end(tmp_path: Path) -> None:
    db_file = tmp_path / "test_auth.db"
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", echo=False)
    TestSessionLocal = sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with TestSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        payload = {
            "email": "student@signx.in",
            "password": "SignXSecurePass!1",
            "full_name": "SignX Student",
            "preferred_language": "en",
        }
        reg = client.post("/api/auth/register", json=payload)
        assert reg.status_code == 201, reg.text
        user_body = reg.json()
        assert user_body["email"] == "student@signx.in"

        t0 = time.perf_counter()
        login_res = client.post(
            "/api/auth/login",
            json={"email": "student@signx.in", "password": "SignXSecurePass!1"},
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert login_res.status_code == 200, login_res.text
        token_body = login_res.json()
        assert token_body["token_type"] == "bearer"
        assert verify_token(token_body["access_token"]) == str(user_body["id"])
        assert elapsed_ms < 2000.0, f"Login unexpectedly slow: {elapsed_ms:.1f}ms"

        bad_res = client.post(
            "/api/auth/login",
            json={"email": "student@signx.in", "password": "WrongPassword!"},
        )
        assert bad_res.status_code == 401
    finally:
        app.dependency_overrides.pop(get_db, None)
        test_engine.sync_engine.dispose()
