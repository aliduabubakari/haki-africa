"""Templates for standalone Python replay artifacts."""

from textwrap import dedent

from .models import DEFAULT_ESTIMATOR


def simulated_script():
    return dedent('''\
        """Replay the simulation with its saved experiment and scenario JSON files."""

        import argparse
        from pathlib import Path

        from haki_africa.runner import run_experiment
        from haki_africa.specs import load_design


        def main():
            parser = argparse.ArgumentParser(description=__doc__)
            parser.add_argument("--output", required=True, help="New directory for replay results")
            args = parser.parse_args()
            here = Path(__file__).resolve().parent
            spec, scenario = load_design(here / "experiment.json", here / "scenario.json")
            run_experiment(spec, scenario, args.output)


        if __name__ == "__main__":
            main()
        ''')


def observed_script(grades, methods, folds, seed, target, epochs, *, estimator=DEFAULT_ESTIMATOR,
                    source_sha256=None, household_sha256=None):
    header = dedent('''\
        """Replay the benchmark using an authorised local MICS household-member file."""

        import argparse

        from haki_africa.observed import run_observed


        def main():
            parser = argparse.ArgumentParser(description=__doc__)
            parser.add_argument("source", help="Authorised local MICS .sav or .dta file")
            parser.add_argument("--output", required=True, help="New directory for replay results")
        ''')
    if household_sha256 is not None:
        header += '    parser.add_argument("--household", required=True, help="Local companion MICS household file")\n'
    header += "    args = parser.parse_args()\n"
    run = (
        f"    run_observed(args.source, args.output, grades={list(grades)!r}, "
        f"methods={list(methods)!r},\n"
        f"                 folds={folds!r}, seed={seed!r}, target={target!r}, epochs={epochs!r}, estimator={estimator!r},\n"
        f"                 household_source={'args.household' if household_sha256 is not None else 'None'},\n"
        f"                 source_sha256={source_sha256!r}, household_sha256={household_sha256!r})\n"
    )
    return header + run + '\n\nif __name__ == "__main__":\n    main()\n'
