"""Owned Windows process inspection during natural exit; no model calls."""
import ctypes
import errno
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

RUNTIME = Path(__file__).resolve().parents[2] / "desktop/runtime"
sys.path.insert(0, str(RUNTIME / "src"))
from lodestone_machinery import portable_process as native
from lodestone_machinery import loom_runtime as runtime


def winerror(code):
    # Match ctypes.WinError's PermissionError classification on non-Windows
    # hosts too, so the refusal contract runs on every supported native job.
    error = PermissionError(errno.EACCES, "native inspection denied")
    error.winerror = code
    return error


class SnapshotExitContractTests(unittest.TestCase):
    def setUp(self):
        self.last_error = 5
        for patcher in (patch.object(native.ctypes, "get_last_error", side_effect=lambda: self.last_error, create=True),
                        patch.object(native.ctypes, "WinError", side_effect=winerror, create=True)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def owned(self, pids=(7,)):
        child = object.__new__(native.WindowsJobProcess)
        def belongs(process, job, result):
            result._obj.value = 1
            return 1
        def memory(process, counters, size):
            counters._obj.WorkingSetSize = 4096
            return 1
        def image(process, flags, buffer, length):
            buffer.value = sys.executable
            return 1
        kernel = SimpleNamespace(OpenProcess=Mock(side_effect=lambda access, inherit, pid: pid + 100),
            IsProcessInJob=Mock(side_effect=belongs), QueryFullProcessImageNameW=Mock(side_effect=image),
            WaitForSingleObject=Mock(return_value=0), CloseHandle=Mock())
        child.api = SimpleNamespace(kernel=kernel, check=native._WindowsAPI.check,
            w=SimpleNamespace(BOOL=ctypes.c_int, DWORD=ctypes.c_uint32),
            psapi=SimpleNamespace(GetProcessMemoryInfo=Mock(side_effect=memory)))
        child._job, child._member_handles, child._sampled_members = 1, {}, {}
        child.pid, child._process = 7, 70
        child._member_evidence_truncated = False
        child.pids = Mock(return_value=list(pids))
        child._member_identity = Mock(side_effect=lambda process, pid: (pid, 1000 + pid))
        return child

    def fail_image(self, child):
        child.api.kernel.QueryFullProcessImageNameW.side_effect = None
        child.api.kernel.QueryFullProcessImageNameW.return_value = 0

    def test_image_failure_omits_only_exact_signaled_owned_handle(self):
        child = self.owned()
        self.fail_image(child)
        with patch.object(native.time, "monotonic", side_effect=[0, .025]):
            self.assertEqual(child.snapshot(), [])
        self.assertEqual(child.api.kernel.WaitForSingleObject.call_args.args, (107, 75))
        child._member_identity.assert_called_once_with(107, 7)
        self.assertEqual(child._member_handles, {(7, 1007): 107})
        child.api.kernel.CloseHandle.assert_not_called()  # stop still owns completion custody

    def test_memory_failure_uses_same_confirmed_exit_rule(self):
        child = self.owned()
        child.api.psapi.GetProcessMemoryInfo.side_effect = None
        child.api.psapi.GetProcessMemoryInfo.return_value = 0
        self.assertEqual(child.snapshot(), [])
        child.api.kernel.QueryFullProcessImageNameW.assert_not_called()
        self.assertEqual(child.api.kernel.WaitForSingleObject.call_args.args[0], 107)

    def test_live_process_keeps_original_image_api_and_error(self):
        child = self.owned()
        self.fail_image(child)
        child.api.kernel.WaitForSingleObject.return_value = 258
        with self.assertRaises(PermissionError) as caught:
            child.snapshot()
        error = caught.exception
        self.assertEqual((error.errno, error.winerror), (errno.EACCES, 5))
        self.assertEqual(runtime._native_inspection_details(error), {
            "api": "QueryFullProcessImageNameW", "pid": 7, "errno": errno.EACCES,
            "winerror": 5, "wait_result": 258})
        self.assertIn("QueryFullProcessImageNameW", error.__notes__[0])
        self.assertEqual(child._member_handles, {(7, 1007): 107})

    def test_failed_wait_does_not_replace_original_memory_api_error(self):
        child = self.owned()
        child.api.psapi.GetProcessMemoryInfo.side_effect = None
        child.api.psapi.GetProcessMemoryInfo.return_value = 0
        def failed_wait(*args):
            self.last_error = 6
            return 0xffffffff
        child.api.kernel.WaitForSingleObject.side_effect = failed_wait
        with self.assertRaises(PermissionError) as caught:
            child.snapshot()
        self.assertEqual(runtime._native_inspection_details(caught.exception), {
            "api": "GetProcessMemoryInfo", "pid": 7, "errno": errno.EACCES,
            "winerror": 5, "wait_result": 0xffffffff, "wait_winerror": 6})

    def test_unexpected_wait_result_does_not_establish_exit(self):
        child = self.owned()
        self.fail_image(child)
        child.api.kernel.WaitForSingleObject.return_value = 0x80
        with self.assertRaises(PermissionError) as caught:
            child.snapshot()
        self.assertEqual(caught.exception.native_wait_result, 0x80)

    def test_completion_grace_is_one_deadline_for_all_members(self):
        child = self.owned((7, 8))
        self.fail_image(child)
        with patch.object(native.time, "monotonic", side_effect=[0, .025, .101]):
            self.assertEqual(child.snapshot(), [])
        self.assertEqual([call.args for call in child.api.kernel.WaitForSingleObject.call_args_list],
                         [(107, 75), (108, 0)])

    def test_repeated_identity_waits_current_verified_handle_and_closes_duplicate(self):
        child = self.owned()
        child._member_handles = {(7, 1007): 99}
        self.fail_image(child)
        child.api.kernel.WaitForSingleObject.side_effect = [258, 0]
        self.assertEqual(child.snapshot(), [])
        self.assertEqual([call.args[0] for call in child.api.kernel.WaitForSingleObject.call_args_list], [99, 107])
        self.assertEqual(child._member_handles, {(7, 1007): 99})
        child._member_identity.assert_called_once_with(107, 7)
        child.api.kernel.CloseHandle.assert_called_once_with(107)

    def test_unverified_identity_never_uses_exit_fallback(self):
        child = self.owned()
        child._member_identity.side_effect = OSError("creation identity unavailable")
        with self.assertRaisesRegex(OSError, "identity unavailable"):
            child.snapshot()
        child.api.kernel.WaitForSingleObject.assert_not_called()
        child.api.psapi.GetProcessMemoryInfo.assert_not_called()
        child.api.kernel.CloseHandle.assert_called_once_with(107)

    def test_job_membership_failure_never_uses_exit_fallback(self):
        child = self.owned()
        child.api.kernel.IsProcessInJob.side_effect = None
        child.api.kernel.IsProcessInJob.return_value = 0
        with self.assertRaises(PermissionError):
            child.snapshot()
        child._member_identity.assert_not_called()
        child.api.kernel.WaitForSingleObject.assert_not_called()

    def denied(self, pids=(7,)):
        child = self.owned(pids)
        child.api.kernel.OpenProcess.side_effect = lambda access, inherit, pid: (
            pid + 200 if access == 0x101000 else 0)
        return child

    def test_openprocess_access_denied_is_not_inferred_as_exit(self):
        child = self.owned()
        child.api.kernel.OpenProcess.side_effect = None
        child.api.kernel.OpenProcess.return_value = 0
        with self.assertRaises(PermissionError) as caught:
            child.snapshot()
        self.assertEqual(caught.exception.winerror, 5)
        self.assertEqual(runtime._native_inspection_details(caught.exception), {
            "api": "OpenProcess", "pid": 7, "errno": errno.EACCES, "winerror": 5})
        self.assertEqual(child.api.kernel.OpenProcess.call_args_list,
                         [call(0x100410, False, 7), call(0x101000, False, 7)])
        child.api.kernel.WaitForSingleObject.assert_not_called()
        child.api.kernel.CloseHandle.assert_not_called()

    def test_denied_open_root_uses_exact_reopen_and_still_samples_other_members(self):
        child = self.owned((7, 8))
        kernel = child.api.kernel
        kernel.OpenProcess.side_effect = [0, 207, 108]
        self.assertEqual(child.snapshot(), [{"pid": 8, "rss_bytes": 4096, "zombie": False}])
        self.assertEqual(kernel.OpenProcess.call_args_list, [
            call(0x100410, False, 7), call(0x101000, False, 7), call(0x100410, False, 8)])
        self.assertEqual(kernel.IsProcessInJob.call_args_list[0].args[:2], (207, child._job))
        self.assertEqual(child._member_identity.call_args_list, [call(207, 7), call(70, 7), call(108, 8)])
        self.assertEqual(kernel.WaitForSingleObject.call_args.args[0], 207)
        self.assertEqual([x.args[0] for x in child.api.psapi.GetProcessMemoryInfo.call_args_list], [108])
        self.assertEqual(child._member_handles, {(8, 1008): 108})
        kernel.CloseHandle.assert_called_once_with(207)

    def test_denied_open_retained_descendant_preserves_stop_handle(self):
        child = self.denied((8,))
        child._member_handles = {(8, 1008): 88}
        kernel = child.api.kernel
        kernel.WaitForSingleObject.side_effect = [258, 0]
        with patch.object(native.time, "monotonic", side_effect=[0, .01, .02, .025, .085]):
            self.assertEqual(child.snapshot(), [])
        self.assertEqual(kernel.WaitForSingleObject.call_args_list, [call(88, 0), call(208, 75)])
        self.assertEqual(child._member_handles, {(8, 1008): 88})
        kernel.CloseHandle.assert_called_once_with(208)
        child.api.psapi.GetProcessMemoryInfo.assert_not_called()

    def test_denied_open_rejects_unverified_or_reused_identity(self):
        for kind in ("foreign", "job_error", "unknown", "reused", "identity_error", "root_mismatch", "zero"):
            with self.subTest(kind=kind):
                pid = 8 if kind in ("unknown", "reused") else 7
                child = self.denied((pid,))
                kernel = child.api.kernel
                if kind in ("foreign", "job_error"):
                    kernel.IsProcessInJob.side_effect = None
                    kernel.IsProcessInJob.return_value = int(kind == "foreign")
                elif kind == "reused":
                    child._member_handles = {(8, 999): 88}
                    kernel.WaitForSingleObject.return_value = 258
                elif kind == "identity_error":
                    child._member_identity.side_effect = OSError("private")
                elif kind == "root_mismatch":
                    child._member_identity.side_effect = [(7, 1007), (7, 999)]
                elif kind == "zero":
                    child._member_identity.side_effect = [(7, 0), (7, 0)]
                with self.assertRaises(PermissionError) as caught:
                    child.snapshot()
                self.assertEqual(runtime._native_inspection_details(caught.exception),
                                 {"api": "OpenProcess", "pid": pid, "errno": errno.EACCES, "winerror": 5})
                self.assertEqual(kernel.WaitForSingleObject.call_args_list,
                                 [call(88, 0)] if kind == "reused" else [])
                kernel.CloseHandle.assert_called_once_with(pid + 200)
                child.api.psapi.GetProcessMemoryInfo.assert_not_called()

    def test_denied_open_refuses_live_unexpected_and_failed_wait(self):
        for result in (258, 0x80, 0xffffffff):
            with self.subTest(result=result):
                self.last_error = 5
                child = self.denied()
                def wait(handle, delay):
                    self.last_error = 6
                    return result
                child.api.kernel.WaitForSingleObject.side_effect = wait
                with self.assertRaises(PermissionError) as caught:
                    child.snapshot()
                expected = {"api": "OpenProcess", "pid": 7, "errno": errno.EACCES,
                            "winerror": 5, "wait_result": result}
                if result == 0xffffffff:
                    expected["wait_winerror"] = 6
                self.assertEqual(runtime._native_inspection_details(caught.exception), expected)
                child.api.kernel.CloseHandle.assert_called_once_with(207)

    def test_denied_open_cannot_extend_shared_grace_or_accept_a_late_signal(self):
        child = self.denied((7, 8))
        with patch.object(native.time, "monotonic", side_effect=[0, .01, .02, .025, .09, .101]):
            with self.assertRaises(PermissionError):
                child.snapshot()
        self.assertEqual(child.api.kernel.WaitForSingleObject.call_args_list, [call(207, 75)])
        self.assertEqual(child.api.kernel.OpenProcess.call_count, 3)
        child = self.denied()
        with patch.object(native.time, "monotonic", side_effect=[0, .01, .02, .025, .101]):
            with self.assertRaises(PermissionError):
                child.snapshot()
        child.api.kernel.CloseHandle.assert_called_once_with(207)

    def test_other_open_errors_keep_existing_behavior(self):
        for code, disappeared in ((87, True), (87, False), (6, True)):
            with self.subTest(code=code, disappeared=disappeared):
                self.last_error = code
                child = self.denied()
                child.pids.side_effect = [[7], [] if disappeared else [7]]
                if code == 87 and disappeared:
                    self.assertEqual(child.snapshot(), [])
                else:
                    with self.assertRaises(OSError) as caught:
                        child.snapshot()
                    self.assertEqual(caught.exception.winerror, code)
                child.api.kernel.OpenProcess.assert_called_once_with(0x100410, False, 7)
                child.api.kernel.WaitForSingleObject.assert_not_called()

    def test_denied_live_sample_preserves_partial_and_runs_stop(self):
        child = self.denied()
        child.api.kernel.WaitForSingleObject.return_value = 258
        child.poll, child.returncode = Mock(return_value=None), None
        child.stop = Mock(return_value={"confirmed_stopped": True})
        child.memory_observation = Mock(return_value={"windows_job_memory_limit_notified": False})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            bridge = object.__new__(runtime.LoomBridge)
            config = {"python": sys.executable, "backend": "ollama_qwen3_base", "wall_seconds": 5,
                      "max_rss_bytes": 256 * 1024 * 1024, "runs_dir": str(root)}
            (root / "partial.json").write_text(json.dumps({"response": "partial", "generated_tokens": 3}))
            with patch.object(runtime, "launch_worker", return_value=child):
                result = bridge._worker(config, root, {"fixture": True}, lambda: False)
            self.assertEqual(json.loads((root / "supervisor.json").read_bytes()), result)
        child.stop.assert_called_once_with()
        self.assertEqual((result["status"], result["response"]), ("FAILED", "partial"))
        observation = result["observation"]
        self.assertEqual(observation["generated_tokens"], 3)
        self.assertEqual(observation["rss_valid_sample_count"], 0)
        self.assertEqual(observation["native_inspection_error"], {
            "api": "OpenProcess", "pid": 7, "errno": errno.EACCES, "winerror": 5, "wait_result": 258})


class SamplingFailureReceiptTests(unittest.TestCase):
    def failed_worker(self, error):
        with tempfile.TemporaryDirectory(prefix="Loom sampling receipt ") as temporary:
            root = Path(temporary).resolve()
            bridge = object.__new__(runtime.LoomBridge)
            bridge._lock, bridge._unsafe_groups = threading.Lock(), set()
            config = {"python": sys.executable, "backend": "ollama_qwen3_base", "wall_seconds": 5,
                      "max_rss_bytes": 256 * 1024 * 1024, "runs_dir": str(root)}
            with patch.object(runtime, "launch_worker", side_effect=error):
                result = bridge._worker(config, root, {"fixture": True}, lambda: False)
            self.assertEqual(json.loads((root / "supervisor.json").read_bytes()), result)
            self.assertEqual(result["status"], "FAILED")
            return result["observation"]

    def test_openprocess_details_without_inventing_a_wait(self):
        error = winerror(5)
        error.native_api, error.native_pid = "OpenProcess", 7
        observation = self.failed_worker(error)
        self.assertEqual(observation["native_inspection_error"],
                         {"api": "OpenProcess", "pid": 7, "errno": errno.EACCES, "winerror": 5})
        self.assertNotIn("native inspection denied", json.dumps(observation))
        error.native_wait_result = 2 ** 32
        self.assertIsNone(runtime._native_inspection_details(error))

    def test_native_error_details_survive_supervisor_json_without_text(self):
        error = winerror(5)
        error.native_api, error.native_pid = "QueryFullProcessImageNameW", 77
        error.native_wait_result, error.native_wait_winerror = 0xffffffff, 6
        error.private_path = "private source must not be recorded"
        observation = self.failed_worker(error)
        self.assertEqual(observation["reason"], "supervisor_error:PermissionError")
        self.assertEqual(observation["native_inspection_error"], {
            "api": "QueryFullProcessImageNameW", "pid": 77, "errno": errno.EACCES,
            "winerror": 5, "wait_result": 0xffffffff, "wait_winerror": 6})
        self.assertNotIn(error.private_path, json.dumps(observation))

    def test_unknown_exception_has_no_native_details(self):
        observation = self.failed_worker(OSError("private arbitrary exception text"))
        self.assertNotIn("native_inspection_error", observation)
        self.assertNotIn("private arbitrary", json.dumps(observation))

    def test_malformed_or_unbounded_details_are_not_serialized(self):
        for api, pid in (("arbitrary/path", 1), ("GetProcessMemoryInfo", "private/path"),
                         ("GetProcessMemoryInfo", 2 ** 100), ("GetProcessMemoryInfo", True)):
            with self.subTest(api=api, pid=pid):
                error = winerror(5)
                error.native_api, error.native_pid, error.native_wait_result = api, pid, 258
                self.assertIsNone(runtime._native_inspection_details(error))


CHILD = r'''
import os, subprocess, sys, time
from pathlib import Path
mode = sys.argv[1]
if mode == 'parent':
    children = [subprocess.Popen([sys.executable, '-B', __file__, str(i)]) for i in range(8)]
    while True:
        time.sleep(.01)
else:
    Path('ready-' + mode).write_text(str(os.getpid()), encoding='ascii')
    while not Path('exit').exists():
        time.sleep(.005)
    time.sleep(.025)
'''


@unittest.skipUnless(sys.platform == "win32", "Native Windows natural-exit inspection")
class NativeSnapshotExitTests(unittest.TestCase):
    def test_natural_descendant_exit_does_not_abort_owned_sampling(self):
        with tempfile.TemporaryDirectory(prefix="Loom snapshot ü ") as temporary:
            root = Path(temporary)
            script = root / "child.py"
            script.write_bytes(CHILD.encode())
            child, handles = None, []
            try:
                with (root / "out").open("wb") as out, (root / "err").open("wb") as err:
                    child = native.WindowsJobProcess([sys.executable, "-B", str(script), "parent"],
                        cwd=str(root), env=runtime._environment("ollama_qwen3_base"), stdout=out, stderr=err,
                        max_memory_bytes=512 * 1024 * 1024)
                deadline = time.monotonic() + 10
                while True:
                    try:
                        descendants = {int((root / ("ready-" + str(i))).read_text()) for i in range(8)}
                        break
                    except (FileNotFoundError, ValueError):
                        if time.monotonic() >= deadline:
                            self.fail("Natural-exit descendants did not become ready")
                        time.sleep(.01)
                observed = child.snapshot()
                self.assertTrue(descendants <= {row["pid"] for row in observed})
                self.assertTrue(all(row["rss_bytes"] > 0 for row in observed if row["pid"] in descendants))
                for pid in descendants:
                    handle = child.api.check(child.api.kernel.OpenProcess(0x100000 | 0x1000, False, pid))
                    handles.append(handle)
                    belongs = child.api.w.BOOL()
                    child.api.check(child.api.kernel.IsProcessInJob(handle, child._job, ctypes.byref(belongs)))
                    self.assertTrue(belongs.value)
                    self.assertEqual(child._member_identity(handle, pid)[0], pid)
                (root / "exit").write_bytes(b"exit authored descendants")
                deadline = time.monotonic() + 5
                child.snapshot()  # Always exercise sampling, even after scheduler-delayed exit.
                samples = 1
                while not all(child.api.kernel.WaitForSingleObject(handle, 0) == 0 for handle in handles):
                    self.assertLess(time.monotonic(), deadline, "Natural descendant exit exceeded bound")
                    self.assertLess(samples, 10000)
                    child.snapshot()  # Any real API failure fails the regression, without a retry.
                    samples += 1
                self.assertGreater(samples, 0)
                self.assertFalse(descendants & {row["pid"] for row in child.snapshot()})
                result = child.stop()
                self.assertTrue(result["confirmed_stopped"], result)
                (root / "err").unlink()  # No delayed cleanup or retry after confirmation.
            finally:
                if child is not None:
                    try:
                        child.stop()
                    finally:
                        child.close()
                        for handle in handles:
                            child.api.kernel.CloseHandle(handle)


@unittest.skipUnless(sys.platform == "win32", "Native Windows limited-rights exit probe")
class NativeOpenExitTests(unittest.TestCase):
    def probe(self, child, pid, *, owned=True, exiting=False):
        # Inject one denial. The limited open, Job check, identity, waits and
        # closes all use real process handles. This does not assume the OS
        # will spontaneously return ERROR_ACCESS_DENIED on a particular run.
        kernel = child.api.kernel
        full, limited = 0x100000 | 0x400 | 0x10, 0x100000 | 0x1000
        real_open, real_wait = kernel.OpenProcess, kernel.WaitForSingleObject
        real_close = kernel.CloseHandle
        real_check = child._require_denied_open_exit
        attempts, handles, waits, closed = [], [], [], []

        def denied_open(access, inherit, candidate):
            if candidate != pid:
                return real_open(access, inherit, candidate)
            attempts.append((access, inherit))
            if len(attempts) == 1:
                self.assertEqual((access, inherit), (full, False))
                ctypes.set_last_error(5)
                return None
            self.assertEqual(attempts, [(full, False), (limited, False)])
            handle = real_open(access, inherit, candidate)
            handles.append(handle)
            return handle

        def wait(handle, milliseconds):
            if handle not in handles:
                return real_wait(handle, milliseconds)
            self.assertFalse(closed)
            self.assertTrue(0 <= milliseconds <= 100)
            self.assertTrue(owned)
            identity.assert_any_call(handle, pid)
            if exiting:
                # Start teardown only after the limited handle is bound.
                # Use the fixture's original launch handle for termination.
                self.assertEqual(pid, child.pid)
                child.api.check(kernel.TerminateProcess(child._process, 23))
            state = real_wait(handle, milliseconds)
            waits.append(state)
            return state

        def close(handle):
            result = real_close(handle)
            if handle in handles:
                closed.append((handle, bool(result)))
            return result

        def observe_check(candidate, deadline):
            # A later Job member can reuse the same handle number. Observe
            # only this reopen, including its finally on a refused sample.
            self.assertEqual(candidate, pid)
            with patch.object(kernel, "WaitForSingleObject", wait), \
                    patch.object(kernel, "CloseHandle", close):
                return real_check(candidate, deadline)

        with patch.object(kernel, "OpenProcess", denied_open), \
                patch.object(child, "_require_denied_open_exit", observe_check), \
                patch.object(kernel, "IsProcessInJob", wraps=kernel.IsProcessInJob) as membership, \
                patch.object(child, "_member_identity", wraps=child._member_identity) as identity:
            if exiting:
                self.assertNotIn(pid, {row["pid"] for row in child.snapshot()})
            else:
                with self.assertRaises(PermissionError) as caught:
                    child.snapshot()
                self.assertEqual(caught.exception.winerror, 5)
                if owned:
                    details = runtime._native_inspection_details(caught.exception)
                    self.assertEqual((details["api"], details["pid"], details["wait_result"]),
                                     ("OpenProcess", pid, 258))
        self.assertEqual(len(handles), 1)
        self.assertTrue(handles[0])
        self.assertEqual(closed, [(handles[0], True)])
        self.assertIn((handles[0], child._job), [c.args[:2] for c in membership.call_args_list])
        if owned:
            self.assertEqual(waits, [0 if exiting else 258])
        else:
            self.assertEqual(waits, [])

    def test_minimal_reopen_foreign_live_and_exiting(self):
        with tempfile.TemporaryDirectory(prefix="Loom open ") as temporary:
            root = Path(temporary)
            script = """
import subprocess, sys
subprocess.run([sys.executable, '-I', '-B', '-S', '-c', '''
import os, time
from pathlib import Path
Path('pid').write_text(str(os.getpid()), encoding='ascii')
Path('pid').rename('ready')
time.sleep(30)
'''], check=True)
"""
            limit = 256 * 1024 * 1024
            with (root / "out").open("wb") as out, (root / "err").open("wb") as err:
                child = native.WindowsJobProcess([sys.executable, "-I", "-B", "-S", "-c", script],
                    cwd=str(root), env=runtime._environment("ollama_qwen3_base"), stdout=out,
                    stderr=err, max_memory_bytes=limit)
            try:
                deadline = time.monotonic() + 10
                while not (root / "ready").exists():
                    self.assertIsNone(child.poll())
                    self.assertLess(time.monotonic(), deadline, "Fixture failed to start")
                    time.sleep(.01)
                descendant = int((root / "ready").read_text(encoding="ascii"))
                sampled = {r["pid"] for r in child.snapshot() if r["rss_bytes"] > 0}
                self.assertNotEqual(child.pid, descendant)
                self.assertTrue({child.pid, descendant} <= sampled)
                kernel = child.api.kernel
                foreign = child.api.check(kernel.GetProcessId(kernel.GetCurrentProcess()))
                # Simulate a stale PID list pointing at our supervisor, outside the child Job.
                with patch.object(child, "pids", return_value=[foreign]):
                    self.probe(child, foreign, owned=False)
                # Refusing a live descendant must leave its stop handle intact.
                (binding,) = [key for key in child._member_handles if key[0] == descendant]
                held = child._member_handles[binding]
                self.probe(child, descendant)
                self.assertEqual(child._member_handles[binding], held)
                self.assertEqual(kernel.WaitForSingleObject(held, 0), 258)
                self.probe(child, child.pid)
                self.assertIsNone(child.poll())
                self.assertTrue(any(r["pid"] == child.pid and r["rss_bytes"] > 0 for r in child.snapshot()))
                self.probe(child, child.pid, exiting=True)
                self.assertEqual(child.poll(), 23)
                self.assertEqual(child.memory_observation()["windows_job_commit_limit_bytes"], limit)
                result = child.stop()
                self.assertTrue(result["confirmed_stopped"], result)
                self.assertFalse(child._member_handles)
                (root / "err").unlink()
            finally:
                try:
                    if child.poll() is None:
                        child.stop()
                finally:
                    child.close()


if __name__ == "__main__":
    unittest.main()
