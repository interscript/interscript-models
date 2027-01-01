"""Packaging tests for the WO70 B9 protocol consolidation (issue #633).

Offline and synthetic: the protocol harnesses/runners must ship in the
``interscript-ml-tools`` distribution under the ``interscript_ml_tools``
package namespace, with per-protocol extras and console entry points, while
the repository's ``harness.*`` imports and ``benchmarks/*.py`` paths remain
working through compatibility shims.
"""

from __future__ import annotations

import fnmatch
import importlib
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 (tomli is a mypy dependency in the dev extra)
    import tomli as tomllib  # type: ignore[no-redef]

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src"
PYPROJECT = REPO / "pyproject.toml"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PROTOCOLS = ("nakdimon", "milim", "sentencebench", "thai_g2p_v4", "sadeed")
RUNNERS = {
    "interscript-nakdimon-eval": "interscript_ml_tools.runners.nakdimon_eval",
    "interscript-milim-bench": "interscript_ml_tools.runners.milim_bench",
    "interscript-sentencebench-eval": "interscript_ml_tools.runners.sentencebench_eval",
    "interscript-tha-g2p-v4-eval": "interscript_ml_tools.runners.thai_g2p_v4_eval",
}
BENCHMARKS = {
    "heb_nakdimon_eval": "interscript_ml_tools.runners.nakdimon_eval",
    "heb_milim_bench": "interscript_ml_tools.runners.milim_bench",
    "fas_sentencebench_eval": "interscript_ml_tools.runners.sentencebench_eval",
    "tha_g2p_v4_eval": "interscript_ml_tools.runners.thai_g2p_v4_eval",
}


def _pyproject() -> dict:
    with PYPROJECT.open("rb") as fh:
        return tomllib.load(fh)


def _discover_packages(where: Path, include: list[str]) -> set[str]:
    """setuptools ``packages.find`` semantics: dirs with ``__init__.py`` matching include."""
    packages: set[str] = set()
    for init in where.rglob("__init__.py"):
        rel = init.parent.relative_to(where)
        if not rel.parts or any(
            part.startswith(".") or part == "__pycache__" for part in rel.parts
        ):
            continue
        name = ".".join(rel.parts)
        if any(fnmatch.fnmatchcase(name, pattern) for pattern in include):
            packages.add(name)
    return packages


def test_pyproject_ships_protocol_package_namespace() -> None:
    find = _pyproject()["tool"]["setuptools"]["packages"]["find"]
    assert find["where"] == ["src"]
    discovered = _discover_packages(SRC, find["include"])
    assert "interscript_ml_tools" in discovered
    assert "interscript_ml_tools.harness" in discovered
    assert "interscript_ml_tools.runners" in discovered
    # The repo-only ``harness`` compatibility shims are not part of the distribution.
    assert "harness" not in discovered


def test_protocol_extras_declared() -> None:
    extras = _pyproject()["project"]["optional-dependencies"]
    assert extras["nakdimon"] == []
    assert extras["milim"] == []
    assert extras["sentencebench"] == []
    assert extras["thai-g2p-v4"] == ["pyarrow>=15.0"]
    assert "sadeed" in extras


def test_protocol_modules_import_from_package_namespace() -> None:
    for name in PROTOCOLS:
        mod = importlib.import_module(f"interscript_ml_tools.harness.{name}")
        origin = Path(mod.__file__).resolve()
        assert origin.parent.name == "harness"
        assert origin.parent.parent.name == "interscript_ml_tools"
        assert origin.name == f"{name}.py"
    for module_path in RUNNERS.values():
        mod = importlib.import_module(module_path)
        assert callable(getattr(mod, "main", None))


def test_harness_compat_shims_reexport_canonical_modules() -> None:
    for name in PROTOCOLS:
        canonical = importlib.import_module(f"interscript_ml_tools.harness.{name}")
        compat = importlib.import_module(f"harness.{name}")
        public = [attr for attr in dir(canonical) if not attr.startswith("_")]
        assert public
        for attr in public:
            assert getattr(compat, attr) is getattr(canonical, attr), (name, attr)


