# PersistedQueue: Build and Validation

This document describes how to build and validate the **PersistedQueue** Python distribution locally, before publishing it to PyPI. Commands are written for **Windows CMD**, not PowerShell, using **Miniforge/Conda** and Python **3.12**.

The documented procedure was used for version **0.1.0**. The build, Twine checks, wheel inspection, isolated installation, and basic functional test passed. The complete five-phase regression suite still needs to be rerun as a release check.

> **Terminal convention:** Each section states which CMD window and Conda environment to use. VS Code terminals may have different active environments. Never infer the environment from another terminal.

## 1. Verify package metadata

From a **CMD window** with the development environment active:

```cmd
conda activate persisted-queue
cd /d C:\repos\jpjsm@github\persisted-queue
python --version
```

Check `pyproject.toml`:

- `[project]` name: `persistedqueue`
- Version: `0.1.0` for this release
- `requires-python = ">=3.12"` (3.12 is the version tested; this specifier also allows newer versions)
- `dependencies = []`: the **library** has no third-party runtime dependencies
- `license = "MIT"` and `license-files = ["LICENSE"]`
- Authors: `JP JOFRE SOFTWARE DEVELOPMENT AND CONSULTING LLC`
- Source package discovery: `src/persistedqueue/`

Check the repository URLs under `[project.urls]` against the actual GitHub repository:

```toml
[project.urls]
Homepage = "https://github.com/katedra-software/persisted-queue"
Repository = "https://github.com/katedra-software/persisted-queue"
Issues = "https://github.com/katedra-software/persisted-queue/issues"
```

The `LICENSE` copyright notice should identify the legal entity and year, for example:

```text
Copyright (c) 2026 JP JOFRE SOFTWARE DEVELOPMENT AND CONSULTING LLC
```

`blake3` in `environment.yml` belongs to the **Duplicate Finder example**, not the PersistedQueue library. `pytest==9.2.0` in `requirements-dev.txt` is for testing, not a runtime dependency.

## 2. Build

### Install the packaging tools

In the **development CMD window** (`persisted-queue` environment), at the repository root:

```cmd
python -m pip install --upgrade build twine
```

These are build and validation tools, not runtime requirements.

### Verify Python

```cmd
python --version
```

Expected: `Python 3.12.x`.

### Build the distributions

Before rebuilding the same version, remove old output so the `dist` directory cannot contain stale artifacts:

```cmd
if exist dist rmdir /s /q dist
python -m build
```

Expected files:

```text
dist/persistedqueue-0.1.0.tar.gz
dist/persistedqueue-0.1.0-py3-none-any.whl
```

`build` uses isolated build environments to install the build backend specified in `pyproject.toml` (`setuptools>=77` and `wheel`). The `py3-none-any` wheel is appropriate for a pure-Python distribution; supported Python versions are controlled separately by metadata.

The build may also create `build/` and `src/persistedqueue.egg-info/`. Keep generated outputs out of Git (for example, `/build/`, `/dist/`, and `*.egg-info/` in `.gitignore`).

## 3. Inspect

### Validate distribution metadata

Still in the **development CMD window**, at the repository root:

```cmd
python -m twine check dist\*
```

Expected: **PASSED** for both the wheel and source distribution. Twine validates distribution metadata and the rendered project description; it does **not** execute the library or guarantee that PyPI will accept an upload.

### Inspect package contents

```cmd
python -m zipfile -l dist\persistedqueue-0.1.0-py3-none-any.whl
```

Expected library files:

```text
persistedqueue/__init__.py
persistedqueue/bus.py
persistedqueue/exceptions.py
persistedqueue/message.py
persistedqueue/queue.py
persistedqueue/schema.py
```

Also expect `persistedqueue-0.1.0.dist-info/` with metadata and the MIT license. The wheel must **not** include `tests/`, `examples/`, or `docs/`. The source distribution (`.tar.gz`) **may** include the five core test modules; this was observed in the 0.1.0 build and is normal.

## 4. Install

### Create an isolated test environment

**Open a new Windows CMD window**. Do not reuse or assume the state of the VS Code development terminal.

```cmd
conda create -n persisted-queue-release-test python=3.12 -c conda-forge -y
conda activate persisted-queue-release-test
```

If that named environment already exists, activate it instead of creating it again. For a completely fresh validation, use a new environment name or recreate the test environment deliberately.

### Install the wheel

In the **release-test CMD window**:

```cmd
cd /d C:\repos\jpjsm@github\persisted-queue
python -m pip install --no-index --find-links=dist persistedqueue==0.1.0
```

`--no-index` prevents pip from using PyPI; `--find-links=dist` points it to the locally built wheel. For a previously used test environment, check that you are not merely retaining an older installation; a fresh environment is preferred.

### Verify installation

```cmd
python -m pip show persistedqueue
```

Check for:

- `Name: persistedqueue`
- `Version: 0.1.0`
- `License-Expression: MIT`
- `Location:` under the **release-test environment's** `Lib\site-packages`
- An empty `Requires:` field

Now leave the repository so the import check cannot accidentally pick up local project code:

```cmd
cd /d %TEMP%
python -c "import persistedqueue; print(persistedqueue.__file__)"
```

Expected path: `...\envs\persisted-queue-release-test\Lib\site-packages\persistedqueue\__init__.py`.

### Functional test

**Stay in the release-test CMD window**, with `persisted-queue-release-test` active and the current directory outside the repository. Paste this **entire command on one line**:

```cmd
python -c "from persistedqueue import MessageBus; bus = MessageBus(':memory:'); q = bus.create_queue('test'); m = q.post(b'Hello PyPI'); c = q.claim('worker-1'); assert c == m; q.complete('worker-1', c); bus.close(); print('PersistedQueue functional test PASSED')"
```

Expected:

```text
PersistedQueue functional test PASSED
```

This exercises the installed package's public API: open bus, create queue, post, claim, complete, and close. It uses an in-memory SQLite database and creates no persistent queue file. The test passed for the locally installed 0.1.0 wheel.

## 5. Run the complete library regression suite

**Return to the development CMD window**, or open a new CMD window and activate the **development** environment explicitly:

```cmd
conda activate persisted-queue
cd /d C:\repos\jpjsm@github\persisted-queue
python -m pytest tests -v
```

All five phases (`test_phase1.py` through `test_phase5.py`) must pass before release. This checks the repository implementation; the isolated functional test above checks the installed artifact. These are complementary validations.

Optional: run the Duplicate Finder example's separate test suite, which requires the example dependencies such as `blake3`:

```cmd
python -m pytest examples\duplicate_finder_tests -v
```

The example suite previously reported **101 passing tests**, but that result is not a substitute for a fresh release run.

## 6. Release readiness checklist

- [ ] `pyproject.toml`, `README.md`, and `LICENSE` reviewed
- [ ] Repository URLs and version verified
- [ ] Build produced one wheel and one source distribution
- [ ] `python -m twine check dist\*` passed for both
- [ ] Wheel contents inspected; examples and tests absent from wheel
- [ ] Wheel installed into a clean Python 3.12 environment
- [ ] Installed-package import path points to `site-packages`
- [ ] Installed-package functional test passed
- [ ] All five core regression phases passed
- [ ] Git working tree reviewed; packaging changes committed

**Do not upload based on this checklist alone.** Publishing (GitHub Actions, PyPI Trusted Publishing, release tags, and the first upload) belongs in a separate release procedure, for example `docs/en/RELEASING.md`. PyPI distribution versions cannot simply be overwritten after publication.
