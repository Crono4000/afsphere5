import unittest
from unittest.mock import MagicMock, patch

from afsphere.AfsphereDB import AfsphereDB
from afsphere.FlaskApp import app, accesses, blacklist


class DatabaseTests(unittest.TestCase):
    def test_connection_options(self):
        with patch('afsphere.AfsphereDB.psycopg.connect') as connect:
            connect.return_value.closed = False
            db = AfsphereDB('dbname=test', autocommit=True)
            self.assertIs(db.conn, db.conn)
            connect.assert_called_once_with('dbname=test', autocommit=True)

    def test_finishing_unused_database_does_not_connect(self):
        with patch('afsphere.AfsphereDB.psycopg.connect') as connect:
            db = AfsphereDB('')
            db.commit()
            db.rollback()
            db.close()
            connect.assert_not_called()

    def test_context_commits_or_rolls_back_and_closes(self):
        for failure in (False, True):
            with self.subTest(failure=failure):
                db = AfsphereDB('')
                conn = db._conn = MagicMock(closed=False)
                try:
                    with db:
                        if failure:
                            raise ValueError('failure')
                except ValueError:
                    pass
                (conn.rollback if failure else conn.commit).assert_called_once()
                conn.close.assert_called_once()

    def test_commit_failure_still_closes(self):
        db = AfsphereDB('')
        db._conn = MagicMock(closed=False)
        db._conn.commit.side_effect = RuntimeError('commit failed')
        with self.assertRaises(RuntimeError):
            with db:
                pass
        db._conn.close.assert_called_once()

    def test_insert_uses_database_timestamp_default(self):
        db = AfsphereDB('')
        db._conn = MagicMock(closed=False)
        cursor = db._conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {'question_id': 1}
        self.assertEqual(db.insert_question('hello'), {'question_id': 1})
        query, params = cursor.execute.call_args_list[0].args
        self.assertNotIn('insert_date', query.as_string())
        self.assertEqual(params, ('hello', True))

    def test_label_groups_use_separate_tables(self):
        db = AfsphereDB('')
        db._conn = MagicMock(closed=False)
        cursor = db._conn.cursor.return_value.__enter__.return_value
        for kind, table in [('file-tags', 'file_tag'), ('question-collections', 'question_collection')]:
            db.save_label(kind, 'python', 'content')
            query, params = cursor.execute.call_args.args
            self.assertIn('"' + table + '"', query.as_string())
            self.assertEqual(params, ('python', 'content'))

    def test_oid_ranges_and_bytes(self):
        db = AfsphereDB('')
        db._conn = MagicMock(closed=False)
        cursor = db._conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (b'abc',)
        self.assertEqual(db.read_oid(42, offset=1), b'bc')
        self.assertEqual(db.read_oid(42, length=3), b'abc')
        self.assertEqual(cursor.execute.call_args.args[1], (42, 0, 3))
        for call in (lambda: db.read_oid(42, -1), lambda: db.read_oid(42, length=-1),
                     lambda: db.write_oid(42, b'x', -1)):
            with self.assertRaises(ValueError):
                call()


