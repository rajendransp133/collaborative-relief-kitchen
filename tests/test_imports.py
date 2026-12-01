import subprocess
import sys

import pytest

# Each module must import on its own: the other tests always load the planner first, which hides
# circular imports between `algorithms` and `support`.
MODULES = ["relief_kitchen.algorithms.csp", "relief_kitchen.algorithms.planner", "relief_kitchen.support.model_helpers",
           "relief_kitchen.support.motion", "relief_kitchen.support.report", "relief_kitchen.support.run",
           "relief_kitchen.viz.page_delivery", "relief_kitchen.planning.__main__", "relief_kitchen.uncertainty.__main__",
           "relief_kitchen.planning.kitchen_plan", "relief_kitchen.uncertainty.timeline",
           "relief_kitchen.viz.page_planning", "relief_kitchen.viz.page_uncertainty",
           "relief_kitchen.planning.repair", "relief_kitchen.uncertainty.order_risk", "relief_kitchen.marl.policies",
           "relief_kitchen.genai.pipeline", "relief_kitchen.evaluation.compare"]


@pytest.mark.parametrize("module", MODULES)
def test_module_imports_alone(module):
    res = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
