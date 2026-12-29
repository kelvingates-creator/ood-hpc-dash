"""Run the dashboard as a public demo with made-up data."""
import os
import secrets
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT.parent)

from demo import data  # noqa: E402

home = Path(tempfile.mkdtemp(prefix='hpc-demo-')).resolve()
paths = data.build(home)
os.environ.update({
    'USER': 'demo',
    'HOME': str(home),
    'GIT_TERMINAL_PROMPT': '0',
    'OOD_HPC_DASH_SPIDER_CACHE': str(paths['spider']),
    'OOD_HPC_DASH_PROJECT_ROOTS': str(home),
    'OOD_HPC_DASH_EDITOR_ROOTS': str(home),
})

import utils  # noqa: E402

utils.SETTINGS_FILE = paths['settings']

from flask import abort, flash, redirect, render_template, request, url_for  # noqa: E402
from jinja2 import ChoiceLoader, FileSystemLoader  # noqa: E402

from app import create_app  # noqa: E402
from blueprints import jobs  # noqa: E402
from blueprints.modules import _preload_modules_cache  # noqa: E402

for name in ('sinfo', 'squeue', 'sacct', 'seff'):
    getattr(jobs, f'{name.upper()}_PATHS')[:] = [str(ROOT / 'commands' / name)]

BANNER = (
    '<div class="text-center small py-1 bg-dark text-white">'
    'Demo with made-up data. Not connected to a cluster.</div>'
)

application = create_app({
    'SECRET_KEY': os.environ.get('SECRET_KEY') or secrets.token_urlsafe(48),
    'START_BACKGROUND_THREADS': False,
})
application.jinja_loader = ChoiceLoader([
    application.jinja_loader,
    FileSystemLoader(str(ROOT / 'templates')),
])


def _limit_public_access():
    """Block everything that could read or change files on the server."""
    endpoint = request.endpoint or ''
    if endpoint.startswith('flaskcode.') or request.path.startswith('/flaskcode'):
        abort(404)
    if endpoint.startswith('editor.'):
        return render_template('editor_off.html')
    if endpoint == 'settings.save_settings':
        flash('Saving settings is turned off on this public demo.', 'info')
        return redirect(url_for('settings.settings'))
    if endpoint == 'jobs.job_efficiency':
        job_id = request.view_args['job_id']
        if not (job_id.isdigit() and 4120000 <= int(job_id) <= 4121000):
            abort(404)
    return None


# First in line, so nothing in the app runs before the limits apply.
application.before_request_funcs.setdefault(None, []).insert(0, _limit_public_access)


@application.after_request
def _add_banner(response):
    if response.mimetype == 'text/html' and not response.is_streamed:
        page = response.get_data(as_text=True)
        response.set_data(page.replace('<body>', '<body>' + BANNER, 1))
    response.headers['X-Robots-Tag'] = 'noindex'
    return response


_preload_modules_cache()
