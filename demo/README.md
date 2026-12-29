# Demo site

Runs the dashboard without an HPC cluster, using made-up jobs, disk usage,
environments and projects. The application code is unchanged; everything
specific to the demo lives in this folder.

    pip install -r demo/requirements.txt
    gunicorn demo.wsgi:application --workers 1 --threads 4

For a public site the code editor and saving settings are switched off.
Software names come from `config/module_categories.json`; versions are made up.
