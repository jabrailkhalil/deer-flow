"""Exercise the DevOps opt-in gate in a disposable checkout, without any publisher.

I check tree identity and both digests locally. A branch run cannot demonstrate
promotion from a trusted main run or exercise a real tag workflow.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from types import SimpleNamespace


ROOT = Path.cwd()
PYTHON = ROOT / "host/backend/.venv/bin/python"
SOURCE = ROOT / "extension"
CONFIG = SOURCE / ".github/deerflow-compatibility.toml"
HOST = os.environ["BASELINE_REF"]
DEVOPS = os.environ["DEVOPS_REF"]
REPO = os.environ["SOURCE_REPOSITORY"]
PACKAGE = REPO.split("/")[1]
LABEL = "baseline"
TARGET = {"label": LABEL, "required": True, "host_ref": HOST}
GATE = ROOT / "tools/scripts/host_policy.py"
WRONG = "b1ff9c8ea3a780bad09b346c423d2d0e46815926879b18e841d928376a946640"


def git(folder, *args):
    return subprocess.check_output(["git", "-C", folder, *args], text=True).strip()


def run(*cmd, **kwargs):
    subprocess.run(cmd, check=True, **kwargs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def attach_probe():
    assert git(SOURCE, "rev-parse", "HEAD^{tree}") == "090941bde6f00192b06d4b83feee7dd15f6ad475"
    shutil.copyfile("pilot/.github/deerflow-compatibility.toml", CONFIG)
    shutil.copytree("pilot/.github/scripts", CONFIG.parent / "scripts")
    for name in ("gateway.py", "loss.png"):
        dest = SOURCE / "tests/host" / name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(Path("probe/tests/host") / name, dest)
    assert (
        digest(SOURCE / "tests/host/loss.png")
        == "59bf0e950aa45c97b422f5d5b8e58a3330295256dfad80ed29b1cd96a4d348fd"
    )
    run(PYTHON, "tools/scripts/candidate_dependencies.py", "--output", "before.json")


def snapshot():
    # Give the fixture tree its own local object ID. No branch or tag is updated.
    git(SOURCE, "add", "--", ".github", "tests/host", "README.md")
    tree = git(SOURCE, "write-tree")
    commit = git(
        SOURCE,
        "-c",
        "user.name=jabrailkhalil",
        "-c",
        "user.email=78273416+jabrailkhalil@users.noreply.github.com",
        "commit-tree",
        tree,
        "-p",
        "HEAD",
        "-m",
        "Test the Chromium release gate locally",
    )
    print(
        "Public base",
        os.environ["EXTENSION_REF"],
        "local fixture",
        commit,
        "tree",
        tree,
        flush=True,
    )
    return commit, tree


def build_and_install(dist):
    build = dist.parent / "build"
    run("uv", "build", "--out-dir", build.resolve(), cwd=SOURCE)
    dist.mkdir()
    for pattern in ("*.whl", "*.tar.gz"):
        (artifact,) = build.glob(pattern)
        artifact.rename(dist / artifact.name)
    (wheel,) = dist.glob("*.whl")
    run(
        PYTHON,
        "-c",
        """
from pathlib import Path
import sys
sys.path.insert(0, "scripts")
from check_extension import check_wheel
check_wheel(Path("../extension").resolve(), Path(sys.argv[1]))
""",
        wheel.resolve(),
        cwd="host",
    )
    run(
        "uv",
        "pip",
        "install",
        "--no-deps",
        "--reinstall-package",
        PACKAGE,
        "--python",
        PYTHON,
        wheel,
    )
    run(PYTHON, "-I", "extension/tests/test_registration.py", "-v")
    run(
        PYTHON,
        "tools/scripts/candidate_dependencies.py",
        "--before",
        "before.json",
        "--output",
        "delta.json",
    )
    return wheel


def check_install(wheel):
    # Use the same interpreter as the Gateway. Source checkout imports would
    # otherwise allow a missing or stale asset in the wheel to go unnoticed.
    run(
        PYTHON,
        "-I",
        "-c",
        """
