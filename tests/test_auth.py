from unittest.mock import patch
from app import db
from app.models import User
from tests.conftest import make_user


def test_login_page_renders(client):
    resp = client.get('/auth/login')
    assert resp.status_code == 200
    assert b'Sign In' in resp.data


def test_login_success_redirects_to_index(client, users):
    resp = client.post('/auth/login', data={'username': 'alice',
                                            'password': 'secret'})
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/index')


def test_login_respects_safe_next_page(client, users):
    resp = client.post('/auth/login?next=/explore',
                       data={'username': 'alice', 'password': 'secret'})
    assert resp.headers['Location'].endswith('/explore')


def test_login_ignores_external_next_page(client, users):
    resp = client.post('/auth/login?next=http://evil.com/',
                       data={'username': 'alice', 'password': 'secret'})
    assert 'evil.com' not in resp.headers['Location']


def test_login_wrong_password(client, users):
    resp = client.post('/auth/login', data={'username': 'alice',
                                            'password': 'wrong'},
                       follow_redirects=True)
    assert b'Invalid username or password' in resp.data


def test_authenticated_user_redirected_from_auth_pages(logged_in):
    for url in ('/auth/login', '/auth/register',
                '/auth/reset_password_request', '/auth/reset_password/x'):
        resp = logged_in.get(url)
        assert resp.status_code == 302


def test_logout(logged_in):
    resp = logged_in.get('/auth/logout')
    assert resp.status_code == 302
    assert logged_in.get('/index').status_code == 302


def test_register_page_and_new_user(client, app):
    assert client.get('/auth/register').status_code == 200
    resp = client.post('/auth/register', data={
        'username': 'carol', 'email': 'carol@example.com',
        'password': 'pw', 'password2': 'pw'}, follow_redirects=True)
    assert b'Congratulations' in resp.data
    assert db.session.scalar(
        db.select(User).where(User.username == 'carol')) is not None


def test_register_rejects_duplicates(client, users):
    resp = client.post('/auth/register', data={
        'username': 'alice', 'email': 'alice@example.com',
        'password': 'pw', 'password2': 'pw'})
    assert resp.status_code == 200
    assert b'Please use a different username' in resp.data
    assert b'Please use a different email address' in resp.data


def test_reset_password_request(client, users):
    assert client.get('/auth/reset_password_request').status_code == 200
    with patch('app.auth.routes.send_password_reset_email') as send:
        resp = client.post('/auth/reset_password_request',
                           data={'email': 'alice@example.com'})
        assert resp.status_code == 302
        send.assert_called_once()


def test_reset_password_flow(client, users):
    alice = users[0]
    token = alice.get_reset_password_token()
    assert client.get('/auth/reset_password/' + token).status_code == 200
    resp = client.post('/auth/reset_password/' + token,
                       data={'password': 'newpw', 'password2': 'newpw'})
    assert resp.status_code == 302
    assert db.session.get(User, alice.id).check_password('newpw')


def test_reset_password_bad_token(client):
    resp = client.get('/auth/reset_password/bad-token')
    assert resp.status_code == 302


def test_send_password_reset_email(app):
    user = make_user('dave')
    with patch('app.auth.email.send_email') as send, \
            app.test_request_context():
        from app.auth.email import send_password_reset_email
        send_password_reset_email(user)
        args, kwargs = send.call_args
        assert kwargs['recipients'] == ['dave@example.com']
