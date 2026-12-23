import os
from datetime import datetime, timedelta, timezone
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect

from config import get_config

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def create_app(config_class=None):
    app = Flask(__name__)

    if config_class is None:
        config_class = get_config()

    if hasattr(config_class, 'validate'):
        config_class.validate()

    app.config.from_object(config_class)

    # Extra guard: never allow empty/known-insecure SECRET_KEY outside testing/debug
    if not app.config.get('TESTING') and not app.config.get('DEBUG'):
        key = (app.config.get('SECRET_KEY') or '').strip()
        if not key or key == 'a_very_secret_key_for_dev' or len(key) < 16:
            raise RuntimeError(
                'A strong SECRET_KEY (>= 16 chars) must be configured in production.'
            )

    try:
        os.makedirs(app.instance_path, exist_ok=True)
        data_dir = os.path.join(app.root_path, '..', 'data')
        os.makedirs(data_dir, exist_ok=True)
    except OSError:
        pass

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    from app.routes import main_bp
    app.register_blueprint(main_bp)

    migrations_dir = os.path.join(app.root_path, '..', 'migrations')
    with app.app_context():
        from . import models  # noqa: F401
        if app.config.get('TESTING') or not os.path.exists(migrations_dir):
            db.create_all()

    _auto_update_if_stale(app)

    return app


def _auto_update_if_stale(app):
    """Update country data on startup if the DB is empty or data is older than 24 hours."""
    if app.config.get('TESTING') or not app.config.get('AUTO_UPDATE_DATA', True):
        return

    stamp_file = os.path.join(app.instance_path, '.last_data_update')
    needs_update = False

    with app.app_context():
        from sqlalchemy import inspect
        from .models import Country
        if not inspect(db.engine).has_table('country'):
            return
        if Country.query.count() == 0:
            needs_update = True

    if not needs_update:
        if not os.path.exists(stamp_file):
            needs_update = True
        else:
            try:
                raw = open(stamp_file, encoding='utf-8').read().strip()
                last = datetime.fromisoformat(raw)
                if last.tzinfo is not None:
                    last = last.astimezone(timezone.utc).replace(tzinfo=None)
                if _utcnow() - last > timedelta(hours=24):
                    needs_update = True
            except (ValueError, OSError):
                needs_update = True

    if needs_update:
        try:
            from .data_updater import update_all_data
            from .models import Country
            app.logger.info('Data is stale or missing — running auto-update...')
            with app.app_context():
                ok = update_all_data()
                count = Country.query.count()
            if ok and count > 0:
                with open(stamp_file, 'w', encoding='utf-8') as f:
                    f.write(_utcnow().isoformat())
                app.logger.info('Auto-update complete (%d countries).', count)
            else:
                app.logger.warning(
                    'Auto-update did not complete cleanly (ok=%s, countries=%d); '
                    'will retry on next startup.', ok, count
                )
        except Exception as e:
            app.logger.error('Auto-update failed: %s', e)