@pytest.mark.parametrize("script,module_path", sorted(BENCHMARKS.items()))
def test_benchmark_paths_delegate_to_runner_mains(script: str, module_path: str) -> None:
    path = REPO / "benchmarks" / f"{script}.py"
    spec = importlib.util.spec_from_file_location(f"_b9_bench_{script}", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    runner = importlib.import_module(module_path)
    assert mod.main is runner.main


def test_console_entry_points_declared() -> None:
    scripts = _pyproject()["project"]["scripts"]
    for command, module_path in RUNNERS.items():
        assert scripts[command] == f"{module_path}:main"
    assert scripts["interscript-sadeed-eval"] == "sadeedbench.cli:main"
    assert scripts["interscript-ml"] == "imf.cli:main"
    assert scripts["isxml"] == "pipeline.cli:main"


@pytest.mark.parametrize("command,module_path", sorted(RUNNERS.items()))
def test_runner_help_exposes_score_only(
    command: str, module_path: str, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = importlib.import_module(module_path)
    with pytest.raises(SystemExit) as exc:
        runner.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert f"usage: {command}" in out
    assert "--score-only" in out


def _copy_project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy2(PYPROJECT, project / "pyproject.toml")
    shutil.copy2(REPO / "README.md", project / "README.md")
    shutil.copytree(
        SRC, project / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    return project


def _build_wheel(tmp_path: Path) -> Path:
    try:
        import setuptools.build_meta  # noqa: F401
    except ImportError:
        pytest.skip("setuptools is not importable; built-wheel check skipped")
    project = _copy_project(tmp_path)
    dist = tmp_path / "dist"
    dist.mkdir()
    script = (
        "import sys\n"
        "from setuptools import build_meta\n"
        "print(build_meta.build_wheel(sys.argv[1]))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script, str(dist)],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        env=os.environ.copy(),
    )
    assert proc.returncode == 0, proc.stderr
    wheels = list(dist.glob("*.whl"))
    assert len(wheels) == 1
    return wheels[0]


def _parse_console_scripts(text: str) -> dict[str, str]:
    scripts: dict[str, str] = {}
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section == "console_scripts" and "=" in line:
            name, target = line.split("=", 1)
            scripts[name.strip()] = target.strip()
    return scripts


def _metadata_header_values(metadata: str, header: str) -> list[str]:
    prefix = f"{header.lower()}:"
    return [
        line.split(":", 1)[1].strip()
        for line in metadata.splitlines()
        if line.lower().startswith(prefix)
    ]


def test_built_wheel_ships_protocol_modules_and_entry_points(tmp_path: Path) -> None:
    wheel = _build_wheel(tmp_path)
    site = tmp_path / "site"
    with zipfile.ZipFile(wheel) as zf:
        names = set(zf.namelist())
        dist_info = next(
            name.split("/", 1)[0] for name in names if name.endswith(".dist-info/METADATA")
        )
        expected = [
            "interscript_ml_tools/__init__.py",
            "interscript_ml_tools/harness/__init__.py",
            "interscript_ml_tools/runners/__init__.py",
        ]
        expected += [f"interscript_ml_tools/harness/{name}.py" for name in PROTOCOLS]
        expected += [f"{module_path.replace('.', '/')}.py" for module_path in RUNNERS.values()]
        for path in expected:
            assert path in names
        assert not any(name.startswith("harness/") for name in names)
        entry_points = _parse_console_scripts(
            zf.read(f"{dist_info}/entry_points.txt").decode("utf-8")
        )
        metadata = zf.read(f"{dist_info}/METADATA").decode("utf-8")
        zf.extractall(site)

    for command, module_path in RUNNERS.items():
        assert entry_points.get(command) == f"{module_path}:main"
    assert entry_points.get("interscript-sadeed-eval") == "sadeedbench.cli:main"

    extras = set(_metadata_header_values(metadata, "Provides-Extra"))
    for extra in ("nakdimon", "milim", "sentencebench", "thai-g2p-v4", "sadeed"):
        assert extra in extras
    requires = _metadata_header_values(metadata, "Requires-Dist")
    assert any("pyarrow" in req and "thai-g2p-v4" in req for req in requires)

    modules = [f"interscript_ml_tools.harness.{name}" for name in PROTOCOLS]
    modules += list(RUNNERS.values())
    probe = (
        "import importlib, sys\n"
        "from pathlib import Path\n"
        "site = Path(sys.argv[1]).resolve()\n"
        "sys.path.insert(0, str(site))\n"
        "for modname in sys.argv[2:]:\n"
        "    mod = importlib.import_module(modname)\n"
        "    origin = Path(mod.__file__).resolve()\n"
        "    assert origin.is_relative_to(site), (modname, origin)\n"
        "    if modname.startswith('interscript_ml_tools.runners.'):\n"
        "        assert callable(getattr(mod, 'main', None)), modname\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe, str(site), *modules],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