from importlib.metadata import distribution
from pathlib import Path
import sys, zipfile
import deerflow_extension_notebook_preview as package
dist = distribution("deerflow-extension-notebook-preview")
assert dist.version == "0.1.0"
assert Path(package.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
with zipfile.ZipFile(sys.argv[1]) as archive:
    assets = [n for n in archive.namelist() if n.startswith("deerflow_extension_notebook_preview/")]
    assert {"index.mjs", "parse.mjs", "ui_manifest.json"} <= {Path(n).name for n in assets}
    for name in assets:
        assert archive.read(name) == dist.locate_file(name).read_bytes(), name
    metadata, = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
    assert archive.read(metadata) == dist.locate_file(metadata).read_bytes()
print("Matched installed package files and metadata:", len(assets))
""",
        wheel,
    )


def chromium(wheel, wrong, host=HOST):
    check_install(wheel)
    print("Chromium input", host, wheel.name, digest(wheel), flush=True)
    proc = subprocess.run(
        [
            sys.executable,
            GATE,
            CONFIG,
            "--run-release-check",
            "--host",
            "host",
            "--wheel",
            wheel,
            "--python",
            PYTHON,
            "--host-sha",
            host,
        ],
        env={**os.environ, "PILOT_WRONG_PNG": "1" if wrong else "0"},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=600,
    )
    print(proc.stdout, flush=True)
    if wrong:
        assert proc.returncode != 0
        assert "Decoded PNG mismatch: " + WRONG in proc.stdout.splitlines()
        assert "decoded 1x1 " + WRONG in proc.stdout
    else:
        proc.check_returncode()
        assert "decoded 1664x946 " + digest(SOURCE / "tests/host/loss.png") in proc.stdout


def check_receipt(gate, case, source_sha, tree, wheel, failed=False):
    dist = wheel.parent
    result = case / "evidence.json"
    receipts = case / "receipts"
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    out = receipts / f"candidate-compatibility-{LABEL}-{attempt}" / "compatibility.json"
    os.environ.update(
        SOURCE_SHA=source_sha,
        SOURCE_TREE=tree,
        CANDIDATE_VERSION="0.1.0",
        MATRIX=json.dumps({"include": [TARGET]}),
        REQUIRED_STABLE_REFS="",
        RELEASE_CHECK="true",
    )
    if not failed:
        data = dict(
            schema_version=1,
            stage="candidate",
            source_repository=REPO,
            source_sha=source_sha,
            package=PACKAGE,
            version="0.1.0",
            host_ref=HOST,
            required=True,
            status="passed",
            wheel=wheel.name,
            wheel_sha256=digest(wheel),
            release_check="passed",
            dependency_delta=json.loads(Path("delta.json").read_text()),
            event=os.environ["GITHUB_EVENT_NAME"],
            run_url=f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}",
        )
        out.parent.mkdir(parents=True)
        out.write_text(json.dumps(data))
    try:
        gate.seal(SimpleNamespace(wheels=dist, sdists=dist, receipts=receipts, output=result))
    except ValueError as exc:
        if not failed or str(exc) != "missing or mismatched required receipt: baseline":
            raise
        assert not out.exists() and not result.exists()
        print("Required PNG check failed as expected, no receipt or sealed bundle.")
        return
    assert not failed, "A failed required gate produced evidence"
    evidence = json.loads(result.read_text())
    assert evidence["required_release_checks"] == {LABEL: "passed"}
    gate.verify_bundle(evidence, dist, expected_identity(tree, source_sha))
    print("Verified local fixture evidence", json.dumps(evidence, sort_keys=True))


def expected_identity(tree, commit):
    return dict(
        source_tree=tree,
        source_sha=commit,
        source_repository=REPO,
        version="0.1.0",
        devops_ref=DEVOPS,
        release_check=True,
        baseline_ref=HOST,
        required_stable_refs=[],
        event=os.environ["GITHUB_EVENT_NAME"],
        run_id=int(os.environ["GITHUB_RUN_ID"]),
        run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
    )


def advisory(gate, case, old):
    """Reuse the installation across adjacent hosts with identical dependency locks."""
    other = os.environ["ADVISORY_REF"]
    assert other != HOST and git("host", "rev-parse", "HEAD^") == other
    assert not git(
        "host",
        "diff",
        other,
        HOST,
        "--",
        "frontend",
        "backend/uv.lock",
        "backend/pyproject.toml",
        "backend/packages/harness/pyproject.toml",
    )
    dist = Path("candidate/dist")
    wheel = dist / old["wheel"]
    git("host", "switch", "--detach", other)
    try:
        chromium(wheel, wrong=True, host=other)
    finally:
        git("host", "switch", "--detach", HOST)
    assert digest(wheel) == old["wheel_sha256"]
    print(
        f"::warning::Advisory host {other} failed the intentional PNG mismatch check. No receipt."
    )
    targets = [TARGET, {"label": "advisory", "required": False, "host_ref": other}]
    os.environ.update(
        SOURCE_SHA=old["source_sha"],
        SOURCE_TREE=old["source_tree"],
        CANDIDATE_VERSION="0.1.0",
        MATRIX=json.dumps({"include": targets}),
        REQUIRED_STABLE_REFS="",
        RELEASE_CHECK="true",
    )
    receipts = Path("candidate/receipts")
    assert len(list(receipts.rglob("compatibility.json"))) == 1
    result = case / "evidence.json"
    gate.seal(SimpleNamespace(wheels=dist, sdists=dist, receipts=receipts, output=result))
    evidence = json.loads(result.read_text())
    assert evidence == old
    assert evidence["required_targets"] == [TARGET]
    gate.verify_bundle(evidence, dist, expected_identity(old["source_tree"], old["source_sha"]))
    print("Only the required host was counted. Both original digests still match.")


def main(mode):
    assert mode in {"candidate", "wrong-png", "changed-tree", "advisory"}
    for folder, ref in [
        ("pilot", "GITHUB_SHA"),
        ("extension", "EXTENSION_REF"),
        ("probe", "PROBE_REF"),
        ("tools", "DEVOPS_REF"),
        ("host", "BASELINE_REF"),
    ]:
        assert git(folder, "rev-parse", "HEAD") == os.environ[ref]
    sys.path.insert(0, str(ROOT / "tools"))
    from scripts import host_policy, release_candidate as gate

    if mode == "candidate":
        attach_probe()
    policy = host_policy.read_policy(CONFIG)
    assert policy.release_check and policy.host_ref == HOST and not policy.required_stable_refs
    project = tomllib.loads((SOURCE / "pyproject.toml").read_text())["project"]
    assert project["name"] == PACKAGE and project["version"] == "0.1.0"
    case = Path(mode)
    case.mkdir()
    if mode != "candidate":
        old = json.loads(Path("candidate/evidence.json").read_text())
        tree = git(SOURCE, "write-tree")
        expected = expected_identity(tree, old["source_sha"])
        gate.verify_bundle(old, Path("candidate/dist"), expected)
        print("Same tree accepted by verify_bundle without rerunning the browser.")
        if mode == "advisory":
            advisory(gate, case, old)
            return
        if mode == "wrong-png":
            wheel = Path("candidate/dist") / old["wheel"]
            chromium(wheel, wrong=True)
            assert digest(wheel) == old["wheel_sha256"]
            check_receipt(gate, case, old["source_sha"], tree, wheel, failed=True)
            return
        with (SOURCE / "README.md").open("a") as doc:
            doc.write("\nLocal tree-change control.\n")
    commit, tree = snapshot()
    if mode == "changed-tree":
        assert git(SOURCE, "diff", "--name-only", old["source_tree"], tree) == "README.md"
        try:
            gate.verify_bundle(old, Path("candidate/dist"), {**expected, "source_tree": tree})
        except ValueError as exc:
            assert str(exc) == "sealed candidate bundle identity mismatch"
            print("Changed tree rejected, rebuilding the wheel and rerunning Chromium.")
        else:
            raise AssertionError("Unexpected reuse of evidence after a README edit")
    wheel = build_and_install(case / "dist")
    before = digest(wheel)
    chromium(wheel, wrong=False)
    assert digest(wheel) == before
    check_receipt(gate, case, commit, tree, wheel)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run this pilot with assertions enabled")
    main(sys.argv[1])
