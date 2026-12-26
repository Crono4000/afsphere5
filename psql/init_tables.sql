-- ==========================================
-- 1. UTILIZADORES, PERMISSÕES E SESSÕES
-- ==========================================
CREATE TABLE IF NOT EXISTS app_user (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(30) NOT NULL,
    hash_password TEXT NOT NULL,
    UNIQUE (username)
);

CREATE TABLE IF NOT EXISTS permission_user (
    permission_id SERIAL PRIMARY KEY,
    permission TEXT,
    user_id INTEGER,
    FOREIGN KEY (user_id)
        REFERENCES app_user(user_id)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS login_session (
    key_login SERIAL PRIMARY KEY,
    session_token VARCHAR(200),
    user_id INTEGER,
    expire_date DATE DEFAULT (CURRENT_DATE + 7),
    FOREIGN KEY (user_id)
        REFERENCES app_user(user_id)
        ON DELETE CASCADE
);

-- ==========================================
-- 2. FICHEIROS E TAGS
-- ==========================================
CREATE TABLE IF NOT EXISTS file (
    file_id SERIAL PRIMARY KEY,
    file_score INT DEFAULT 0,
    file_content OID DEFAULT NULL,
    file_name TEXT,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    active BOOLEAN DEFAULT TRUE
);

-- PK TEXT sem maiúsculas nem espaços (ex.: 'sql_basico', 'backend-api')
CREATE TABLE IF NOT EXISTS file_tag (
    tag_name TEXT PRIMARY KEY
        CHECK (tag_name = LOWER(tag_name) AND tag_name !~ '\s'),
    tag_score INT DEFAULT 0,
    tag_content TEXT DEFAULT NULL,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    active BOOLEAN DEFAULT TRUE
);


CREATE TABLE IF NOT EXISTS question_collection (
    tag_name TEXT PRIMARY KEY
        CHECK (tag_name = LOWER(tag_name) AND tag_name !~ '\s'),
    tag_score INT DEFAULT 0,
    tag_content TEXT DEFAULT NULL,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    active BOOLEAN DEFAULT TRUE
);

-- ==========================================
-- 3. TIPOS DE PERGUNTA, PERGUNTAS E RESPOSTAS
-- ==========================================

CREATE TABLE IF NOT EXISTS question (
    question_id SERIAL PRIMARY KEY,
    question_content TEXT,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    active BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS answer (
    answer_id SERIAL PRIMARY KEY,
    question_id INTEGER NOT NULL,
    user_id INTEGER,
    answer_content TEXT NOT NULL,
    answer_score INTEGER DEFAULT 0,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    active BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (question_id)
        REFERENCES question(question_id)
        ON DELETE CASCADE,
    FOREIGN KEY (user_id)
        REFERENCES app_user(user_id)
        ON DELETE SET NULL
);



-- ==========================================
-- 4. TABELAS DE LIGAÇÃO COM TAGS
-- ==========================================

-- Ligação entre tag e tag (evita auto-relação e duplicados simétricos)

-- Ligação entre tag e question
CREATE TABLE IF NOT EXISTS question_collection_question (
    tag_name TEXT NOT NULL,
    question_id INTEGER NOT NULL,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tag_name, question_id),
    FOREIGN KEY (tag_name)
        REFERENCES question_collection(tag_name)
        ON DELETE CASCADE,
    FOREIGN KEY (question_id)
        REFERENCES question(question_id)
        ON DELETE CASCADE
);

-- Ligação entre tag e file
CREATE TABLE IF NOT EXISTS file_tag_file (
    tag_name TEXT NOT NULL,
    file_id INTEGER NOT NULL,
    insert_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tag_name, file_id),
    FOREIGN KEY (tag_name)
        REFERENCES file_tag(tag_name)
        ON DELETE CASCADE,
    FOREIGN KEY (file_id)
        REFERENCES file(file_id)
        ON DELETE CASCADE
);



-- Also upgrades existing answer tables.
ALTER TABLE answer ADD COLUMN IF NOT EXISTS answer_score INTEGER NOT NULL DEFAULT 0;
