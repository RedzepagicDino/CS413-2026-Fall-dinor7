# LAMBDA-studio in-memory database

Requires Python 3.12+ and Flask. Install with `python3.12 -m pip install -r requirements.txt`.
Run `python3.12 run_studio.py`, open http://127.0.0.1:8000, and run tests using
`python3.12 -m unittest discover -s tests -v`.

The REST base URL is `/api/v1`. Data exists only while this process runs.
Limits: source 100,000 characters; description 2,000; 100 items/page; 200
cases/collection; and 500 programs or collections. The database never parses
or executes LAMBDA source; clients send stored test snapshots to LAMBDA3.

`run_studio.py` also starts the Assign07 LAMBDA3 RPC service on port 8001, so
the browser's **Run collection** button works with one command.
