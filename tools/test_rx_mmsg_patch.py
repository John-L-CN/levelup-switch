#!/usr/bin/env python3
"""Regression tests for the 9008 libjuice MMSG32 devoptab_list[] fix.

9007 declared `extern void *devoptab_list;` and indexed `((void **)devoptab_list)[idx]`.
In libsysbase (`sys/iosupport.h`) `devoptab_list` is `const devoptab_t *[]`, so the
old code loaded `devoptab_list[0]` (a devoptab struct pointer), indexed into that
struct's function-pointer table by `handle->device`, then dereferenced a function
pointer as `.name` and called `strcmp()` on instruction bytes. That crashed on the
very first incoming UDP packet (`strcmp` PC `Moonlight + 0xe95a24`, X0/FAR =
`0xd65f03c0aa0303e0`) before ICE could connect.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = REPO_ROOT / "scripts" / "switch1" / "patch_webrtc_deps.py"


def load_patch_module():
    spec = importlib.util.spec_from_file_location("patch_webrtc_deps", PATCH_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


FIXTURE_CONN_POLL = """#include <string.h>
// SWITCH-RX-PROBE fixture marker
#if defined(__SWITCH__)
#define SWITCH_RX_EV(kind, a, b, c, d) ((void)0)
#else
#define SWITCH_RX_EV(kind, a, b, c, d) ((void)0)
#endif

typedef struct conn_impl {
	int udp_sock;
	int state;
	int send_ds;
	timestamp_t next_timestamp;
} conn_impl_t;

int conn_poll_init(juice_agent_t *agent, void *registry, void *config) {
	conn_impl_t *conn_impl = 0;
	memset(&conn_impl->tcp_ice_read_context, 0, sizeof(tcp_ice_read_context_t));

	agent->conn_impl = conn_impl;
	return 0;
}

void conn_poll_cleanup(juice_agent_t *agent) {
	conn_impl_t *conn_impl = agent->conn_impl;
	closesocket(conn_impl->tcp_sock);
	free(agent->conn_impl);
}

void conn_poll_process_udp(juice_agent_t *agent, struct pollfd *pfd) {
#if defined(__SWITCH__)
	SWITCH_RX_EV(3 /* BATCH_BEGIN */, 0, 0, 0, 0);
#endif
	while (left--) {
		if ((ret = conn_poll_recv_udp(conn_impl->udp_sock, buffer, BUFFER_SIZE,
				&src)) <= 0) {
			break;
		}
		if (agent_conn_recv(agent, buffer, (size_t)ret, &src) != 0) {
			break;
		}
	}
}

int conn_poll_recv_udp(socket_t sock, char *buf, size_t size, addr_record_t *src) {
	return 0;
}
"""


def make_9007_buggy_variant(mod, fixture_dir: Path) -> Path:
    """Generate the exact 9007 helper form by reversing the 9008 fix on a copy."""
    seed_dir = fixture_dir / "seed"
    (seed_dir / "src").mkdir(parents=True)
    (seed_dir / "src/conn_poll.c").write_text(FIXTURE_CONN_POLL, encoding="utf-8")
    mod.patch_libjuice_rx_mmsg(seed_dir)
    patched = (seed_dir / "src/conn_poll.c").read_text(encoding="utf-8")
    src_dir = fixture_dir / "juice9007"
    (src_dir / "src").mkdir(parents=True)
    fixed_inc = (
        "#include <sys/iosupport.h>\n"
        "// SWITCH-RX-MMSG32-DEVOP-FIX: devoptab_list is const devoptab_t*[], not a single pointer\n"
    )
    buggy_inc = "extern void *__get_handle(int fd);\nextern void *devoptab_list;\n"
    assert fixed_inc in patched
    patched = patched.replace(fixed_inc, buggy_inc, 1)
    start = patched.index("static int switch_rx_raw_bsd_fd(socket_t posixSock) {")
    end = patched.index("\n}\n", start) + 3
    buggy_fn = """static int switch_rx_raw_bsd_fd(socket_t posixSock) {
	const int fd = (int)posixSock;
	if (fd < 0 || fd > 0x3ff)
		return -1;
	switch_nx_handle_view_t *h = (switch_nx_handle_view_t *)__get_handle(fd);
	if (!h || !h->fileStruct || !devoptab_list)
		return -1;
	void *devop = (h->device >= 0 && h->device < 64) ? ((void **)devoptab_list)[h->device] : NULL;
	const char *name = devop ? *(const char *const *)devop : NULL;
	if (!name || strcmp(name, "soc") != 0)
		return -1;
	return *(const int *)h->fileStruct;
}"""
    patched = patched[:start] + buggy_fn + patched[end:]
    (src_dir / "src/conn_poll.c").write_text(patched, encoding="utf-8")
    return src_dir


HOST_HARNESS_PREFIX = r"""
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

