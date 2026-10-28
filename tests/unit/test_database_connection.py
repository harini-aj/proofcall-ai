import pytest
from sqlalchemy import inspect, select

from src.database import connection
from src.database.connection import get_engine, get_session, init_db, session_scope
from src.database.models import CallRecord


@pytest.fixture(autouse=True)
def _clean_caches(monkeypatch):
    monkeypatch.setattr(connection, "_engines", {})
    monkeypatch.setattr(connection, "_session_factories", {})
    monkeypatch.delenv("DB_ENCRYPTION_KEY", raising=False)


@pytest.fixture()
def engine(tmp_path):
    engine = get_engine(str(tmp_path / "sub" / "test.db"))
    init_db(engine)
    yield engine
    engine.dispose()


def test_get_engine_is_cached_and_creates_parent_dir(tmp_path):
    path = str(tmp_path / "nested" / "a.db")
    e1 = get_engine(path)
    assert get_engine(path) is e1
    assert (tmp_path / "nested").is_dir()
    assert get_engine(str(tmp_path / "b.db")) is not e1
    e1.dispose()


def test_get_engine_uses_db_path_env(monkeypatch, tmp_path):
    path = tmp_path / "env.db"
    monkeypatch.setenv("DB_PATH", str(path))
    engine = get_engine()
    assert engine.url.database == str(path)
    engine.dispose()


def test_init_db_creates_tables(engine):
    assert "call_records" in inspect(engine).get_table_names()


def test_get_session_uses_cached_factory(engine):
    s1, s2 = get_session(engine), get_session(engine)
    assert s1 is not s2
    assert list(connection._session_factories) == [id(engine)]
    s1.close()
    s2.close()


def test_session_scope_commits(engine):
    with session_scope(engine) as s:
        s.add(CallRecord(call_id="c1"))
    with session_scope(engine) as s:
        assert s.scalar(select(CallRecord).where(CallRecord.call_id == "c1"))


def test_session_scope_rolls_back_and_closes_on_error(engine):
    captured = {}
    with pytest.raises(RuntimeError):
        with session_scope(engine) as s:
            captured["s"] = s
            s.add(CallRecord(call_id="c2"))
            s.flush()
            raise RuntimeError("boom")
    assert not captured["s"].in_transaction()
    with session_scope(engine) as s:
        assert s.scalar(select(CallRecord).where(CallRecord.call_id == "c2")) is None


def test_encryption_key_registers_connect_listener(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_ENCRYPTION_KEY", "it's-secret")
    engine = get_engine(str(tmp_path / "enc.db"))

    executed = []

    class Cursor:
        def execute(self, sql):
            executed.append(sql)

        def close(self):
            pass

    class Conn:
        def cursor(self):
            return Cursor()

    list(engine.pool.dispatch.connect)[-1](Conn(), None)
    assert executed == ["PRAGMA key = 'it''s-secret'"]
    engine.dispose()


def test_no_extra_listener_without_key(monkeypatch, tmp_path):
    plain = get_engine(str(tmp_path / "plain.db"))
    monkeypatch.setenv("DB_ENCRYPTION_KEY", "k")
    keyed = get_engine(str(tmp_path / "keyed.db"))
    assert len(keyed.pool.dispatch.connect) == len(plain.pool.dispatch.connect) + 1
    plain.dispose()
    keyed.dispose()
