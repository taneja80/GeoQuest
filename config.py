import os
import secrets
import warnings
from dotenv import load_dotenv

load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))

KNOWN_INSECURE_KEYS = {
    '',
    'a_very_secret_key_for_dev',
    'change-me',
    'dev',
    'secret',
}


class BaseConfig:
    SECRET_KEY = os.environ.get('SECRET_KEY') or ''
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or (
        'sqlite:///' + os.path.join(basedir, 'instance', 'geography.db')
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    COUNTRIES_DATA_URL = 'https://raw.githubusercontent.com/mledoze/countries/master/countries.json'
    REST_COUNTRIES_API_URL = COUNTRIES_DATA_URL
    WORLD_BANK_API_BASE = 'https://api.worldbank.org/v2'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    WTF_CSRF_TIME_LIMIT = 3600
    AUTO_UPDATE_DATA = os.environ.get('AUTO_UPDATE_DATA', '1') == '1'
    RATE_LIMIT_ENABLED = True


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    SESSION_COOKIE_SECURE = False
    SECRET_KEY = BaseConfig.SECRET_KEY or secrets.token_hex(32)

    @classmethod
    def validate(cls):
        if not (os.environ.get('SECRET_KEY') or '').strip():
            warnings.warn(
                'SECRET_KEY not set; using an ephemeral random key for development.',
                RuntimeWarning,
                stacklevel=2,
            )


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = True

    @classmethod
    def validate(cls):
        key = (os.environ.get('SECRET_KEY') or cls.SECRET_KEY or '').strip()
        if key in KNOWN_INSECURE_KEYS or len(key) < 16:
            raise RuntimeError(
                'ProductionConfig requires a strong SECRET_KEY environment variable '
                '(at least 16 characters, not a known default).'
            )
        cls.SECRET_KEY = key


class TestConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SECRET_KEY = 'test-secret-key-for-unit-tests'
    WTF_CSRF_ENABLED = False
    AUTO_UPDATE_DATA = False
    SESSION_COOKIE_SECURE = False
    RATE_LIMIT_ENABLED = False


def get_config(env_name=None):
    env = (env_name or os.environ.get('GEOQUEST_ENV') or os.environ.get('FLASK_ENV') or 'development').lower()
    if env in ('prod', 'production'):
        return ProductionConfig
    if env in ('test', 'testing'):
        return TestConfig
    return DevelopmentConfig


# Backward-compatible alias
Config = get_config()
