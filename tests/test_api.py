import base64
from app import db
from app.models import User


def basic_header(username, password):
    raw = f'{username}:{password}'.encode()
    return {'Authorization': 'Basic ' + base64.b64encode(raw).decode()}


def get_token(client, username='alice', password='secret'):
    resp = client.post('/api/tokens',
                       headers=basic_header(username, password))
    assert resp.status_code == 200
    return {'Authorization': 'Bearer ' + resp.get_json()['token']}


def test_token_lifecycle(client, users):
    assert client.post('/api/tokens',
                       headers=basic_header('alice', 'bad')).status_code == 401
    auth = get_token(client)
    assert client.get('/api/users/1', headers=auth).status_code == 200
    assert client.delete('/api/tokens', headers=auth).status_code == 204
    assert client.get('/api/users/1', headers=auth).status_code == 401


def test_get_user_and_collections(client, users):
    alice, bob = users
    alice.follow(bob)
    db.session.commit()
    auth = get_token(client)
    data = client.get(f'/api/users/{alice.id}', headers=auth).get_json()
    assert data['username'] == 'alice'
    assert data['following_count'] == 1
    data = client.get('/api/users?per_page=1', headers=auth).get_json()
    assert data['_meta']['total_items'] == 2
    assert data['_links']['next'] is not None
    data = client.get('/api/users?page=2&per_page=1', headers=auth).get_json()
    assert data['_links']['prev'] is not None
    data = client.get(f'/api/users/{bob.id}/followers',
                      headers=auth).get_json()
    assert data['items'][0]['username'] == 'alice'
    data = client.get(f'/api/users/{alice.id}/following',
                      headers=auth).get_json()
    assert data['items'][0]['username'] == 'bob'
    assert client.get('/api/users/999', headers=auth).status_code == 404


def test_create_user(client, users):
    resp = client.post('/api/users', json={'username': 'x'})
    assert resp.status_code == 400
    resp = client.post('/api/users', json={
        'username': 'alice', 'email': 'n@e.com', 'password': 'p'})
    assert resp.get_json()['message'] == 'please use a different username'
    resp = client.post('/api/users', json={
        'username': 'new', 'email': 'alice@example.com', 'password': 'p'})
    assert resp.get_json()['message'] == \
        'please use a different email address'
    resp = client.post('/api/users', json={
        'username': 'new', 'email': 'new@example.com', 'password': 'p'})
    assert resp.status_code == 201
    assert resp.headers['Location'].endswith('/api/users/3')


def test_update_user(client, users):
    alice, bob = users
    auth = get_token(client)
    assert client.put(f'/api/users/{bob.id}', json={},
                      headers=auth).status_code == 403
    resp = client.put(f'/api/users/{alice.id}', json={'username': 'bob'},
                      headers=auth)
    assert resp.status_code == 400
    resp = client.put(f'/api/users/{alice.id}',
                      json={'email': 'bob@example.com'}, headers=auth)
    assert resp.status_code == 400
    resp = client.put(f'/api/users/{alice.id}',
                      json={'about_me': 'updated'}, headers=auth)
    assert resp.get_json()['about_me'] == 'updated'


def test_api_error_handler(client):
    resp = client.get('/api/users/1')
    assert resp.status_code == 401
    assert resp.get_json()['error'] == 'Unauthorized'


def test_user_to_dict_includes_email(app, users):
    with app.test_request_context():
        assert 'email' in users[0].to_dict(include_email=True)
    assert db.session.get(User, users[0].id).check_token('nope') is None
