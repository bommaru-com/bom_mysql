"""접속 설정 로그 마스킹 단위 테스트 (pytest 없이 `python tests/test_mask_conf.py` 로도 실행 가능)."""
import copy
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from loguru import logger

from bom_mysql.base import MysqlConnect, mask_conf

CONF = {
    "host": "db.example.com",
    "user": "admin",
    "passwd": "S3cret-Value",
    "db": "stree",
    "port": 3306,
    "ssh_host": "1.2.3.4",
    "ssh_port": 22,
    "ssh_username": "ec2-user",
    "ssh_pkey": "~/.ssh/key.pem",
    "tunnel": 0,
}


def test_password_is_masked():
    assert mask_conf(CONF)["passwd"] == "***"


def test_other_keys_are_kept():
    masked = mask_conf(CONF)
    for key in CONF:
        if key != "passwd":
            assert masked[key] == CONF[key]


def test_original_dict_is_not_modified():
    original = copy.deepcopy(CONF)
    mask_conf(CONF)
    assert CONF == original


def test_variant_key_names_are_masked():
    masked = mask_conf({"password": "a", "db_pwd": "b", "api_secret": "c", "auth_token": "d", "user": "u"})
    assert masked == {"password": "***", "db_pwd": "***", "api_secret": "***", "auth_token": "***", "user": "u"}


def test_empty_secret_is_left_visible():
    # 값이 비어 있으면 마스킹하지 않아 "설정 누락"을 구분할 수 있다
    assert mask_conf({"passwd": "", "other": None})["passwd"] == ""


def test_constructor_debug_log_does_not_leak_password():
    """MysqlConnect.__init__ 이 남기는 debug 로그에 비밀번호가 포함되지 않아야 한다."""
    sink = io.StringIO()
    handler_id = logger.add(sink, level="DEBUG")
    try:
        conn = MysqlConnect(dict(CONF), version2=True)  # version2=True 는 실제 접속을 하지 않는다
    finally:
        logger.remove(handler_id)
    output = sink.getvalue()
    assert "S3cret-Value" not in output
    assert "'passwd': '***'" in output
    assert conn.conf["passwd"] == "S3cret-Value"  # 실제 접속용 설정은 그대로 유지


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print("  ok", t.__name__)
    print(f"✅ mask_conf 테스트 {len(tests)}개 통과")
