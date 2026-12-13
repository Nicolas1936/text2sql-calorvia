"""Le runner de l'évaluation : pose les questions à l'agent, note les réponses, enregistre l'expérience."""
import subprocess
import tomllib
from pathlib import Path


def load_experiment(path: Path) -> dict:
    """La configuration d'une expérience (experiments/*.toml). Son nom est celui du fichier."""
    config = tomllib.loads(path.read_text(encoding='utf-8'))
    return {'name': path.stem, **config}


def git_state() -> tuple[str, bool]:
    """Le commit courant, et s'il y a des modifications non commitées (l'expérience ne serait pas reproductible)."""
    def git(*args):
        return subprocess.run(['git', *args], capture_output=True, text=True, check=True).stdout
    return git('rev-parse', 'HEAD').strip(), git('status', '--porcelain') != ''
