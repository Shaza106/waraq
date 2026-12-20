"""اتصال منفصل لكل طلب؛ القيم تربط بالاستعلام ولا تدمج في نصه."""
import pymysql
from flask import current_app, g


def get_db():
    if "db" not in g:
        c = current_app.config
        g.db = pymysql.connect(
            host=c["DB_HOST"], port=c["DB_PORT"],
            user=c["DB_USER"], password=c["DB_PASSWORD"], database=c["DB_NAME"],
            charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
            autocommit=True, connect_timeout=5,
            **({"unix_socket": c["DB_SOCKET"]} if c.get("DB_SOCKET") else {}),
        )
    return g.db


def query(sql, params=(), one=False):
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone() if one else cursor.fetchall()


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()
