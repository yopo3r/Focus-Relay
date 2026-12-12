import os
import signal
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shutdown  # noqa: E402


class ShutdownTests(unittest.TestCase):
    def test_signals_call_on_end_and_can_be_restored(self):
        if sys.platform.startswith("win"):
            self.skipTest("señales POSIX")
        old = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
        got = []
        try:
            done = shutdown.install_signals(got.append, [signal.SIGTERM, signal.SIGHUP])
            self.assertEqual(set(done), {signal.SIGTERM, signal.SIGHUP})
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
            signal.getsignal(signal.SIGHUP)(signal.SIGHUP, None)
            self.assertEqual(got, ["señal SIGTERM", "señal SIGHUP"])
        finally:
            for s, h in old.items():
                signal.signal(s, h)

    def test_pump_reschedules_itself(self):
        calls = []

        class Root:
            def after(self, ms, fn):
                calls.append(ms)
                if len(calls) < 3:
                    fn()
        shutdown.pump(Root(), 250)
        self.assertEqual(calls, [250, 250, 250])

    def test_windows_hook_is_noop_elsewhere(self):
        if not sys.platform.startswith("win"):
            self.assertFalse(shutdown.install_windows_hook(lambda r: None))

    def test_sigterm_ends_a_real_process_immediately(self):
        if sys.platform.startswith("win"):
            self.skipTest("señales POSIX")
        import subprocess
        import time
        code = ("import sys,os,time;sys.path.insert(0,%r);import shutdown;"
                "shutdown.install_signals(lambda r: os._exit(0));print('ok',flush=True);"
                "[time.sleep(0.01) for _ in range(1000)]" % os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        self.assertEqual(p.stdout.readline().strip(), b"ok")
        t0 = time.time()
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=3), 0)
        self.assertLess(time.time() - t0, 1.0)


if __name__ == "__main__":
    unittest.main()
