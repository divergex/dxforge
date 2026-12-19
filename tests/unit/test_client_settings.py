import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
from typer.testing import CliRunner

from dxforge.cli import main as cli_main
from dxforge.client import manifest, settings

runner = CliRunner()

PROJECT = """\
schema = 1

[project]
name = "demo"

[settings.days]
type = "int"
default = 756
description = "Trading days of history"

[settings.mode]
type = "str"
choices = ["daily", "weekly"]
default = "daily"

[settings.verbose]
type = "bool"
default = false

[settings.tags]
type = "list[str]"
default = ["feed"]

[settings.spread]
type = "float"
default = 0.0005

[settings.api_key]
type = "str"
secret = true
"""


def _generate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str = PROJECT, out: str = "settings.py") -> ModuleType:
    _ = (tmp_path / manifest.MANIFEST).write_text(text)
    target, _count = settings.codegen(manifest.load(tmp_path / manifest.MANIFEST), Path(out))
    spec = importlib.util.spec_from_file_location("generated_settings", target)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "generated_settings", module)
    spec.loader.exec_module(module)
    return module


def _here(module: ModuleType) -> Path:
    assert module.__file__ is not None
    return Path(module.__file__).parent


@pytest.fixture
def generated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    return _generate(tmp_path, monkeypatch)


SECRET = {"API_KEY": "hunter2"}


def test_defaults_apply_when_nothing_overrides_them(generated: ModuleType) -> None:
    loaded = generated.load([], SECRET)

    assert (loaded.days, loaded.mode, loaded.verbose, loaded.tags, loaded.spread) == (756, "daily", False, ["feed"], 0.0005)


def test_flags_beat_environment_variables_which_beat_defaults(generated: ModuleType) -> None:
    environment = {**SECRET, "DAYS": "30", "MODE": "weekly"}

    loaded = generated.load(["--days", "5"], environment)

    assert loaded.days == 5
    assert loaded.mode == "weekly"


def test_values_are_parsed_to_their_declared_types(generated: ModuleType) -> None:
    environment = {
        **SECRET,
        "VERBOSE": "Yes",
        "TAGS": "a, b ,,c",
        "SPREAD": "0.25",
    }

    loaded = generated.load(["--verbose"], environment)

    assert loaded.verbose is True
    assert loaded.tags == ["a", "b", "c"]
    assert loaded.spread == 0.25
    assert generated.load(["--verbose", "false"], SECRET).verbose is False


def test_every_problem_is_reported_at_once_with_its_variable(generated: ModuleType) -> None:
    environment = {"DAYS": "many", "MODE": "hourly", "VERBOSE": "maybe"}

    with pytest.raises(generated.SettingsError) as error:
        generated.load([], environment)

    message = str(error.value)
    assert "DAYS: expected int, got 'many'" in message
    assert "MODE: 'hourly' is not one of daily, weekly" in message
    assert "VERBOSE: expected bool, got 'maybe'" in message
    assert "API_KEY is required" in message


def test_a_secret_is_masked_and_can_come_from_a_file(generated: ModuleType, tmp_path: Path) -> None:
    key_file = tmp_path / "key"
    _ = key_file.write_text("from-file\n")

    loaded = generated.load([], {"API_KEY_FILE": str(key_file)})

    assert loaded.api_key.reveal() == "from-file"
    assert "from-file" not in repr(loaded) and "from-file" not in str(loaded.api_key)
    with pytest.raises(SystemExit):
        generated.load(["--api-key", "leaked"], SECRET)


def test_help_lists_each_setting_with_its_variable(generated: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        generated.load(["--help"], {})

    assert stop.value.code == 0
    help_text = capsys.readouterr().out
    assert "--days" in help_text and "DAYS" in help_text and "Trading days of history" in help_text
    assert "API_KEY" in help_text


def test_check_passes_for_a_matching_manifest(generated: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    here = _here(generated)

    assert generated.main(generated.SCHEMA, here, ["--check"]) == 0
    assert "matches" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (("type = \"int\"\ndefault = 756", "type = \"float\"\ndefault = 756.5"), "days.type: forge.toml has 'float', this file has 'int'"),
        (("default = 756", "default = 365"), "days.default: forge.toml has 365, this file has 756"),
        (("[settings.verbose]", "[settings.debug]"), "debug: declared in forge.toml but missing from this file"),
        (("[settings.verbose]", "[settings.verbose]\nsecret = true\ntype = \"bool\"\n[settings.old]"), "verbose.secret"),
    ],
)
def test_check_names_what_drifted(
    generated: ModuleType,
    capsys: pytest.CaptureFixture[str],
    edit: tuple[str, str],
    expected: str,
) -> None:
    here = _here(generated)
    _ = (here / manifest.MANIFEST).write_text(PROJECT.replace(*edit))

    assert generated.main(generated.SCHEMA, here, ["--check"]) == 1
    assert expected in capsys.readouterr().err


