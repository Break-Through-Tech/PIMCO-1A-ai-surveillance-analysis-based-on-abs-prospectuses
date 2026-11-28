"""One cancellable query process, isolated from Streamlit session state."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path


class QueryJob:
    def __init__(self, question, **filters):
        self._directory = tempfile.TemporaryDirectory(prefix="abs-query-")
        directory = Path(self._directory.name)
        self._result_path = directory / "result.json"
        request = directory / "request.json"
        request.write_text(json.dumps({"question": question, "filters": filters}), encoding="utf-8")
        try:
            self.process = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), str(request), str(self._result_path)],
                cwd=Path(__file__).resolve().parents[1],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except BaseException:
            self._directory.cleanup()
            raise

    def done(self):
        return self.process.poll() is not None

    def result(self):
        if not self.done():
            raise RuntimeError("Query is still running")
        if self.process.returncode:
            raise RuntimeError("Query worker failed")
        return json.loads(self._result_path.read_text(encoding="utf-8"))

    def close(self):
        process = getattr(self, "process", None)
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)
        self._directory.cleanup()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def worker(request_path, result_path):
    from rag_pipeline import run_pipeline
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    result = run_pipeline(request["question"], **request["filters"])
    Path(result_path).write_text(json.dumps(result, default=str), encoding="utf-8")


if __name__ == "__main__":
    worker(*sys.argv[1:])
