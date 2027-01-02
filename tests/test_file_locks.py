import tempfile
import threading
import time
import unittest
from pathlib import Path

from scripts.file_locks import file_lock


class FileLockTests(unittest.TestCase):
    def test_first_concurrent_locks_on_empty_file_do_not_write_into_locked_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fresh.lock"
            start = threading.Barrier(2)
            state_lock = threading.Lock()
            active = 0
            peak_active = 0
            errors = []

            def acquire():
                nonlocal active, peak_active
                try:
                    start.wait(timeout=5)
                    with file_lock(path):
                        with state_lock:
                            active += 1
                            peak_active = max(peak_active, active)
                        time.sleep(0.05)
                        with state_lock:
                            active -= 1
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=acquire) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=12)

            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(errors, [])
            self.assertEqual(peak_active, 1)
            self.assertEqual(path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
