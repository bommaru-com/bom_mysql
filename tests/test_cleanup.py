import atexit
from unittest import mock

import pymysql

from bom_mysql.base import MysqlConnect


def _make(conn_open=True, tunnel=None):
    db = MysqlConnect.__new__(MysqlConnect)
    db.conn = mock.Mock(open=conn_open)
    db.cursor = mock.Mock()
    db.tunnel = tunnel
    atexit.register(db.cleanup)
    return db


def test_cleanup_twice_no_error():
    db = _make()
    db.cleanup()
    db.conn.open = False  # pymysql은 close 후 open=False
    db.cleanup()
    assert db.conn.close.call_count == 1


def test_already_closed_by_app():
    db = _make(conn_open=False)
    db.conn.close.side_effect = pymysql.err.Error("Already closed")
    db.cleanup()  # 오류 없이 지나가야 함
    db.conn.close.assert_not_called()


def test_close_error_swallowed():
    db = _make()
    db.conn.close.side_effect = pymysql.err.Error("Already closed")
    db.cleanup()


def test_tunnel_stopped_once():
    t = mock.Mock(is_active=True)
    db = _make(tunnel=t)
    db.cleanup()
    t.is_active = False
    db.cleanup()
    assert t.stop.call_count == 1


def test_unregister_from_atexit():
    db = _make()
    with mock.patch("atexit.unregister") as un:
        db.cleanup()
    un.assert_called_once_with(db.cleanup)
    atexit.unregister(db.cleanup)  # 패치로 실제 해제가 안 됐으니 직접 해제


def test_no_conn_version2():
    db = _make()
    db.conn = None
    db.cursor = None
    db.cleanup()
