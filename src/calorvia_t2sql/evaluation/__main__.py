"""Lancer une expérience : uv run python -m calorvia_t2sql.evaluation experiments/exp01_sans_ontologie.toml
Un essai sur quelques questions : ... --only Q1 Q12"""
import argparse
import asyncio
from pathlib import Path

from calorvia_t2sql.evaluation.runner import run_experiment


def main() -> None:
    parser = argparse.ArgumentParser(description="Passe le jeu d'évaluation à l'agent et enregistre l'expérience.")
    parser.add_argument('experiment', type=Path, help="le fichier TOML de l'expérience")
    parser.add_argument('--only', nargs='+', metavar='ID', help='seulement ces questions (un essai)')
    args = parser.parse_args()
    experiment_id = asyncio.run(run_experiment(args.experiment, args.only))
    print(f'Expérience {experiment_id} terminée.')


if __name__ == '__main__':
    main()
