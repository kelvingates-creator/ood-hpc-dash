"""Create the made-up files that the demo dashboard reads."""
import json
import subprocess
from pathlib import Path

ENVIRONMENTS = {
    '.conda/envs/rnaseq': ['python-3.11.6-h1', 'star-2.7.11a-h0', 'samtools-1.18-h5'],
    '.conda/envs/variants': ['python-3.10.12-h1', 'gatk4-4.4.0.0-py36', 'bcftools-1.18-h8'],
    'mambaforge/envs/plots': ['r-base-4.3.1-h2', 'r-ggplot2-3.4.4-r43'],
}
PROJECTS = {
    'rnaseq-pipeline': ['README.md', 'LICENSE', '.gitignore', 'environment.yml'],
    'variant-calling': ['README.md', 'requirements.txt'],
    'figure-scripts': ['plot.R'],
}
QUOTA = (
    '/gpfs/user/demo: 4431.95GB of 5368.71GB\n'
    '/gpfs/scratch/demo: 812.39GB - Please keep scratch clean!\n'
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ['git', '-c', 'user.name=Demo', '-c', 'user.email=demo@example.com', *args],
        cwd=repo, check=True, capture_output=True,
    )


def _write_modules(home: Path) -> Path:
    categories = json.loads(Path('config/module_categories.json').read_text('utf-8'))
    lines = ['spiderT = {', '["/demo/modulefiles"] = {']
    for name in categories:
        if name == 'descriptions' or '/' in name:
            continue
        versions = ['3.1.4-GCC-12.2.0']
        if len(name) % 3 == 0:
            versions = ['1.2.0-GCC-11.3.0', '1.10.1-GCC-12.2.0', '2.0.3-foss-2022b']
        lines.append(f'["{name}"] = {{ fileT = {{')
        lines += [f'["{name}/{version}"] = {{ whatis = {{ "" }}, }},' for version in versions]
        lines.append('}, },')
    lines += ['},', '}']
    spider = home / 'spiderT.lua'
    spider.write_text('\n'.join(lines), encoding='utf-8')
    return spider


def build(home: Path) -> dict[str, Path]:
    """Write all demo data under home and return the paths the app needs."""
    env_paths = []
    for name, packages in ENVIRONMENTS.items():
        meta = home / name / 'conda-meta'
        meta.mkdir(parents=True)
        (meta / 'history').write_text(
            ''.join(f'+conda-forge::{package}\n' for package in packages)
        )
        env_paths.append(str(home / name))
    (home / '.conda/environments.txt').write_text('\n'.join(env_paths) + '\n')

    projects = home / 'projects'
    for name, files in PROJECTS.items():
        repo = projects / name
        repo.mkdir(parents=True)
        _git(repo, 'init', '-b', 'main')
        for filename in files:
            (repo / filename).write_text('demo\n')
        _git(repo, 'add', '.')
        _git(repo, 'commit', '-m', 'Initial commit')
    (projects / 'figure-scripts/plot.R').write_text('changed\n')

    settings = home / 'settings.json'
    settings.write_text(json.dumps({
        'navbar_color': '#ede7f6',
        'code_editor_path': str(projects),
        'conda_envs_paths': [str(home / '.conda')],
        'project_directories': [str(projects)],
    }))
    Path('logs').mkdir(exist_ok=True)
    Path('logs/disk_quota.txt').write_text(QUOTA)
    return {'settings': settings, 'projects': projects, 'spider': _write_modules(home)}
