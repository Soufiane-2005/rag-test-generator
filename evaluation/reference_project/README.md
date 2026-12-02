# Reference project for evaluation

This small, single-module FastAPI order application is a reference target for the test-generation prototype. It contains independent calculation functions, a service/repository interaction, and HTTP routes. Keeping the application in `app.py` makes it compatible with the current generator, which evaluates one Python module at a time.

The tests in `tests/test_reference_app.py` are manually authored reference tests covering unit behavior, service/repository integration, and API responses. They are a reusable baseline; no generated-versus-manual comparison or experimental score is included here.

## Run the reference tests

From this directory, create/activate a virtual environment, install the dependencies, and run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -v
```

## Use as generator input

Submit `app.py` as the Python source. Select `create_order` for API tests; the backend statically detects its literal FastAPI route. `calculate_order_total` and `OrderService.place_order` are suitable candidates for unit or same-file integration generation.

The reference tests are not included in the generator request: compare them separately as an academic evaluation activity. The generator currently cannot recreate a multi-file application or automatically run an arbitrary project's manually maintained suite.