typedef int socket_t;
typedef struct {
	unsigned int device;
	unsigned int refcount;
	void *fileStruct;
} __handle;

typedef struct {
	const char *name;
	void *open_r;
	void *close_r;
	void *read_r;
	void *write_r;
	void *seek_r;
	void *fstat_r;
} devoptab_t;

enum { STD_MAX = 35 };
extern __handle *__get_handle(int fd);
extern const devoptab_t *devoptab_list[];
"""


class RxMmsgPatchTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_patch_module()
        self.tmp = tempfile.TemporaryDirectory(prefix="rx_mmsg_patch_")
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_fixture(self, name: str = "juice") -> Path:
        juice = self.root / name
        (juice / "src").mkdir(parents=True)
        (juice / "src/conn_poll.c").write_text(FIXTURE_CONN_POLL, encoding="utf-8")
        return juice

    def test_fresh_patch_idempotent_and_no_pointer_declaration(self):
        juice = self.write_fixture()
        self.mod.patch_libjuice_rx_mmsg(juice)
        once = (juice / "src/conn_poll.c").read_text(encoding="utf-8")
        self.mod.patch_libjuice_rx_mmsg(juice)
        twice = (juice / "src/conn_poll.c").read_text(encoding="utf-8")
        self.assertEqual(once, twice)
        self.assertIn("SWITCH-RX-MMSG32-DEVOP-FIX", once)
        self.assertNotIn("extern void *devoptab_list;", once)
        self.assertNotIn("((void **)devoptab_list)", once)
        self.assertIn("const devoptab_t *devop = devoptab_list[h->device];", once)
        self.assertIn("#include <sys/iosupport.h>", once)
        # Two sockets sharing the fixture still use the official __handle type.
        self.assertIn("__handle *h = __get_handle(fd);", once)

    def test_upgrade_from_9007_buggy_helper(self):
        buggy_src_dir = make_9007_buggy_variant(self.mod, self.root)
        self.mod.patch_libjuice_rx_mmsg(buggy_src_dir)
        upgraded = (buggy_src_dir / "src/conn_poll.c").read_text(encoding="utf-8")
        self.assertIn("SWITCH-RX-MMSG32-DEVOP-FIX", upgraded)
        self.assertNotIn("extern void *devoptab_list;", upgraded)
        self.assertNotIn("((void **)devoptab_list)", upgraded)
        self.assertIn("const devoptab_t *devop = devoptab_list[h->device];", upgraded)
        self.mod.patch_libjuice_rx_mmsg(buggy_src_dir)
        self.assertEqual(
            upgraded,
            (buggy_src_dir / "src/conn_poll.c").read_text(encoding="utf-8"),
        )

    def test_compiled_helper_against_mock_devoptab_array(self):
        juice = self.write_fixture()
        self.mod.patch_libjuice_rx_mmsg(juice)
        patched = (juice / "src/conn_poll.c").read_text(encoding="utf-8")
        start = patched.index("#if defined(__SWITCH__)\n// Same lookup as libnx's static _socketGetFd")
        end = patched.index("#endif", start)
        block_lines = patched[start:end].splitlines()[1:]
        helper_c = "\n".join(line for line in block_lines if line.strip())

        # Build harness that defines devoptab_list as a real 35-pointer array.
        harness = (
            HOST_HARNESS_PREFIX.replace(
                "extern const devoptab_t *devoptab_list[];",
                "static const devoptab_t *g_devoptab[35];\n"
                "#define devoptab_list g_devoptab",
            )
            + "\n"
            + helper_c
            + "\n"
            + r"""
static __handle g_handles[1024];
static int g_raw_value = 54321;
static devoptab_t g_fs_dev = { 0 };
static devoptab_t g_sock_dev = { 0 };
static devoptab_t g_noname_dev = { 0 };

__handle *__get_handle(int fd) {
	if (fd < 0 || fd > 0x3ff) return NULL;
	if (fd == 600) return NULL;
	return &g_handles[fd];
}

