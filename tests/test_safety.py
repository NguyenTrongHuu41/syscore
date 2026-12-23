import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import main
from app import backup


class SafetyTests(unittest.TestCase):
    def test_test_mode_ignores_external_database_and_keys(self):
        names = ('DATABASE_URL', 'ADMIN_DATABASE_URL', 'ENC_KEY', 'JWT_SECRET', 'APP_DB_PASSWORD', 'BACKUP_DIR')
        with (patch.dict(os.environ, dict.fromkeys(names, 'external')),
              patch.object(sys, 'argv', ['main.py', '--test']),
              patch.object(main, 'load_env') as load,
              patch.object(main, 'ensure_deps') as deps,
              patch.object(main, 'start_database', side_effect=SystemExit) as start):
            with self.assertRaises(SystemExit):
                main.main()
            load.assert_not_called()
            deps.assert_called_once_with(need_embedded=True)
            start.assert_called_once_with(os.path.join(main.DATA, 'test'))
            self.assertFalse(set(names).intersection(os.environ))

    def test_restore_failure_is_not_success(self):
        result = subprocess.CompletedProcess([], 1, stderr='restore failed')
        with patch.object(backup, 'pg_bin', return_value='pg_restore'), patch.object(subprocess, 'run', return_value=result) as run:
            with self.assertRaisesRegex(RuntimeError, 'restore failed'):
                backup.restore('dbname=test', 'sample.dump')
            self.assertIn('--single-transaction', run.call_args.args[0])

    def test_failed_verification_drops_temporary_database(self):
        with (patch.object(backup.psycopg, 'connect') as connect,
              patch.object(backup, 'pg_bin', return_value='pg_restore'),
              patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, stderr='incomplete'))):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                backup.verify_restore('dbname=test', 'sample.dump')
            commands = connect.return_value.__enter__.return_value.execute.call_args_list
            self.assertEqual(len(commands), 2)
            self.assertIn('DROP DATABASE', commands[-1].args[0])
