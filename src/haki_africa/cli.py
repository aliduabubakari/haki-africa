"""Command line for validation, generation, experiment runs, and exports."""

import argparse
import json

from .evaluation import check_evaluation_support
from .methods import advise_methods
from .notebook import export_notebook
from .runner import run_experiment
from .models import DEFAULT_ESTIMATOR, ESTIMATORS
from .specs import Experiment, Scenario, load_design


def main(argv=None):
    parser = argparse.ArgumentParser(prog="haki-africa", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add_design(command, *, output=False):
        command.add_argument("spec", help="Path to an experiment JSON specification")
        command.add_argument("--scenario", help="Path to a custom scenario card JSON")
        if output:
            command.add_argument("--output", required=True, help="New directory for artifacts")

    add_design(commands.add_parser("validate", help="Validate and preview an experiment"))
    add_design(commands.add_parser("generate", help="Generate datasets and an audit"), output=True)
    add_design(commands.add_parser("run", help="Generate and compare the models"), output=True)
    schema = commands.add_parser("schema", help="Print a JSON Schema")
    schema.add_argument("kind", choices=("experiment", "scenario"))
    export = commands.add_parser("export", help="Export a reproducible Jupyter notebook")
    add_design(export.add_subparsers(dest="kind", required=True).add_parser("notebook"), output=True)

    observe = commands.add_parser("observe", help="Evaluate local Ghana MICS data by survey cluster")
    observe.add_argument("--estimator", choices=ESTIMATORS, default=DEFAULT_ESTIMATOR)
    observe.add_argument("source", help="Local Ghana MICS household-member .sav or .dta")
    observe.add_argument("--household", help="Companion local MICS household file for a paired comparison")
    observe.add_argument("--output", required=True)
    observe.add_argument("--method", action="append",
                         choices=("observed", "reweighted", "resampling", "copula", "ctgan"))
    observe.add_argument("--grades", type=int, nargs="+", choices=(1, 2), default=[1])
    observe.add_argument("--folds", type=int, default=3)
    observe.add_argument("--target-rate", type=float, default=0.1)
    observe.add_argument("--ctgan-epochs", type=int, default=100)
    for name, description in (
        ("playground", "Run the local API and embedded worker"),
        ("serve", "Run the backend HTTP API with a separate worker"),
        ("worker", "Consume stored experiment jobs"),
    ):
        backend = commands.add_parser(name, help=description)
        backend.add_argument("--output", "--state-dir", dest="state_dir",
                             help="State directory (HAKI_STATE_DIR or runs/playground)")
        backend.add_argument("--observed-source", help="Optional authorised local MICS household-member file")
        backend.add_argument("--observed-household", help="Optional companion local MICS household file")
        if name != "worker":
            backend.add_argument("--port", type=int, default=8765)
            backend.add_argument("--host", default="127.0.0.1")
            backend.add_argument("--observed-results", help="Optional aggregate report produced by observe")

    bucket = commands.add_parser("init-bucket", help="Ensure the configured S3 artifact bucket exists")
    bucket.add_argument("--timeout", type=int, default=60, help="Seconds to wait for S3")

    args = parser.parse_args(argv)
    if args.command == "schema":
        contract = Experiment if args.kind == "experiment" else Scenario
        print(json.dumps(contract.model_json_schema(), indent=2))
        return
    try:
        if args.command == "observe":
            from .observed import METHODS, run_observed

            run_observed(args.source, args.output, grades=sorted(set(args.grades)),
                         methods=args.method or METHODS[:-1], folds=args.folds,
                         target=args.target_rate, epochs=args.ctgan_epochs, estimator=args.estimator,
                         household_source=args.household)
            return
        if args.command == "init-bucket":
            from .backend.config import Settings
            from .backend.init_bucket import init_bucket

            if args.timeout < 0:
                raise ValueError("--timeout cannot be negative")
            init_bucket(Settings.from_env(), timeout=args.timeout)
            return
        if args.command in ("playground", "serve", "worker"):
            from .backend.config import Settings

            settings = Settings.from_env(
                state=args.state_dir, observed_report=getattr(args, "observed_results", None),
                observed_source=args.observed_source, observed_household=args.observed_household,
            )
            if args.command == "worker":
                from .backend.worker import run_worker

                run_worker(settings)
            else:
                import uvicorn
                from .backend.api import create_app

                uvicorn.run(create_app(settings, embedded_worker=args.command == "playground"),
                            host=args.host, port=args.port)
            return
        spec, scenario = load_design(args.spec, args.scenario)
        if args.command == "validate":
            try:
                check_evaluation_support(spec)
                evaluation_blocker = None
            except ValueError as exc:
                evaluation_blocker = str(exc)
            print(json.dumps({
                "valid": True, "row_origin": scenario.row_origin,
                "scenario_evidence_level": scenario.evidence_level,
                "training_arms": spec.training_arms, "reference_cohorts": spec.reference_cohorts.model_dump(),
                "evaluation_blocker": evaluation_blocker,
                "fairness_method_selection": advise_methods(
                    objective=spec.fairness_objective, training_arms=spec.training_arms,
                    validation=spec.reference_cohorts.validation, group_at_prediction=spec.group_at_prediction,
                ),
            }, indent=2))
        elif args.command == "export":
            export_notebook(spec, scenario, args.output)
        else:
            run_experiment(spec, scenario, args.output, with_models=args.command == "run")
    except (ValueError, OSError, ModuleNotFoundError) as exc:
        parser.error(str(exc))
