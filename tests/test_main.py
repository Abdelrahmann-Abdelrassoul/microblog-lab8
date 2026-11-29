from unittest.mock import patch, MagicMock
from app import db
from app.models import User, Post, Message


def test_index_requires_login(client):
    resp = client.get('/index')
    assert resp.status_code == 302
    assert '/auth/login' in resp.headers['Location']


def test_index_and_create_post(logged_in):
    assert logged_in.get('/').status_code == 200
    resp = logged_in.post('/index', data={'post': 'Hello world from tests'},
                          follow_redirects=True)
    assert b'Your post is now live!' in resp.data
    post = db.session.scalar(db.select(Post))
    assert post.body == 'Hello world from tests'


def test_post_language_detection_failure(logged_in):
    resp = logged_in.post('/index', data={'post': '12345'},
                          follow_redirects=True)
    assert resp.status_code == 200
    assert db.session.scalar(db.select(Post)).language == ''


def test_explore_and_pagination(app, logged_in):
    app.config['POSTS_PER_PAGE'] = 1
    alice = db.session.scalar(db.select(User).where(User.username == 'alice'))
    for i in range(3):
        db.session.add(Post(body=f'post {i}', author=alice))
    db.session.commit()
    assert logged_in.get('/explore?page=2').status_code == 200
    assert logged_in.get('/index?page=2').status_code == 200
    assert logged_in.get('/user/alice?page=2').status_code == 200


def test_user_profile_and_popup(logged_in):
    assert logged_in.get('/user/bob').status_code == 200
    assert logged_in.get('/user/bob/popup').status_code == 200
    assert logged_in.get('/user/nobody').status_code == 404


def test_edit_profile(logged_in):
    assert logged_in.get('/edit_profile').status_code == 200
    resp = logged_in.post('/edit_profile', data={
        'username': 'alice2', 'about_me': 'hi'}, follow_redirects=True)
    assert b'Your changes have been saved.' in resp.data
    resp = logged_in.post('/edit_profile', data={
        'username': 'bob', 'about_me': 'x'})
    assert b'Please use a different username' in resp.data


def test_follow_and_unfollow(logged_in):
    resp = logged_in.post('/follow/bob', follow_redirects=True)
    assert b'You are following bob!' in resp.data
    resp = logged_in.post('/unfollow/bob', follow_redirects=True)
    assert b'You are not following bob.' in resp.data


def test_follow_edge_cases(logged_in):
    for action in ('follow', 'unfollow'):
        resp = logged_in.post(f'/{action}/ghost', follow_redirects=True)
        assert b'User ghost not found.' in resp.data
        resp = logged_in.post(f'/{action}/alice', follow_redirects=True)
        assert b'You cannot' in resp.data


def test_follow_invalid_form_redirects(app, logged_in):
    with patch('app.main.routes.EmptyForm') as form_cls:
        form_cls.return_value.validate_on_submit.return_value = False
        assert logged_in.post('/follow/bob').status_code == 302
        assert logged_in.post('/unfollow/bob').status_code == 302


def test_translate_endpoint(logged_in):
    with patch('app.main.routes.translate', return_value='Hola') as tr:
        resp = logged_in.post('/translate', json={
            'text': 'Hello', 'source_language': 'en',
            'dest_language': 'es'})
        assert resp.get_json() == {'text': 'Hola'}
        tr.assert_called_once_with('Hello', 'en', 'es')


def test_search(app, logged_in):
    assert logged_in.get('/search').status_code == 302
    with patch.object(Post, 'search', return_value=([], 30)):
        app.config['POSTS_PER_PAGE'] = 10
        resp = logged_in.get('/search?q=hello&page=2')
        assert resp.status_code == 200


def test_send_message_and_messages(logged_in):
    assert logged_in.get('/send_message/bob').status_code == 200
    resp = logged_in.post('/send_message/bob', data={'message': 'hey bob'},
                          follow_redirects=True)
    assert b'Your message has been sent.' in resp.data
    assert db.session.scalar(db.select(Message)).body == 'hey bob'
    assert logged_in.get('/messages').status_code == 200


def test_notifications(logged_in):
    logged_in.post('/send_message/bob', data={'message': 'ping'})
    logged_in.get('/auth/logout')
    logged_in.post('/auth/login', data={'username': 'bob',
                                        'password': 'secret'})
    data = logged_in.get('/notifications').get_json()
    assert data[0]['name'] == 'unread_message_count'
    assert data[0]['data'] == 1


def test_export_posts(app, logged_in):
    job = MagicMock()
    job.get_id.return_value = 'job-1'
    app.task_queue = MagicMock()
    app.task_queue.enqueue.return_value = job
    resp = logged_in.get('/export_posts', follow_redirects=True)
    assert resp.status_code == 200
    resp = logged_in.get('/export_posts', follow_redirects=True)
    assert b'An export task is currently in progress' in resp.data
