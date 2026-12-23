## MODIFIED Requirements

### Requirement: Load only the Factory package from the Factory folder

The Factory command, the trace command and the landing tool SHALL load
the `neumann_factory` package from the checkout that contains them. They SHALL
NOT load any other module from that checkout, so that no stray file there runs
before the Factory checks its own files.

#### Scenario: A stray file has the name of a standard-library module

- **WHEN** the Factory folder or `tools/` holds a file such as `hashlib.py` or `argparse.py` and one of these commands runs
- **THEN** the command uses the standard library's module and the stray file does not run
- **AND** the same holds under `python -I`

#### Scenario: Python does not search the script's folder

- **WHEN** the command runs under `python -I` or with `PYTHONSAFEPATH` set
- **THEN** it still loads the package beside it

#### Scenario: Another Factory package is on the search path

- **WHEN** `PYTHONPATH` names a folder with a different `neumann_factory` package
- **THEN** the command loads the package beside it

#### Scenario: A planted module stands beside a module of the package

- **WHEN** the package folder holds a folder or compiled module with the name of one of its own modules, such as `role/` beside `role.py`
- **THEN** every command refuses and names it before any of its code runs

#### Scenario: The search path names a Factory folder

- **WHEN** `PYTHONPATH` names the Factory folder or its `tools/` folder, by a relative or an absolute path, and that folder holds a stray module that Python does not load while it starts
- **THEN** each of these commands uses the standard library's module and the stray file does not run
