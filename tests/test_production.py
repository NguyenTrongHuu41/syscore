import os
import re
import secrets
import sys
import unittest
from unittest.mock import MagicMock, patch

import main
from app import dbinit


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(APP_ENV='production', DATABASE_URL='postgresql://vt_app@db.invalid/vantai?sslmode=verify-full',
                        JWT_SECRET=secrets.token_hex(32), ENC_KEY=secrets.token_hex(32), APP_DB_PASSWORD=secrets.token_hex(32))

    def test_fail_closed_before_startup(self):
        for override, args in [*(({k: ''}, []) for k in self.env),
                               ({'JWT_SECRET': self.env['ENC_KEY']}, []),
                               ({'APP_DB_PASSWORD': 'x' * 64}, []),
                               ({'DATABASE_URL': self.env['DATABASE_URL'].replace('verify-full', 'require')}, []),
                               ({'DATABASE_URL': self.env['DATABASE_URL'].replace('vt_app', 'owner')}, []),
                               ({}, ['--reset-db']), ({}, ['--restore', 'sample.dump']), ({}, ['--migrate'])]:
            with (self.subTest(keys=override.keys(), args=args), patch.dict(os.environ, self.env | override, clear=True),
                  patch.object(sys, 'argv', ['main.py', *args]), patch.object(main, 'load_env'),
                  patch.object(main, 'ensure_deps') as install, patch.object(main, 'start_database') as start):
                with self.assertRaises(SystemExit):
                    main.main()
                install.assert_not_called()
                start.assert_not_called()

    def test_migrate_only_uses_owner_and_does_not_start_runtime(self):
        env = dict(APP_ENV='production', DATABASE_URL=f'postgresql://owner:{secrets.token_hex(32)}@db.invalid/vantai?sslmode=verify-full')
        with (patch.dict(os.environ, env, clear=True), patch.object(main, 'load_env'),
              patch.object(sys, 'argv', ['main.py', '--migrate']), patch.object(dbinit, 'init_db') as init,
              patch.object(dbinit, 'set_app_password') as alter, patch.object(dbinit, 'encrypt_existing') as encrypt):
            main.main()
            init.assert_called_once_with(env['DATABASE_URL'], production=True, log=main.say)
            alter.assert_not_called()
            encrypt.assert_not_called()

    def test_test_mode_overrides_uploads(self):
        with (patch.dict(os.environ, self.env | {'UPLOAD_DIR': 'external'}), patch.object(sys, 'argv', ['main.py', '--test']),
              patch.object(main, 'ensure_deps'), patch.object(main, 'start_database', side_effect=SystemExit)):
            with self.assertRaises(SystemExit):
                main.main()
            self.assertEqual(os.environ['UPLOAD_DIR'], os.path.join(main.DATA, 'test', 'uploads'))

    def test_only_global_catalog_is_seeded(self):
        sql = '\n'.join(text for _, text in dbinit._base_scripts(True))
        tables = {name.lower() for name in re.findall(r'^INSERT INTO (\w+)', sql, re.I | re.M)}
        self.assertEqual(tables, {'status_transitions', 'indicator_catalog', 'roles', 'role_permissions', 'license_classes', 'capabilities'})
        self.assertIn("'ADMIN'", sql)
        self.assertNotIn('Demo@123', sql)
        demo = dict(dbinit._base_scripts(False))
        self.assertIn('INSERT INTO Users', demo['05_seed_demo.sql'])
        self.assertIn('INSERT INTO Tenants', demo['06_tenancy.sql'])

    def test_upgrade_locks_before_probe_and_rolls_back_on_error(self):
        with (patch.object(dbinit.psycopg, 'connect') as connect,
              patch.object(dbinit, '_base_scripts') as seed, patch.object(dbinit, 'apply_migrations', side_effect=ValueError)):
            cm = connect.return_value
            conn = cm.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = (True,)
            with self.assertRaises(ValueError):
                dbinit.init_db('mock')
            connect.assert_called_once_with('mock', autocommit=False)
            calls = [call.args[0] for call in conn.execute.call_args_list]
            self.assertLess(next(i for i, sql in enumerate(calls) if 'pg_advisory_xact_lock' in sql),
                            next(i for i, sql in enumerate(calls) if 'to_regclass' in sql))
            seed.assert_not_called()
            conn.commit.assert_not_called()
            self.assertIs(cm.__exit__.call_args.args[0], ValueError)

    def test_rejects_seeded_accounts_even_after_tenant_rename(self):
        conn = MagicMock()
        conn.execute.return_value.fetchall.return_value = [(42,)]
        conn.execute.return_value.fetchone.side_effect = [(False,), (True,), (True,)]
        with self.assertRaisesRegex(RuntimeError, 'tài khoản mẫu'):
            dbinit.check_production(conn)

    def test_rejects_existing_demo_and_privileged_runtime_role(self):
        for values in [(True,), (False, False)]:
            conn = MagicMock()
            conn.execute.return_value.fetchone.side_effect = [(v,) for v in values]
            with self.assertRaises(RuntimeError):
                dbinit.check_production(conn)