class ApiTests(unittest.TestCase):
    def setUp(self):
        accesses.clear()
        blacklist.clear()
        self.patch = patch('afsphere.FlaskApp.AfsphereDB')
        self.factory = self.patch.start()
        self.addCleanup(self.patch.stop)
        self.db = self.factory.return_value
        self.db.login_user.return_value = 'token'
        self.db.check_login_session.return_value = True
        self.app = app
        self.app.config.update(TESTING=True, DATABASE_URL='dbname=test')
        self.client = self.app.test_client()

    def test_login_cookie_authenticates_next_request(self):
        response = self.client.post('/api/login', json={'username': 'ana', 'password': 'secret'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('HttpOnly', response.headers['Set-Cookie'])
        self.db.search_labels.return_value = []
        self.assertEqual(self.client.get('/api/labels/file-tags').status_code, 200)
        self.db.check_login_session.assert_called_with('token')
        self.assertEqual(self.db.commit.call_count, 2)
        self.assertEqual(self.db.close.call_count, 2)
        self.assertEqual(self.factory.call_count, 2)

    def test_missing_or_invalid_session(self):
        self.assertEqual(self.client.get('/api/labels/file-tags').status_code, 302)
        self.factory.assert_not_called()
        self.client.set_cookie('login_key', 'expired')
        self.db.check_login_session.return_value = False
        self.assertEqual(self.client.get('/api/labels/file-tags').status_code, 302)
        self.db.commit.assert_called_once()

    def test_limit_blocks_current_and_future_requests(self):
        with patch('afsphere.FlaskApp.access_limit', 3):
            for _ in range(2):
                response = self.client.post('/api/login', json={})
                self.assertEqual(response.status_code, 400)
            response = self.client.post('/api/login', json={})
            self.assertEqual(response.json, {'error': 'blocked'})
            self.assertEqual(response.status_code, 401)
            self.assertEqual(accesses['127.0.0.1'], 3)
            self.assertIn('127.0.0.1', blacklist)
            self.db.reset_mock()
            self.client.set_cookie('login_key', 'valid')
            self.assertEqual(self.client.get('/api/labels/file-tags').json, {'error': 'blocked'})
            self.db.check_login_session.assert_not_called()
            self.assertEqual(accesses['127.0.0.1'], 3)

    def test_valid_session_does_not_increase_counter(self):
        accesses['127.0.0.1'] = 2
        self.client.set_cookie('login_key', 'valid')
        self.db.search_labels.return_value = []
        self.assertEqual(self.client.get('/api/labels/file-tags').status_code, 200)
        self.assertEqual(accesses['127.0.0.1'], 2)

    def test_invalid_key_counts_and_ips_are_independent(self):
        self.client.set_cookie('login_key', 'invalid')
        self.db.check_login_session.return_value = False
        with patch('afsphere.FlaskApp.access_limit', 2):
            for _ in range(2):
                self.client.get('/api/labels/file-tags', headers={'X-Real-IP': '192.0.2.1'})
            self.assertIn('192.0.2.1', blacklist)
            response = self.client.get('/api/labels/file-tags', headers={'X-Real-IP': '192.0.2.2'})
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.location, '/login')
            self.assertEqual(accesses['192.0.2.2'], 1)
            self.assertNotIn('192.0.2.2', blacklist)

    def test_pages_and_public_assets(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/login')
        self.assertEqual(self.client.get('/login').status_code, 200)
        before = dict(accesses)
        response = self.client.get('/static/style.css')
        self.assertEqual(response.status_code, 200)
        response.close()
        self.assertEqual(accesses, before)
        self.client.set_cookie('login_key', 'valid')
        for path in ('/', '/questions', '/questions/new'):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn('text/html', response.content_type)
        self.assertIn(b'Question collections', self.client.get('/questions/new').data)

    def test_question_associations_and_validation(self):
        self.client.set_cookie('login_key', 'valid')
        self.db.insert_question.return_value = {'question_id': 9}
        response = self.client.post('/api/question', json={
            'question': 'Why?', 'tags': ['Python', 'python', 'sql']})
        self.assertEqual(response.status_code, 201)
        self.db.insert_question.assert_called_once_with(
            question_content='Why?', tags=['python', 'sql'])
        self.db.reset_mock()
        for fields in ({'tags': 'bad'}, {'tags': ['two words']},
                       {'tags': [3]}, {'tags': ['']}):
            response = self.client.post('/api/question', json={'question': 'Why?', **fields})
            self.assertEqual(response.status_code, 400)
        self.db.insert_question.assert_not_called()

    def test_association_error_aborts_transaction(self):
        db = AfsphereDB('')
        db._conn = MagicMock(closed=False)
        cursor = db.conn.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = RuntimeError('link failed')
        with patch.object(db, '_insert', return_value={'question_id': 9}):
            with self.assertRaises(RuntimeError):
                db.insert_question('Why?', tags=['existing'])
        transaction = db.conn.transaction.return_value
        self.assertIs(transaction.__exit__.call_args.args[0], RuntimeError)

    def test_invalid_login(self):
        for body in ([], {'username': 1}, {'username': 'ana', 'password': []}):
            self.assertEqual(self.client.post('/api/login', json=body).status_code, 400)
        self.db.reset_mock()
        self.db.login_user.return_value = None
        self.assertEqual(self.client.post('/api/login', json={'username': 'ana', 'password': 'bad'}).status_code, 401)
        self.db.rollback.assert_called_once()

    def test_pagination_validation(self):
        self.client.set_cookie('login_key', 'token')
        for query in ('page=x', 'page=-1', 'page_size=0', 'page_size=101'):
            self.assertEqual(self.client.get('/api/search_files_paginated?' + query).status_code, 400)
        self.db.search_files_by_tags_paginated.assert_not_called()

    def test_question_and_search(self):
        self.client.set_cookie('login_key', 'token')
        self.db.insert_question.return_value = {'question_id': 7}
        response = self.client.post('/api/question', json={'question': 'Why?'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json, {'question_id': 7})
        self.db.search_questions_by_tags_paginated.return_value = []
        self.client.get('/api/search_questions_paginated?tags=a++a+b&page=2')
        self.db.search_questions_by_tags_paginated.assert_called_once_with(['a', 'b'], 2, 32)

    def test_http_errors_are_json(self):
        response = self.client.get('/does-not-exist')
        self.assertEqual(response.status_code, 404)
        self.assertIn('error', response.json)
        response = self.client.get('/api/login')
        self.assertEqual(response.status_code, 405)
        self.assertIn('POST', response.headers['Allow'])
        self.assertIn('error', response.json)

    def test_exception_closes_connection_without_commit(self):
        self.client.set_cookie('login_key', 'token')
        self.db.insert_question.side_effect = RuntimeError('database failure')
        with self.assertRaises(RuntimeError):
            self.client.post('/api/question', json={'question': 'Why?'})
        self.db.commit.assert_not_called()
        self.db.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
