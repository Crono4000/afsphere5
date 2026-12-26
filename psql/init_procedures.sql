CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE OR REPLACE PROCEDURE insert_new_user(userr VARCHAR(30), password TEXT)
LANGUAGE plpgsql
AS $$
BEGIN
	INSERT INTO app_user(username, hash_password) VALUES (userr, crypt(password, gen_salt('bf', 12)));
END;
$$;
