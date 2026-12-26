from __future__ import annotations

from datetime import datetime
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


class AfsphereDB:
    def __init__(self, conninfo: str, autocommit: bool = False) -> None:
        self.conninfo = conninfo
        self.autocommit = autocommit
        self._conn: psycopg.Connection[Any] | None = None

    def connect(self) -> psycopg.Connection[Any]:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(self.conninfo,
                                         autocommit=self.autocommit)
        return self._conn

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()

    def __enter__(self) -> AfsphereDB:
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        try:
            if self._conn is not None and not self._conn.closed and not self.autocommit:
                if exc_type is None:
                    self._conn.commit()
                else:
                    self._conn.rollback()
        finally:
            self.close()

    @property
    def conn(self) -> psycopg.Connection[Any]:
        return self.connect()

    def commit(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.commit()

    def rollback(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.rollback()

    def _insert(self, table: str, **fields: Any) -> dict[str, Any]:
        """Use the database default when insert_date is omitted."""
        if fields.get("insert_date") is None:
            fields.pop("insert_date", None)
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, fields)),
            sql.SQL(", ").join(sql.Placeholder() for _ in fields),
        )
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, tuple(fields.values()))
            return cur.fetchone()

    def create_oid(self, content: bytes = b"") -> int:
        """Create a large object. Commit the transaction to persist it."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT lo_from_bytea(0, %s)", (content,))
            return cur.fetchone()[0]

    def read_oid(self, oid: int, offset: int = 0, length: int | None = None) -> bytes:
        """Read all content, or a range of bytes starting at offset."""
        if offset < 0 or (length is not None and length < 0):
            raise ValueError("offset and length must be non-negative")
        with self.conn.cursor() as cur:
            if length is None:
                cur.execute("SELECT lo_get(%s::oid)", (oid,))
                return bytes(cur.fetchone()[0])[offset:]
            cur.execute("SELECT lo_get(%s::oid, %s::bigint, %s::integer)",
                        (oid, offset, length))
            return bytes(cur.fetchone()[0])

    def write_oid(self, oid: int, content: bytes, offset: int = 0) -> None:
        """Overwrite bytes at offset; trailing bytes are preserved."""
        if offset < 0:
            raise ValueError("offset must be non-negative")
        with self.conn.cursor() as cur:
            cur.execute("SELECT lo_put(%s::oid, %s::bigint, %s)",
                        (oid, offset, content))

    def delete_oid(self, oid: int) -> None:
        """Unlink an object. Remove its table references in the same transaction."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT lo_unlink(%s::oid)", (oid,))

    def insert_file_content(self, file_name: str, content: bytes, tags: list[str] | None = None) -> dict[str, Any]:
        """Create the large object and file row atomically, even in autocommit."""
        with self.conn.transaction():
            oid = self.create_oid(content)
            row = self.insert_file(file_content=oid, file_name=file_name)
            names = sorted({name.strip().lower() for name in tags or []})
            with self.conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO file_tag_file (tag_name, file_id) "
                    "SELECT tag_name, %s FROM file_tag WHERE tag_name = ANY(%s) "
                    "ON CONFLICT DO NOTHING",
                    (row["file_id"], names),
                )
            return row

    # ==========================================
    # MÃ‰TODOS DE INSERT (CAMPOS OPCIONAIS)
    # ==========================================

    def insert_app_user(
        self,
        username: str,
        password: str,
    ) -> None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute("CALL insert_new_user(%s, %s);", (username, password))

    def insert_permission_user(
        self,
        permission: str | None = None,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        return self._insert(
            'permission_user',
            permission=permission,
            user_id=user_id,
        )

    def insert_file(
        self,
        file_score: int = 0,
        file_content: int | None = None,
        file_name: str | None = None,
        insert_date: datetime | str | None = None,
        active: bool = True,
    ) -> dict[str, Any]:
        return self._insert(
            'file',
            file_score=file_score,
            file_content=file_content,
            file_name=file_name,
            insert_date=insert_date,
            active=active,
        )

    def insert_question(
        self,
        question_content: str | None = None,
        insert_date: datetime | str | None = None,
        active: bool = True,
        *,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        with self.conn.transaction():
            row = self._insert("question", question_content=question_content,
                               insert_date=insert_date, active=active)
            names = sorted({name.strip().lower() for name in tags or []})
            with self.conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO question_collection_question (tag_name, question_id) "
                    "SELECT tag_name, %s FROM question_collection WHERE tag_name = ANY(%s) "
                    "ON CONFLICT DO NOTHING",
                    (row["question_id"], names),
                )
            return row

    def insert_answer(
        self,
        question_id: int,
        answer_content: str,
        user_id: int | None = None,
        insert_date: datetime | str | None = None,
        active: bool = True,
        answer_score: int = 0,
    ) -> dict[str, Any]:
        return self._insert(
            'answer',
            question_id=question_id,
            answer_content=answer_content,
            user_id=user_id,
            insert_date=insert_date,
            active=active,
            answer_score=answer_score,
        )

    def login_user(self, username: str, password: str) -> str | None:
        sql = "SELECT login_user(%s, %s) AS session_token;"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (username, password))
            row = cur.fetchone()
            return row["session_token"] if row else None

    def check_login_session(self, session: str) -> bool:
        sql = "SELECT check_login_session(%s) AS is_valid;"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (session,))
            row = cur.fetchone()
            return bool(row["is_valid"]) if row else False

    def get_username_session(self, session: str) -> dict[str, Any] | None:
        sql = """
            SELECT *
            FROM get_username_session(%s) AS (user_id INTEGER, username VARCHAR(30));
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (session,))
            row = cur.fetchone()
            if not row or (row["user_id"] is None and row["username"] is None):
                return None
            return row

    def get_user_permissions(self, user_id: int) -> list[str]:
        sql = "SELECT permission FROM get_user_permissions(%s);"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (user_id,))
            return [r["permission"] for r in cur.fetchall()]

    def search_questions_by_tags_paginated(
        self,
        tags: list[str] | None = None,
        page: int = 0,
        page_size: int = 32,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT id, content
            FROM search_questions_by_tags_paginated(%s, %s, %s);
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (tags or [], page, page_size))
            return cur.fetchall()

    def search_questions_by_tags_all(
        self,
        tags: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT id, content
            FROM search_questions_by_tags_all(%s);
        """
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (tags or [],))
            return cur.fetchall()

    def search_files_by_tags_paginated(
        self,
        tags: list[str] | None = None,
        page: int = 0,
        page_size: int = 32,
    ) -> list[dict[str, Any]]:
        sql = "SELECT id, file_name FROM search_files_by_tags_paginated(%s, %s, %s);"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (tags or [], page, page_size))
            return cur.fetchall()

    def search_files_by_tags_all(
        self,
        tags: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT id, file_name FROM search_files_by_tags_all(%s);"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, (tags or [],))
            return cur.fetchall()

    def get_question(self, question_id: int) -> dict[str, Any] | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM question WHERE question_id = %s", (question_id,))
            return cur.fetchone()

    def get_question_answers(self, question_id: int) -> list[dict[str, Any]]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM get_question_answers(%s) "
                "ORDER BY answer_score DESC NULLS LAST, answer_id ASC",
                (question_id,),
            )
            return cur.fetchall()

    def get_answer(self, answer_id: int) -> dict[str, Any] | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM answer WHERE answer_id = %s", (answer_id,))
            return cur.fetchone()

    def get_file(self, file_id: int) -> dict[str, Any] | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM file WHERE file_id = %s AND active = TRUE", (file_id,))
            return cur.fetchone()

    def save_label(self, kind: str, name: str, content: str) -> dict[str, Any]:
        table = {"file-tags": "file_tag", "question-collections": "question_collection"}[kind]
        query = sql.SQL("INSERT INTO {} (tag_name, tag_content) VALUES (%s, %s) "
                        "ON CONFLICT (tag_name) DO UPDATE SET tag_content = EXCLUDED.tag_content "
                        "RETURNING *").format(sql.Identifier(table))
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (name, content))
            return cur.fetchone()

    def search_labels(self, kind: str, name: str) -> list[dict[str, Any]]:
        function = {"file-tags": "search_file_tags_by_name",
                    "question-collections": "search_question_collections_by_name"}[kind]
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql.SQL("SELECT * FROM {}(%s)").format(sql.Identifier(function)), (name,))
            return cur.fetchall()
