from unittest.mock import patch, MagicMock
from datetime import datetime, timezone
import importlib


def test_export_posts_task(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'sqlite://')
    import config
    importlib.reload(config)
    tasks = importlib.import_module('app.tasks')
    from app import db
    from app.models import User, Post, Task
    db.create_all()
    user = User(username='gina', email='gina@example.com')
    db.session.add(user)
    db.session.add(Post(body='p1', author=user,
                        timestamp=datetime.now(timezone.utc)))
    db.session.add(Task(id='job-9', name='export_posts',
                        description='d', user=user))
    db.session.commit()
    job = MagicMock(meta={})
    job.get_id.return_value = 'job-9'
    with patch.object(tasks, 'get_current_job', return_value=job), \
            patch.object(tasks.time, 'sleep'), \
            patch.object(tasks, 'send_email') as send:
        tasks.export_posts(user.id)
        send.assert_called_once()
    assert db.session.get(Task, 'job-9').complete is True
    with patch.object(tasks, 'get_current_job', return_value=None):
        tasks.export_posts(9999)
    db.drop_all()
