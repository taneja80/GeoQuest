"""Deprecated helper — GeoQuest now uses Flask-Migrate (Alembic).

Run:
    flask --app run.py db upgrade
"""

import subprocess
import sys


def run_migration():
    print('Running database migrations via Flask-Migrate...')
    result = subprocess.run([sys.executable, '-m', 'flask', '--app', 'run.py', 'db', 'upgrade'])
    sys.exit(result.returncode)


if __name__ == '__main__':
    run_migration()
