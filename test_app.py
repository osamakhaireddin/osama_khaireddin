import io
import os
import tempfile
import unittest
from pathlib import Path

os.environ['ADMIN_EMAIL'] = 'osamakhaireddin009@gmail.com'
os.environ['ADMIN_INITIAL_PASSWORD'] = 'test_admin_pass_123'
tmpdir = tempfile.TemporaryDirectory()
os.environ['DATABASE_PATH'] = str(Path(tmpdir.name) / 'test.db')
os.environ['UPLOAD_FOLDER'] = str(Path(tmpdir.name) / 'uploads')

import app as backend  # noqa: E402


class SecurityAndFunctionalTests(unittest.TestCase):
    def setUp(self):
        backend.init_db()
        self.client = backend.app.test_client()

    def login(self, email, password):
        return self.client.post('/api/auth/login', json={'email': email, 'password': password})

    def logout(self):
        return self.client.post('/api/auth/logout')

    def test_full_security_and_download_flow(self):
        # 1. Public visitor can view posts & settings without login
        r = self.client.get('/api/posts')
        self.assertEqual(r.status_code, 200)
        r = self.client.get('/api/settings')
        self.assertEqual(r.status_code, 200)

        # 2. Normal user registers (attempting role=admin must be ignored!)
        r = self.client.post('/api/auth/register', json={
            'name': 'زائر تجريبي',
            'email': 'member@example.com',
            'password': 'MemberPassword1!',
            'role': 'admin',
        })
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()['user']['role'], 'member')
        member_id = r.get_json()['user']['id']

        # 3. Normal user DENIED from admin APIs
        self.assertEqual(self.client.get('/api/admin/stats').status_code, 403)
        self.assertEqual(self.client.post('/api/admin/posts', data={'title': 'hack', 'section_type': 'article'}).status_code, 403)
        self.assertEqual(self.client.put('/api/admin/settings', json={'site_name': 'hacked'}).status_code, 403)
        self.logout()

        # 4. Admin logs in & creates allowed + blocked download posts
        r = self.login('osamakhaireddin009@gmail.com', 'test_admin_pass_123')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['user']['role'], 'admin')

        # Upload valid text file (allowed download)
        r_ok = self.client.post('/api/admin/posts', data={
            'title': 'ملف متاح للتحميل',
            'section_type': 'file',
            'allow_download': 'true',
            'status': 'published',
            'file': (io.BytesIO(b'Hello Osama'), 'sample.txt'),
        }, content_type='multipart/form-data')
        self.assertEqual(r_ok.status_code, 201)
        ok_id = r_ok.get_json()['id']

        # Upload valid text file (BLOCKED download)
        r_block = self.client.post('/api/admin/posts', data={
            'title': 'ملف محمي من التحميل',
            'section_type': 'file',
            'allow_download': 'false',
            'status': 'published',
            'file': (io.BytesIO(b'Protected content'), 'secret.txt'),
        }, content_type='multipart/form-data')
        self.assertEqual(r_block.status_code, 201)
        block_id = r_block.get_json()['id']

        # Reject malicious extension
        r_bad = self.client.post('/api/admin/posts', data={
            'title': 'ملف خبيث',
            'section_type': 'file',
            'file': (io.BytesIO(b'<?php echo 1; ?>'), 'evil.php'),
        }, content_type='multipart/form-data')
        self.assertEqual(r_bad.status_code, 400)

        # Public settings update persists
        r_set = self.client.put('/api/admin/settings', json={'primary_color': '#E5C458'})
        self.assertEqual(r_set.status_code, 200)
        self.assertEqual(r_set.get_json()['primary_color'], '#E5C458')

        # Admin cannot ban self
        admin_id = self.client.get('/api/auth/me').get_json()['user']['id']
        self.assertEqual(self.client.post(f'/api/admin/users/{admin_id}/ban').status_code, 403)

        # Admin bans member -> revokes member sessions
        self.assertEqual(self.client.post(f'/api/admin/users/{member_id}/ban', json={'reason': 'test'}).status_code, 200)
        self.logout()

        # Visitor downloads allowed file -> 200, blocked file -> 403
        dl_ok = self.client.get(f'/api/posts/{ok_id}/download')
        self.assertEqual(dl_ok.status_code, 200)
        self.assertIn('attachment', dl_ok.headers.get('Content-Disposition', ''))
        dl_block = self.client.get(f'/api/posts/{block_id}/download')
        self.assertEqual(dl_block.status_code, 403)

        # Banned member cannot login
        self.assertEqual(self.login('member@example.com', 'MemberPassword1!').status_code, 403)


if __name__ == '__main__':
    unittest.main()
