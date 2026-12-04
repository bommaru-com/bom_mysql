#!/usr/bin/env python
# -*- coding:utf-8 -*-

import os
# import re
import sys
import copy
import atexit
import backoff
import pymysql

from sshtunnel import SSHTunnelForwarder
from loguru import logger
from dotenv import load_dotenv


"""
bom_mysql base module.

This is the principal module of the bom_mysql project.
here you put your main classes and objects.

Be creative! do whatever you want!

If you want to replace this with a Flask application run:

    $ make init

and then choose `flask` as template.
"""


'''
class BaseClass:
    def base_method(self) -> str:
        """
        Base method.
        """
        return "hello from BaseClass"

    def __call__(self) -> str:
        return self.base_method()


def base_function() -> str:
    """
    Base function.
    """
    return "hello from base function"
'''
BACKOFF_MAX_TIME = 10

# 로그에 값이 그대로 남으면 안 되는 설정 키 (이름에 아래 문자열이 포함되면 마스킹)
_SENSITIVE_KEY_PARTS = ("pass", "pwd", "secret", "token")
_MASK = "***"


def mask_conf(conf):
    """접속 설정 dict 를 로그용으로 복사하면서 비밀번호 계열 값을 마스킹한다.

    원본 dict 는 수정하지 않는다. 비어 있는 값은 그대로 둬서 "설정 누락"을 로그로 구분할 수 있다.
    """
    masked = {}
    for key, value in conf.items():
        if value and any(part in str(key).lower() for part in _SENSITIVE_KEY_PARTS):
            masked[key] = _MASK
        else:
            masked[key] = value
    return masked


class MysqlConnect(object):

    def __init__(self, conf, version2=False):
        """
        mysql 연결

        맥의 경우만 tunnel처리후 mysql 커넥션 처리

        Property
        --------
        tunnel: obj
            ssh tunnel object
        conn: obj
            mysql connection
        cursor: obj
            mysql cursor
        """

        global BACKOFF_MAX_TIME
        BACKOFF_MAX_TIME = conf.get('backoff_max_time') or BACKOFF_MAX_TIME

        self.tunnel = None
        self.conn = None
        self.cursor = None

        conf = copy.deepcopy(conf)
        self.conf = conf

        logger.debug(mask_conf(conf))

        if not version2:
            if conf["tunnel"]:
                sshconf = {
                    "ssh_username": conf["ssh_username"],
                    "ssh_pkey": conf["ssh_pkey"],
                    "remote_bind_address": (conf["host"], conf["port"])
                }
                self.tunnel = SSHTunnelForwarder((conf["ssh_host"], conf["ssh_port"]), **sshconf)
                self.tunnel.start()

                conf["host"] = '127.0.0.1'
                conf["port"] = self.tunnel.local_bind_port
                logger.debug("tunneling start")

            mysqlconf = {
                "host": conf["host"],
                "user": conf["user"],
                "passwd": conf["passwd"],
                "db": conf["db"],
                "port": conf["port"],
                "charset": conf["charset"] if "charset" in conf and conf["charset"] else "utf8mb4",
            }
            self.conn = pymysql.connect(**mysqlconf)
            self.cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            logger.debug("mysql connection open")

        atexit.unregister(self.cleanup)  # __call__로 다시 초기화해도 한 번만 등록
        atexit.register(self.cleanup)

    def __call__(self):
        return self.__init__()

    @backoff.on_exception(backoff.expo, Exception, max_time=BACKOFF_MAX_TIME)
    def connect(self):
        conf = self.conf

        if conf["tunnel"]:
            sshconf = {
                "ssh_username": conf["ssh_username"],
                "ssh_pkey": conf["ssh_pkey"],
                "remote_bind_address": (conf["host"], conf["port"])
            }
            self.tunnel = SSHTunnelForwarder((conf["ssh_host"], conf["ssh_port"]), **sshconf)
            self.tunnel.start()

            conf["host"] = '127.0.0.1'
            conf["port"] = self.tunnel.local_bind_port
            logger.debug("tunneling start")

        mysqlconf = {
            "host": conf["host"],
            "user": conf["user"],
            "passwd": conf["passwd"],
            "db": conf["db"],
            "port": conf["port"],
            "charset": conf["charset"] if "charset" in conf and conf["charset"] else "utf8mb4",
        }
        self.conn = pymysql.connect(**mysqlconf)
        self.cursor = self.conn.cursor(pymysql.cursors.DictCursor)
        logger.debug("mysql connection open - version2")

        atexit.unregister(self.cleanup)  # cleanup 뒤 다시 connect해도 종료 때 닫히도록
        atexit.register(self.cleanup)

        return self

    def cleanup(self):
        """db close, tunnel stop

        여러 번 불려도 안전하다. 앱이 먼저 닫은 뒤 프로세스 종료 때 atexit로 다시 불려도
        "Already closed" 오류를 내지 않고, 닫은 뒤에는 atexit 등록을 풀어 객체를 붙잡지 않는다.
        """
        atexit.unregister(self.cleanup)

        if self.conn is not None and self.conn.open:
            logger.debug("mysql connection close")
            try:
                if self.cursor is not None:
                    self.cursor.close()
                self.conn.close()
            except pymysql.err.Error:
                pass

        if self.tunnel is not None and getattr(self.tunnel, "is_active", True):
            logger.debug("tunneling stop")
            self.tunnel.stop()


def loadenv():
    load_dotenv(verbose=True)  # verbose .env 파일 누락 등의 경고 메시지를 출력할 것인지에 대한 옵션
    return {
        "host": os.getenv("DB_HOST"),
        "user": os.getenv("DB_USERNAME"),
        "passwd": os.getenv("DB_PASSWORD"),
        "db": os.getenv("DB_DEFAULT"),
        "port": int(os.getenv("DB_PORT")),
        "ssh_host": os.getenv("SSH_HOST"),
        "ssh_username": os.getenv("SSH_USERNAME"),
        "ssh_pkey": os.getenv("SSH_PRIVATE_KEY"),
        "ssh_port": int(os.getenv("SSH_PORT")),
        "tunnel": int(os.getenv("TUNNEL"))
    }
