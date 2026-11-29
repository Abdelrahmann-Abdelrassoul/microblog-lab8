import os
import pytest

os.environ.setdefault('DATABASE_URL', 'sqlite://')

from app import create_app, db  # noqa: E402
from app.models import User  # noqa: E402
from config import Config  # noqa: E402


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    ELASTICSEARCH_URL = None
    MAIL_SUPPRESS_SEND = True
    SERVER_NAME = None


@pytest.fixture
def app():
    app = create_app(TestConfig)
    ctx = app.app_context()
    ctx.push()
    db.create_all()
    yield app
    db.session.remove()
    db.drop_all()
    ctx.pop()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(username, password='secret', email=None):
    user = User(username=username, email=email or f'{username}@example.com')
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def users(app):
    return make_user('alice'), make_user('bob')


@pytest.fixture
def logged_in(client, users):
    client.post('/auth/login', data={'username': 'alice',
                                     'password': 'secret'})
    return client
