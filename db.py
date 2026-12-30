import sqlite3

from flask import g

import config


def connect():
    if "connection" not in g:
        g.connection = sqlite3.connect(config.DATABASE_PATH)
        g.connection.row_factory = sqlite3.Row
    return g.connection


def close():
    connection = g.pop("connection", None)
    if connection is not None:
        connection.close()


def query(sql, params=()):
    return [dict(row) for row in connect().execute(sql, params).fetchall()]


def execute(sql, params=()):
    connection = connect()
    cursor = connection.execute(sql, params)
    connection.commit()
    return cursor.lastrowid


def record(actor, action):
    execute("INSERT INTO audit (actor, action) VALUES (?, ?)", (actor, action))
