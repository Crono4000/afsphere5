CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE OR REPLACE FUNCTION login_user(usernam TEXT, pass TEXT)
RETURNS VARCHAR(200)
LANGUAGE plpgsql
AS $$
DECLARE
    authenticated_user INTEGER;
    token VARCHAR(200);
BEGIN
    SELECT user_id INTO authenticated_user
    FROM app_user
    WHERE username = usernam AND hash_password = crypt(pass, hash_password);

    IF authenticated_user IS NULL THEN
        RETURN NULL;
    END IF;

    INSERT INTO login_session (user_id, session_token)
    VALUES (authenticated_user, encode(gen_random_bytes(32), 'hex'))
    RETURNING session_token INTO token;
    RETURN token;
END;
$$;

CREATE OR REPLACE FUNCTION check_login_session(session VARCHAR(200))
RETURNS BOOLEAN
LANGUAGE sql
AS $$
    SELECT EXISTS (
        SELECT 1 FROM login_session
        WHERE session_token = session AND expire_date > CURRENT_DATE
    );
$$;

CREATE OR REPLACE FUNCTION get_username_session(session VARCHAR(200))
RETURNS RECORD
LANGUAGE plpgsql
AS $$
DECLARE
    roww RECORD DEFAULT NULL;
BEGIN
    SELECT us.user_id, us.username
    INTO roww
    FROM app_user AS us
    JOIN login_session AS ls ON ls.user_id = us.user_id
    WHERE ls.session_token = session AND ls.expire_date > CURRENT_DATE
    LIMIT 1;

    RETURN roww;
END;
$$;

CREATE OR REPLACE FUNCTION get_user_permissions(userr INT)
RETURNS TABLE (permission TEXT)
LANGUAGE plpgsql
AS $$
DECLARE
    roww RECORD;
BEGIN
    RETURN QUERY
    SELECT pu.permission
    FROM permission_user AS pu
    WHERE pu.user_id = userr;
END;
$$;

DROP FUNCTION IF EXISTS search_questions_by_tags_paginated(TEXT[], TEXT[], INTEGER, INTEGER);
DROP FUNCTION IF EXISTS search_questions_by_tags_all(TEXT[], TEXT[]);

CREATE OR REPLACE FUNCTION search_questions_by_tags_all(tags TEXT[])
RETURNS TABLE (id INTEGER, content TEXT)
LANGUAGE sql STABLE AS $$
    SELECT q.question_id, q.question_content
    FROM question AS q
    WHERE q.active AND NOT EXISTS (
        SELECT 1 FROM unnest(tags) AS requested(name)
        WHERE NOT EXISTS (
            SELECT 1 FROM question_collection_question AS association
            WHERE association.question_id = q.question_id
              AND association.tag_name = requested.name
        )
    )
    ORDER BY q.question_id DESC;
$$;

CREATE OR REPLACE FUNCTION search_questions_by_tags_paginated(tags TEXT[], page INTEGER, page_size INTEGER)
RETURNS TABLE (id INTEGER, content TEXT)
LANGUAGE sql STABLE AS $$
    SELECT * FROM search_questions_by_tags_all(tags)
    ORDER BY id DESC LIMIT page_size OFFSET page * page_size;
$$;

-- ==========================================
-- 3. FILES (via tag_file)
-- ==========================================

-- Com paginação
CREATE OR REPLACE FUNCTION search_files_by_tags_paginated(
    tags TEXT[],
    page INTEGER,
    page_size INTEGER
)
RETURNS TABLE (id INTEGER, file_name TEXT)
LANGUAGE plpgsql
AS $$
BEGIN
    IF cardinality(tags) = 0 THEN
        RETURN QUERY
        SELECT f.file_id, f.file_name
        FROM file AS f
        WHERE f.active = TRUE
        ORDER BY f.insert_date DESC
        LIMIT page_size
        OFFSET page_size * page;
    ELSE
        RETURN QUERY
        SELECT f.file_id, f.file_name
        FROM file AS f
        JOIN file_tag_file AS tf ON tf.file_id = f.file_id
        JOIN file_tag AS t ON t.tag_name = tf.tag_name
        WHERE t.tag_name = ANY(tags)
          AND f.active = TRUE
        GROUP BY f.file_id, f.file_name, f.insert_date
        HAVING COUNT(DISTINCT t.tag_name) = cardinality(tags)
        ORDER BY f.insert_date DESC
        LIMIT page_size
        OFFSET page_size * page;
    END IF;
END;
$$;

-- Sem paginação
CREATE OR REPLACE FUNCTION search_files_by_tags_all(
    tags TEXT[]
)
RETURNS TABLE (id INTEGER, file_name TEXT)
LANGUAGE plpgsql
AS $$
BEGIN
    IF cardinality(tags) = 0 THEN
        RETURN QUERY
        SELECT f.file_id, f.file_name
        FROM file AS f
        WHERE f.active = TRUE
        ORDER BY f.insert_date DESC;
    ELSE
        RETURN QUERY
        SELECT f.file_id, f.file_name
        FROM file AS f
        JOIN file_tag_file AS tf ON tf.file_id = f.file_id
        JOIN file_tag AS t ON t.tag_name = tf.tag_name
        WHERE t.tag_name = ANY(tags)
          AND f.active = TRUE
        GROUP BY f.file_id, f.file_name, f.insert_date
        HAVING COUNT(DISTINCT t.tag_name) = cardinality(tags)
        ORDER BY f.insert_date DESC;
    END IF;
END;
$$;


CREATE OR REPLACE FUNCTION get_question_answers(p_question_id INTEGER)
RETURNS SETOF answer
LANGUAGE sql
STABLE
AS $$
    SELECT a.*
    FROM answer AS a
    WHERE a.question_id = p_question_id
    ORDER BY a.answer_score DESC NULLS LAST, a.answer_id ASC;
$$;



CREATE OR REPLACE FUNCTION search_file_tags_by_name(search_name TEXT)
RETURNS SETOF file_tag
LANGUAGE sql STABLE AS $$
    SELECT t.* FROM file_tag AS t
    WHERE t.active AND t.tag_name ILIKE '%' || search_name || '%'
    ORDER BY (lower(t.tag_name) = lower(search_name)) DESC,
             (t.tag_name ILIKE search_name || '%') DESC, length(t.tag_name), t.tag_name;
$$;

CREATE OR REPLACE FUNCTION search_question_collections_by_name(search_name TEXT)
RETURNS SETOF question_collection
LANGUAGE sql STABLE AS $$
    SELECT t.* FROM question_collection AS t
    WHERE t.active AND t.tag_name ILIKE '%' || search_name || '%'
    ORDER BY (lower(t.tag_name) = lower(search_name)) DESC,
             (t.tag_name ILIKE search_name || '%') DESC, length(t.tag_name), t.tag_name;
$$;