def test_check_reports_a_setting_removed_from_the_manifest(generated: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    here = _here(generated)
    _ = (here / manifest.MANIFEST).write_text(PROJECT.split("[settings.spread]")[0])

    assert generated.main(generated.SCHEMA, here, ["--check"]) == 1
    error = capsys.readouterr().err
    assert "spread: in this file but no longer declared in forge.toml" in error
    assert "run 'forge settings codegen'" in error


def test_check_resolves_paths_from_the_file_not_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = _generate(tmp_path, monkeypatch, out="src/settings.py")
    here = _here(module)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    assert module.main(module.SCHEMA, here, ["--check"]) == 0  # finds forge.toml in the parent
    assert module.main(module.SCHEMA, here, ["--check", "../forge.toml"]) == 0
    assert module.main(module.SCHEMA, here, ["--check", "missing.toml"]) == 2
    assert "missing.toml" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("table", "message"),
    [
        ('[settings.Days]\ntype = "int"', "Days: a name is lower-case"),
        ('[settings.class]\ntype = "int"', "class: a name is lower-case"),
        ('[settings.a]\ntype = "number"', "a: type must be one of"),
        ('[settings.a]\ntype = "int"\ndefault = true', "a: default must be a int"),
        ('[settings.a]\ntype = "int"\ndefault = "5"', "a: default must be a int"),
        ('[settings.a]\ntype = "int"\nchoices = ["x"]', "a: choices apply to str"),
        ('[settings.a]\ntype = "str"\nchoices = ["x"]\ndefault = "y"', "'y' is not one of x"),
        ('[settings.a]\ntype = "str"\nsecret = true\ndefault = "x"', "a: a secret cannot have a default"),
        ('[settings.a]\ntype = "str"\nbogus = 1', "a: unknown keys bogus"),
        ('[settings.a]\ntype = "str"\nsecret = true\n[settings.a_file]\ntype = "str"', "a_file: collides with A_FILE"),
        ('[settings.path]\ntype = "str"', "path: PATH is an environment variable the system already uses"),
        ('[settings.home]\ntype = "str"', "home: HOME is an environment variable"),
        ('[settings.python_home]\ntype = "str"', "python_home: PYTHON_HOME is an environment variable"),
        ('[settings.forge_x]\ntype = "str"', "forge_x: FORGE_X is an environment variable"),
    ],
)
def test_the_manifest_rejects_bad_declarations(tmp_path: Path, table: str, message: str) -> None:
    path = tmp_path / manifest.MANIFEST
    _ = path.write_text(f'schema = 1\n[project]\nname = "demo"\n{table}\n')

    with pytest.raises(manifest.ManifestError, match=message):
        _ = manifest.load(path)


def test_an_integer_default_is_a_valid_float_default(tmp_path: Path) -> None:
    path = tmp_path / manifest.MANIFEST
    _ = path.write_text('schema = 1\n[project]\nname = "demo"\n[settings.a]\ntype = "float"\ndefault = 2\n')

    assert manifest.load(path).manifest.settings["a"]["default"] == 2.0


def test_codegen_command_writes_the_module_next_to_the_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = (tmp_path / manifest.MANIFEST).write_text(PROJECT)
    (tmp_path / "pkg").mkdir()
    monkeypatch.chdir(tmp_path / "pkg")

    result = runner.invoke(cli_main.app, ["settings", "codegen", "--out", "settings.py"])

    assert result.exit_code == 0, result.output
    assert "(6 settings)" in result.output
    assert (tmp_path / "settings.py").is_file()


def test_codegen_command_needs_declared_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = (tmp_path / manifest.MANIFEST).write_text('schema = 1\n[project]\nname = "demo"\n')
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(cli_main.app, ["settings", "codegen"])

    assert result.exit_code == 1
    assert "no settings declared" in result.output
    assert not (tmp_path / "settings.py").exists()


def _project(tmp_path: Path, extra: str = "") -> manifest.Loaded:
    _ = (tmp_path / manifest.MANIFEST).write_text(PROJECT.replace('name = "demo"\n', f'name = "demo"\n{extra}', 1))
    return manifest.load(tmp_path / manifest.MANIFEST)


def test_codegen_records_the_file_and_keeps_the_manifest_text(tmp_path: Path) -> None:
    loaded = _project(tmp_path)

    _ = settings.codegen(loaded, Path("src/settings.py"), True)

    reread = manifest.load(tmp_path / manifest.MANIFEST).manifest.project
    assert (reread.settings_file, reread.verify_settings) == ("src/settings.py", True)
    assert 'description = "Trading days of history"' in (tmp_path / manifest.MANIFEST).read_text()


