from unittest.mock import patch, MagicMock
import pytest
import redis
from flask import abort
from app import db, create_app
from app.models import Post
from app import search as search_mod
from app.translate import translate
from app.email import send_email, send_async_email
from tests.conftest import TestConfig, make_user


def test_404_html_and_json(client):
    resp = client.get('/does-not-exist')
    assert resp.status_code == 404
    assert b'Not Found' in resp.data or b'not found' in resp.data.lower()
    resp = client.get('/does-not-exist',
                      headers={'Accept': 'application/json'})
    assert resp.get_json()['error'] == 'Not Found'


def test_500_html_and_json(app, client):
    app.config['PROPAGATE_EXCEPTIONS'] = False

    @app.route('/boom')
    def boom():
        abort(500)

    resp = client.get('/boom')
    assert resp.status_code == 500
    resp = client.get('/boom', headers={'Accept': 'application/json'})
    assert resp.get_json()['error'] == 'Internal Server Error'


def test_translate_not_configured(app):
    app.config['MS_TRANSLATOR_KEY'] = None
    with app.test_request_context():
        assert 'not configured' in translate('hi', 'en', 'es')


def test_translate_success_and_failure(app):
    app.config['MS_TRANSLATOR_KEY'] = 'key'
    ok = MagicMock(status_code=200)
    ok.json.return_value = [{'translations': [{'text': 'hola'}]}]
    with patch('app.translate.requests.post', return_value=ok), \
            app.test_request_context():
        assert translate('hi', 'en', 'es') == 'hola'
    with patch('app.translate.requests.post',
               return_value=MagicMock(status_code=500)), \
            app.test_request_context():
        assert 'failed' in translate('hi', 'en', 'es')


def test_search_without_elasticsearch(app):
    assert search_mod.query_index('posts', 'x', 1, 10) == ([], 0)
    assert search_mod.add_to_index('posts', None) is None
    assert search_mod.remove_from_index('posts', None) is None


def test_search_with_elasticsearch(app):
    es = MagicMock()
    es.search.return_value = {'hits': {'hits': [{'_id': '1'}],
                                       'total': {'value': 1}}}
    app.elasticsearch = es
    user = make_user('erin')
    post = Post(body='indexed', author=user)
    db.session.add(post)
    db.session.commit()
    es.index.assert_called()
    results, total = Post.search('indexed', 1, 10)
    assert total == 1 and list(results)[0].body == 'indexed'
    es.search.return_value = {'hits': {'hits': [], 'total': {'value': 0}}}
    assert Post.search('none', 1, 10) == ([], 0)
    Post.reindex()
    db.session.delete(post)
    db.session.commit()
    es.delete.assert_called()


def test_send_email_sync_and_async(app):
    with patch('app.email.mail.send') as send:
        send_email('s', 'a@x.com', ['b@x.com'], 't', '<p>h</p>',
                   attachments=[('f.json', 'application/json', '{}')],
                   sync=True)
        send.assert_called_once()
    with patch('app.email.Thread') as thread:
        send_email('s', 'a@x.com', ['b@x.com'], 't', '<p>h</p>')
        thread.return_value.start.assert_called_once()
    with patch('app.email.mail.send') as send:
        send_async_email(app, MagicMock())
        send.assert_called_once()


def test_cli_translate_commands(app):
    runner = app.test_cli_runner()
    with patch('app.cli.os.system', return_value=0), \
            patch('app.cli.os.remove'):
        for args in (['translate', 'init', 'fr'], ['translate', 'update'],
                     ['translate', 'compile']):
            assert runner.invoke(args=args).exit_code == 0
    with patch('app.cli.os.system', return_value=1):
        for args in (['translate', 'init', 'fr'], ['translate', 'update'],
                     ['translate', 'compile']):
            result = runner.invoke(args=args)
            assert isinstance(result.exception, RuntimeError)


@pytest.mark.parametrize('stdout', [True, False])
def test_production_logging_setup(tmp_path, monkeypatch, stdout):
    monkeypatch.chdir(tmp_path)

    class ProdConfig(TestConfig):
        TESTING = False
        MAIL_SERVER = 'localhost'
        MAIL_USERNAME = 'user'
        MAIL_PASSWORD = 'pw'
        MAIL_USE_TLS = True
        LOG_TO_STDOUT = stdout

    app = create_app(ProdConfig)
    assert app.logger.handlers


def test_task_model_helpers(app):
    from app.models import Task
    user = make_user('frank')
    task = Task(id='t1', name='export_posts', description='d', user=user)
    db.session.add(task)
    db.session.commit()
    with patch('app.models.rq.job.Job.fetch',
               side_effect=redis.exceptions.ConnectionError('no redis')):
        assert task.get_rq_job() is None
        assert task.get_progress() == 100
    job = MagicMock(meta={'progress': 40})
    with patch('app.models.rq.job.Job.fetch', return_value=job):
        assert task.get_progress() == 40
    assert user.get_tasks_in_progress()
