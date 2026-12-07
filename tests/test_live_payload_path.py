"""A retry must not overwrite the payload that was submitted (found 07.12.2026, D-2 EXAA fallback)."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_payload_path():
    # take the function from the source: live_cutoff imports the full model stack at module level
    src = (ROOT / "pipeline" / "operational" / "live_cutoff.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "payload_path")
    ns = {"Path": Path}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "live_cutoff.py", "exec"), ns)
    return ns["payload_path"]


def test_unsubmitted_payload_goes_to_main_file(tmp_path):
    assert load_payload_path()(tmp_path, "nn", "point") == tmp_path / "payload_nn_point.json"


def test_submitted_payload_is_kept(tmp_path):
    (tmp_path / "submitted_nn_point.json").write_text("{}", encoding="utf-8")
    pp = load_payload_path()
    assert pp(tmp_path, "nn", "point") == tmp_path / "payload_nn_point.unsent.json"
    assert pp(tmp_path, "nn", "quantile") == tmp_path / "payload_nn_quantile.json"