def test_regenerating_keeps_the_verification_choice_unless_told_otherwise(tmp_path: Path) -> None:
    _ = settings.codegen(_project(tmp_path), verify_on_load=True)

    _ = settings.codegen(manifest.load(tmp_path / manifest.MANIFEST))
    assert "verify(SCHEMA" in (tmp_path / "settings.py").read_text()

    _ = settings.codegen(manifest.load(tmp_path / manifest.MANIFEST), verify_on_load=False)
    assert "verify(SCHEMA" not in (tmp_path / "settings.py").read_text()
    assert manifest.load(tmp_path / manifest.MANIFEST).manifest.project.verify_settings is False


def test_codegen_refuses_a_file_outside_the_project(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()

    with pytest.raises(manifest.ManifestError, match="outside the project"):
        _ = settings.codegen(_project(project), Path("../settings.py"))
    assert not (tmp_path / "settings.py").exists()


def test_the_manifest_rejects_a_settings_file_outside_the_project(tmp_path: Path) -> None:
    for file in ("../x.py", "/etc/x.py"):
        path = tmp_path / manifest.MANIFEST
        _ = path.write_text(f'schema = 1\n[project]\nname = "demo"\nsettings_file = "{file}"\n')
        with pytest.raises(manifest.ManifestError, match="inside the project"):
            _ = manifest.load(path)


def test_load_verifies_against_the_manifest_when_generated_with_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _generate(tmp_path, monkeypatch)
    _ = settings.codegen(manifest.load(tmp_path / manifest.MANIFEST), verify_on_load=True)
    spec = importlib.util.spec_from_file_location("verifying_settings", tmp_path / "settings.py")
    assert spec is not None and spec.loader is not None
    checked = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "verifying_settings", checked)
    spec.loader.exec_module(checked)

    assert checked.load([], SECRET).days == 756
    assert module.load([], SECRET).days == 756

    _ = (tmp_path / manifest.MANIFEST).write_text(PROJECT.replace("default = 756", "default = 365"))
    with pytest.raises(checked.SettingsError, match=r"days\.default.*run 'forge settings codegen'"):
        checked.load([], SECRET)
    assert module.load([], SECRET).days == 756  # a file generated without check never reads the manifest


def test_load_skips_verification_when_the_manifest_is_not_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = _generate(tmp_path, monkeypatch)
    _ = settings.codegen(manifest.load(tmp_path / manifest.MANIFEST), verify_on_load=True)
    (tmp_path / manifest.MANIFEST).unlink()
    spec = importlib.util.spec_from_file_location("detached_settings", tmp_path / "settings.py")
    assert spec is not None and spec.loader is not None
    detached = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "detached_settings", detached)
    spec.loader.exec_module(detached)

    assert detached.load([], SECRET).days == 756


def test_verify_file_runs_the_generated_check(tmp_path: Path) -> None:
    loaded = _project(tmp_path)
    settings.verify_file(loaded)  # nothing recorded yet

    _ = settings.codegen(loaded)
    settings.verify_file(manifest.load(tmp_path / manifest.MANIFEST))

    text = (tmp_path / manifest.MANIFEST).read_text()
    _ = (tmp_path / manifest.MANIFEST).write_text(text.replace("default = 756", "default = 365"))
    with pytest.raises(manifest.ManifestError, match=r"settings\.py does not match forge\.toml:\ndays\.default"):
        settings.verify_file(manifest.load(tmp_path / manifest.MANIFEST))

    (tmp_path / "settings.py").unlink()
    with pytest.raises(manifest.ManifestError, match="settings.py does not exist"):
        settings.verify_file(manifest.load(tmp_path / manifest.MANIFEST))


def test_push_stops_before_connecting_when_the_settings_file_is_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dxforge.cli import repo

    loaded = _project(tmp_path, 'build_tool = "none"\n')
    _ = settings.codegen(loaded)
    text = (tmp_path / manifest.MANIFEST).read_text()
    _ = (tmp_path / manifest.MANIFEST).write_text(text.replace("[settings.days]", "[settings.depth]", 1))
    monkeypatch.chdir(tmp_path)
    reached: list[str] = []

    def connect(url: str) -> None:
        reached.append(url)
        raise repo.ApiError(500, "stop here")

    monkeypatch.setattr(repo, "connect", connect)
    _ = runner.invoke(cli_main.app, ["remote", "add", "origin", "http://testserver"])

    stale = runner.invoke(cli_main.app, ["push"])
    assert stale.exit_code == 1
    assert "settings.py does not match forge.toml" in stale.output and "depth" in stale.output
    assert reached == []

    _ = settings.codegen(manifest.load(tmp_path / manifest.MANIFEST))
    fresh = runner.invoke(cli_main.app, ["push"])
    assert reached == ["http://testserver"]
    assert "stop here" in fresh.output
