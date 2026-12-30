#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Tools for profiling.

Currently using the Linux 'perf_event_open' kernel interface. On Linux this
requires sufficiently relaxed 'kernel.perf_event_paranoid' settings (or
'CAP_PERFMON' / privileged access inside containers).

Execute that setting permanent weaker:
echo 'kernel.perf_event_paranoid = 1' | sudo tee /etc/sysctl.d/99-nuitka-perf.conf
sudo sysctl --system

Temporary:
sudo sh -c 'echo 1 > /proc/sys/kernel/perf_event_paranoid'

"""

from .Utils import isLinux

# isort: start

if not isLinux():
    # TODO: Windows and MacOS support need other solutions.

    def hasPerfProfilingSupport():
        return False

    PerfCounters = None

else:
    import ctypes
    import ctypes.util
    import errno
    import fcntl  # Linux only, pylint: disable=I0021,import-error
    import os
    import platform
    import struct
    import sys

    def hasPerfProfilingSupport():
        if SYS_perf_event_open is None:
            return False

        instr_fd = getPerfFileHandle(PERF_COUNT_HW_INSTRUCTIONS)
        if instr_fd is None:
            return False

        try:
            cycle_fd = getPerfFileHandle(
                PERF_COUNT_HW_REF_CPU_CYCLES, group_fd=instr_fd
            )
            if cycle_fd is None:
                cycle_fd = getPerfFileHandle(
                    PERF_COUNT_HW_CPU_CYCLES, group_fd=instr_fd
                )

            if cycle_fd is None:
                return False

            os.close(cycle_fd)
            return True
        finally:
            os.close(instr_fd)

    # The syscall number for perf_event_open varies by architecture.
    ARCH_MAP = {
        "x86_64": 298,
        "i386": 336,
        "aarch64": 241,
        "armv7l": 364,
    }

    SYS_perf_event_open = (
        ARCH_MAP.get(platform.machine()) if sys.byteorder == "little" else None
    )

    _syscall = None
    _syscall_initialized = False

    def _getLibcSyscall():
        global _syscall, _syscall_initialized  # pylint: disable=global-statement

        if not _syscall_initialized:
            try:
                libc = ctypes.CDLL(None)
            except OSError:
                libc = None

            syscall = getattr(libc, "syscall", None) if libc is not None else None

            if syscall is None:
                libc_name = ctypes.util.find_library("c")

                if libc_name is not None:
                    try:
                        libc = ctypes.CDLL(libc_name)
                    except OSError:
                        libc = None

                    if libc is not None:
                        syscall = getattr(libc, "syscall", None)

            if syscall is not None:
                syscall.restype = ctypes.c_long
                _syscall = syscall

            _syscall_initialized = True

        return _syscall

    def getPerfFileHandle(config, group_fd=-1, read_format=0):
        if SYS_perf_event_open is None:
            return None

        syscall = _getLibcSyscall()
        if syscall is None:
            return None

        attr = PerfEventAttr(
            type=PERF_TYPE_HARDWARE,
            size=ctypes.sizeof(PerfEventAttr),
            config=config,
            read_format=read_format,
            # Bitfields in <linux/perf_event.h> struct perf_event_attr (little-endian):
            # Bit 0: disabled -> start in disabled state
            # Bit 5: exclude_kernel -> count user space only
            # Bit 6: exclude_hv -> exclude hypervisor
            flags=(1 << 0) | (1 << 5) | (1 << 6),
        )

        # We must explicitly cast every argument to its correct C type to
        # satisfy the variadic nature of the syscall ABI.
        fd = syscall(
            ctypes.c_long(SYS_perf_event_open),
            ctypes.byref(attr),
            ctypes.c_long(0),  # pid
            ctypes.c_long(-1),  # cpu
            ctypes.c_long(group_fd),
            ctypes.c_long(0),  # flags
        )

        if fd < 0:
            return None

        try:
            fcntl.fcntl(fd, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        except BaseException:
            os.close(fd)
            raise

        return fd

    # See 'man perf_event_open' for details
    PERF_TYPE_HARDWARE = 0
    PERF_COUNT_HW_CPU_CYCLES = 0
    PERF_COUNT_HW_INSTRUCTIONS = 1
    PERF_COUNT_HW_REF_CPU_CYCLES = 9

    class _PerfEventAttrSampleUnion(ctypes.Union):
        _fields_ = [
            ("sample_period", ctypes.c_uint64),
            ("sample_freq", ctypes.c_uint64),
        ]

    class _PerfEventAttrWakeupUnion(ctypes.Union):
        _fields_ = [
            ("wakeup_events", ctypes.c_uint32),
            ("wakeup_watermark", ctypes.c_uint32),
        ]

    class _PerfEventAttrConfig1Union(ctypes.Union):
        _fields_ = [
            ("bp_addr", ctypes.c_uint64),
            ("config1", ctypes.c_uint64),
        ]

    class PerfEventAttr(ctypes.Structure):
        # Matches PERF_ATTR_SIZE_VER0 (64 bytes) from <linux/perf_event.h>;
        # newer kernels zero-fill trailing fields beyond this size.
        _fields_ = [
            ("type", ctypes.c_uint32),
            ("size", ctypes.c_uint32),
            ("config", ctypes.c_uint64),
            ("_union1", _PerfEventAttrSampleUnion),
            ("sample_type", ctypes.c_uint64),
            ("read_format", ctypes.c_uint64),
            ("flags", ctypes.c_uint64),
            ("_union2", _PerfEventAttrWakeupUnion),
            ("bp_type", ctypes.c_uint32),
            ("_union3", _PerfEventAttrConfig1Union),
        ]

    assert PerfEventAttr.flags.offset == 40
    assert ctypes.sizeof(PerfEventAttr) == 64

    # These are from <linux/perf_event.h>
    PERF_EVENT_IOC_ENABLE = 0x2400
    PERF_EVENT_IOC_DISABLE = 0x2401
    PERF_EVENT_IOC_RESET = 0x2403
    PERF_IOC_FLAG_GROUP = 1

    class PerfCounter(object):
        """
        A simple in-process wrapper for a single perf counter.
        """

        def __init__(self, config, group_fd=-1, read_format=0):
            self.fd = None

            if type(config) is tuple:
                for c in config:
                    self.fd = getPerfFileHandle(
                        c, group_fd=group_fd, read_format=read_format
                    )

                    if self.fd is not None:
                        break
            else:
                self.fd = getPerfFileHandle(
                    config, group_fd=group_fd, read_format=read_format
                )

            assert self.fd is not None, config

        def reset(self):
            assert self.fd is not None
            fcntl.ioctl(self.fd, PERF_EVENT_IOC_RESET, PERF_IOC_FLAG_GROUP)

        def start(self):
            assert self.fd is not None
            self.reset()
            fcntl.ioctl(self.fd, PERF_EVENT_IOC_ENABLE, PERF_IOC_FLAG_GROUP)

        def stop(self):
            assert self.fd is not None
            fcntl.ioctl(self.fd, PERF_EVENT_IOC_DISABLE, PERF_IOC_FLAG_GROUP)

        def read(self):
            assert self.fd is not None

            while True:
                try:
                    count_bytes = os.read(self.fd, 8)
                except OSError as e:
                    if e.errno == errno.EINTR:
                        continue
                    raise

                break

            assert len(count_bytes) == 8, len(count_bytes)
            return struct.unpack("Q", count_bytes)[0]

        def close(self):
            if self.fd is not None:
                fd = self.fd
                try:
                    os.close(fd)
                finally:
                    self.fd = None

    class PerfCounters(object):
        """Grouped Linux hardware instruction and cycle performance counters.

        Notes:
            Call 'start' before the measured region, 'stop' to disable, capture
            counts, and close both file descriptors (idempotent), and then
            'getValues' to retrieve the '(instr_count, cycle_count)' tuple.
        """

        def __init__(self):
            self.instr_counter = PerfCounter(
                config=PERF_COUNT_HW_INSTRUCTIONS,
            )

            try:
                self.cycle_counter = PerfCounter(
                    config=(PERF_COUNT_HW_REF_CPU_CYCLES, PERF_COUNT_HW_CPU_CYCLES),
                    group_fd=self.instr_counter.fd,
                )
            except BaseException:
                self.instr_counter.close()
                raise

            self.instr_count = None
            self.cycle_count = None

        def start(self):
            # Enabling the group leader with PERF_IOC_FLAG_GROUP enables all
            # counters in the group.
            self.instr_counter.start()

        def stop(self):
            if self.instr_counter.fd is None:
                return

            try:
                # Disabling the group leader with PERF_IOC_FLAG_GROUP disables
                # all counters in the group.
                self.instr_counter.stop()

                self.instr_count = self.instr_counter.read()
                self.cycle_count = self.cycle_counter.read()
            finally:
                self.close()

        def close(self):
            try:
                self.instr_counter.close()
            finally:
                self.cycle_counter.close()

        def getValues(self):
            assert (
                self.instr_count is not None and self.cycle_count is not None
            ), "must call 'stop' before 'getValues'"
            return self.instr_count, self.cycle_count


#     Part of "Nuitka", an optimizing Python compiler that is compatible and
#     integrates with CPython, but also works on its own.
#
#     Licensed under the GNU Affero General Public License, Version 3 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        https://www.gnu.org/licenses/agpl-3.0.txt
#
#     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
#     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