#define CHECK(cond) do { if (!(cond)) { fprintf(stderr, "CHECK failed line %d\n", __LINE__); return 1; } } while (0)

int main(void) {
	g_fs_dev.name = "fat";
	g_fs_dev.open_r = (void*)0x1111;
	g_fs_dev.close_r = (void*)0x2222;
	g_fs_dev.read_r = (void*)0x3333;
	g_fs_dev.write_r = (void*)0x4444;
	g_fs_dev.seek_r = (void*)0x5555;
	g_fs_dev.fstat_r = (void*)0x6666;
	g_sock_dev.name = "soc";
	g_noname_dev.name = NULL;
	for (int i = 0; i < 35; ++i) g_devoptab[i] = NULL;
	g_devoptab[0] = &g_fs_dev;
	g_devoptab[7] = &g_sock_dev;
	g_devoptab[8] = &g_noname_dev;

	memset(g_handles, 0, sizeof(g_handles));
	/* Valid socket handle at slot 7 -> raw bsd fd 54321 */
	g_handles[10].device = 7;
	g_handles[10].fileStruct = &g_raw_value;
	CHECK(switch_rx_raw_bsd_fd(10) == 54321);

	/* Non-socket devoptab at slot 0 -> -1 (never index into struct fields) */
	g_handles[11].device = 0;
	g_handles[11].fileStruct = &g_raw_value;
	CHECK(switch_rx_raw_bsd_fd(11) == -1);

	/* Out-of-range device indices (35, 34=NULL, huge unsigned) -> -1 */
	g_handles[12].device = 35;
	g_handles[12].fileStruct = &g_raw_value;
	CHECK(switch_rx_raw_bsd_fd(12) == -1);
	g_handles[13].device = 34;
	g_handles[13].fileStruct = &g_raw_value;
	CHECK(switch_rx_raw_bsd_fd(13) == -1);
	g_handles[14].device = 0xffffffffu;
	g_handles[14].fileStruct = &g_raw_value;
	CHECK(switch_rx_raw_bsd_fd(14) == -1);

	/* NULL entry name / NULL fileStruct / NULL handle / bad fd -> -1 */
	g_handles[15].device = 8;
	g_handles[15].fileStruct = &g_raw_value;
	CHECK(switch_rx_raw_bsd_fd(15) == -1);
	g_handles[16].device = 7;
	g_handles[16].fileStruct = NULL;
	CHECK(switch_rx_raw_bsd_fd(16) == -1);
	CHECK(switch_rx_raw_bsd_fd(600) == -1);
	CHECK(switch_rx_raw_bsd_fd(-1) == -1);
	CHECK(switch_rx_raw_bsd_fd(0x400) == -1);

	printf("RX_MMSG_DEVOP_HOST_TEST_PASSED\n");
	return 0;
}
"""
        )

        vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / (
            "Microsoft Visual Studio/Installer/vswhere.exe"
        )
        if not vswhere.exists():
            self.skipTest("vswhere not available")
        cl_out = subprocess.check_output(
            [str(vswhere), "-latest", "-products", "*",
             "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
             "-find", r"VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe"],
            text=True,
        ).strip().splitlines()
        if not cl_out:
            self.skipTest("MSVC cl.exe not found")
        cl_exe = Path(cl_out[0])
        vcvars = next(
            (p / "Auxiliary" / "Build" / "vcvars64.bat" for p in cl_exe.parents
             if (p / "Auxiliary" / "Build" / "vcvars64.bat").exists()),
            None,
        )
        self.assertIsNotNone(vcvars, f"vcvars64.bat not found from {cl_exe}")

        src_file = self.root / "test_helper.c"
        exe_file = self.root / "test_helper.exe"
        src_file.write_text(harness, encoding="utf-8")
        cmd_file = self.root / "build_and_run.cmd"
        cmd_file.write_text(
            "@echo off\r\n"
            f'call "{vcvars}" >nul\r\n'
            "if errorlevel 1 exit /b 1\r\n"
            f'"{cl_exe}" /nologo /W4 /WX "{src_file}" /Fe:"{exe_file}" /Fo:"{self.root / "test_helper.obj"}"\r\n'
            "if errorlevel 1 exit /b 1\r\n"
            f'"{exe_file}"\r\n',
            encoding="ascii",
        )
        proc = subprocess.run(["cmd", "/c", str(cmd_file)], capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("RX_MMSG_DEVOP_HOST_TEST_PASSED", proc.stdout)


if __name__ == "__main__":
    unittest.main()
