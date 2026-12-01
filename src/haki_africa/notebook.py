"""Export a stable Jupyter notebook that calls the same experiment runner."""

from importlib.metadata import PackageNotFoundError, version

from .runner import new_output, write_json
from .methods import METHODS
from .models import DEFAULT_ESTIMATOR
from .replay import simulated_script


def export_notebook(spec, card, output):
    sections = [
        ("markdown", f"# {card.title}\n\n"
         f"Row origin: **{card.row_origin}**. Scenario evidence: **{card.evidence_level}**.\n\n"
         f"{card.outcome_definition}\n\n" + "\n".join(f"- {note}" for note in card.assumptions)),
        ("code", """from pathlib import Path
import json
from uuid import uuid4

from haki_africa.runner import run_experiment
from haki_africa.specs import load_design

spec, scenario = load_design("experiment.json", "scenario.json")
spec.training_arms"""),
        ("markdown", "## Run the paired comparison\n\nEach model is evaluated on the same simulated test cohort."),
        ("code", """output = Path(f"notebook-run-{uuid4().hex[:8]}")
manifest = run_experiment(spec, scenario, output)
manifest["reference_fingerprints"]"""),
        ("markdown", "## Inspect prediction quality and group gaps\n\n"
         "Fairness differences compare the highest and lowest group rates. A missing rate has no cases in its denominator. "
         "Average precision measures the base model score ranking before threshold changes."),
        ("code", """results = json.loads((output / "model-results.json").read_text())
for comparison in results["comparisons"]:
    overall = comparison["overall"]
    print(comparison["training_arm"], comparison["replicate"],
          comparison["method"]["estimator"], comparison["method"]["mitigation"],
          f"AP={overall['average_precision']:.3f}",
          f"balanced accuracy={overall['balanced_accuracy']:.3f}",
          comparison["fairness_differences"])"""),
    ]
    if spec.reference_statistics:
        references = "\n\n".join(
            f"**{item.description}** {item.limitation} [Source]({item.source_url})"
            for item in spec.reference_statistics
        )
        sections.insert(1, ("markdown", f"## Reference statistics\n\n{references}"))
    cells = []
    for index, (kind, source) in enumerate(sections):
        cell = {"id": f"haki-{index}", "cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True)}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    with new_output(output) as bundle:
        write_json(bundle / "experiment.json", spec.model_dump(mode="json"))
        write_json(bundle / "scenario.json", card.model_dump(mode="json"))
        (bundle / "replay.py").write_text(simulated_script(), encoding="utf-8")
        write_json(bundle / "experiment.ipynb", {
            "cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
            "nbformat": 4,
            "nbformat_minor": 5,
        })
        requirements = []
        missing = []
        packages = ["haki-africa", "pydantic", "pydantic-core", "numpy", "scipy", "scikit-learn"]
        postprocessing = any(METHODS[item.mitigation].constraint for item in spec.model_comparisons)
        if postprocessing:
            packages.append("fairlearn")
        for name in packages:
            try:
                requirements.append(f"{name}=={version(name)}")
            except PackageNotFoundError:
                missing.append(name)
        (bundle / "requirements-record.txt").write_text("\n".join(requirements) + "\n", encoding="utf-8")
        (bundle / "README.md").write_text(
            "Open experiment.ipynb from this directory with a Python kernel that already has "
            "Haki Africa and its ml extra installed. "
            + ("Install the fairness extra for Fairlearn thresholds. " if postprocessing else "")
            + "Notebook execution uses only local files. You can also run replay.py with --output. "
            "For offline installation, stage the package and dependency wheels before disconnecting. "
            "The requirements record captures installed core engine and model versions at export.\n"
            + (f"Packages missing from the export environment: {', '.join(missing)}.\n" if missing else ""),
            encoding="utf-8",
        )


def observed_notebook(grades, methods, folds, seed, target, epochs, source_extension, *,
                      estimator=DEFAULT_ESTIMATOR, household_extension=None,
                      source_sha256=None, household_sha256=None):
    """Create a notebook that can replay the observed benchmark with authorised local data."""
    household_path = (f"Path('hh{household_extension}')  # Change this to the companion file."
                      if household_extension else "None")
    cells = [
        {
            "id": "observed-intro", "cell_type": "markdown", "metadata": {},
            "source": (
                "# Ghana MICS observed benchmark\n\n"
                "Set the local MICS file paths below. Install Haki Africa with the observed extra "
                "and the gan extra if CTGAN is selected. The notebook uses local files and writes aggregate "
                "results. Ghana Statistical Service distributes the survey files separately.\n\n"
                + ("The paired comparison also needs the companion household file. Both feature sets use "
                   "the same held-out survey clusters.\n" if household_extension else "")
            ),
        },
        {
            "id": "observed-run", "cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": (
                "from pathlib import Path\n"
                "from uuid import uuid4\n"
                "from haki_africa.observed import run_observed\n\n"
                f"source = Path('hl{source_extension}')  # Change this to your authorised local copy.\n"
                f"household = {household_path}\n"
                "destination = Path(f'observed-replay-{uuid4().hex[:8]}')\n"
                f"report = run_observed(source, destination, grades={list(grades)!r}, methods={list(methods)!r}, "
                f"folds={folds!r}, seed={seed!r}, target={target!r}, epochs={epochs!r}, estimator={estimator!r},\n"
                f"    household_source=household, source_sha256={source_sha256!r}, household_sha256={household_sha256!r})\n"
                "comparison = {'Current inputs': report['comparisons']}\n"
                "if 'household_context' in report:\n"
                "    comparison['With household context'] = report['household_context']['comparisons']\n"
                "{name: {row['method']: row['overall'] for row in rows} for name, rows in comparison.items()}"
            ),
        },
    ]
    return {"cells": cells, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}
    }, "nbformat": 4, "nbformat_minor": 5}
