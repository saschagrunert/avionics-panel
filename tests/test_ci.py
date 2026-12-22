"""build.sh and the GitHub files agree with what they run: build.sh writes BUTTONS.md and KEYS.md before the tests that
read them, Dependabot updates the Windows tests' requirements with the tool that compiled them, and the Pages deploy
looks for the artifact of the attempt that packed it. The files are read as text, so no YAML parser is needed."""
import os
import re
import shutil
import subprocess

import pytest

from conftest import ROOT


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


@pytest.mark.skipif(shutil.which("bash") is None or shutil.which("python3") is None, reason="no bash or python3")
def test_build_sh_writes_the_button_and_key_lists_before_the_tests_read_them(tmp_path):
    # the firmware section's command on a copy of firmware/ whose lists are out of date, with a pytest that fails
    # while they are: the section passes, as after a button is renamed, and both lists are the generators' again
    [command] = re.findall(r'^section "firmware" .*\\\n  --run "(.*)"$', read("build.sh"), re.M)
    shutil.copytree(os.path.join(ROOT, "firmware"), tmp_path / "firmware", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("BUTTONS.md", "KEYS.md"):
        (tmp_path / "firmware" / name).write_text("out of date\n", encoding="utf-8")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "pytest").write_text("#!/bin/sh\n! grep -q 'out of date' firmware/BUTTONS.md firmware/KEYS.md\n",
                                 encoding="utf-8")
    (bin_ / "pytest").chmod(0o755)
    r = subprocess.run(["bash", "-c", command], cwd=tmp_path, capture_output=True, text=True, timeout=60,
                       env={**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}"})
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("BUTTONS.md", "KEYS.md"):
        assert (tmp_path / "firmware" / name).read_text(encoding="utf-8") == read("firmware", name)


def test_dependabot_compiles_the_windows_requirements_as_their_header_does():
    # `uv pip compile --universal` keeps colorama, which pytest needs on Windows only and pip installs with hashes
    # alone when it is pinned. Dependabot's uv ecosystem runs it with the header's options; its pip ecosystem runs
    # pip-compile, which resolves for its own Linux
    compiled = read(".github", "requirements-windows.txt")
    assert re.search(r"^#\s+uv pip compile .*--universal ", compiled, re.M)
    assert re.search(r"^colorama==\S+ ; sys_platform == 'win32' ", compiled, re.M)
    entries = re.findall(r"- package-ecosystem: (\S+)\n\s+directory: (\S+)", read(".github", "dependabot.yml"))
    assert [ecosystem for ecosystem, directory in entries if directory == "/.github"] == ["uv"]


def test_the_pages_deploy_takes_the_artifact_of_the_attempt_that_packed_it():
    # deploy-pages fails when two attempts of a run have an artifact of the name it looks for: the name has the
    # attempt in it, and the deploy gets it from the pack job, whose attempt a re-run of the deploy alone keeps
    text = read(".github", "workflows", "build.yml")
    jobs = dict(re.findall(r"^  ([\w-]+):\n((?:(?:   .*| *#.*)?\n)+)", text.split("\njobs:\n")[1], re.M))
    pack, deploy = jobs["pages-pack"], jobs["pages-deploy"]
    [name] = re.findall(r"actions/upload-pages-artifact@.*\n\s+with:\n\s+name: (.+)\n", pack)
    assert "${{ github.run_attempt }}" in name
    assert re.findall(r"^    outputs:\n      artifact: (.+)$", pack, re.M) == [name]
    assert re.findall(r"actions/deploy-pages@.*\n\s+with:\n\s+artifact_name: (.+)\n", deploy) == [
        "${{ needs.pages-pack.outputs.artifact }}"]
