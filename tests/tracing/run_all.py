#!/usr/bin/env python
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Runner for console output tests.

Checks that output, progress bars, and decoding of compiler output work when
stdout or stderr is missing.
"""

import os
import sys

# Find nuitka package relative to us.
sys.path.insert(
    0,
    os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    ),
)

# isort:start

from contextlib import contextmanager

from nuitka import Progress, Tracing
from nuitka.build.SconsUtils import decodeData
from nuitka.tools.testing.Common import createSearchMode, reportSkip, setup
from nuitka.Tracing import (
    LineBufferedStreamRedirector,
    canUseColor,
    flushStandardOutputs,
    general,
    hasTerminalLinkSupport,
    isTerminalStream,
    my_print,
    optimization_logger,
    printLine,
)


class CapturingStream(object):
    def __init__(self):
        self.output = ""

    def write(self, message):
        self.output += message

    def flush(self):
        pass

    @staticmethod
    def isatty():
        return False


class SconsUnbuffered(object):
    """Same behavior as 'SCons.Util.Unbuffered', which SCons puts around None."""

    def __init__(self, stream):
        self.stream = stream

    def write(self, message):
        self.stream.write(message)
        self.stream.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


def _makeNoneStream():
    return None


def _makeSconsStream():
    return LineBufferedStreamRedirector(SconsUnbuffered(None))


_missing_stream_kinds = (
    ("none", _makeNoneStream),
    ("scons", _makeSconsStream),
)

_missing_stream_names = (
    ("stdout",),
    ("stderr",),
    ("stdout", "stderr"),
)


def _makeStreams(make_missing_stream, missing_names):
    return dict(
        (
            name,
            make_missing_stream() if name in missing_names else CapturingStream(),
        )
        for name in ("stdout", "stderr")
    )


@contextmanager
def withStandardStreams(stdout, stderr):
    old_streams = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = stdout, stderr

    try:
        yield
    finally:
        sys.stdout, sys.stderr = old_streams


def _checkOutput(search_mode, stdout, stderr):
    with withStandardStreams(stdout=stdout, stderr=stderr):
        my_print("my_print to stdout", style="yellow")
        my_print("my_print to stderr", file=sys.stderr)
        printLine("printLine to stdout")
        general.warning("warning to stderr")
        optimization_logger.my_print("logger to stdout")
        hasTerminalLinkSupport()
        flushStandardOutputs()

    for stream, messages in (
        (stdout, ("my_print to stdout", "printLine to stdout", "logger to stdout")),
        (stderr, ("my_print to stderr", "warning to stderr")),
    ):
        if isinstance(stream, CapturingStream):
            for message in messages:
                if message not in stream.output:
                    search_mode.onErrorDetected("Lost output: %s" % message)


def _checkProgressBar(search_mode, progress_bar, stdout, stderr):
    Progress.use_progress_bar = None
    Progress.enableProgressBar(progress_bar)

    if Progress.use_progress_bar != progress_bar:
        reportSkip("not available", "progress bar", progress_bar)
        return

    with withStandardStreams(stdout=stdout, stderr=stderr):
        with Progress.withProgressBar(stage="Test", unit="item", total=2):
            Progress.reportProgressBar("item")
            was_disabled = Tracing.progress is None

            my_print("Output while progress bar is active.")

        with Progress.withNuitkaDownloadProgressBar(desc="Test", total=2):
            my_print("Output while download progress bar is active.")

    if was_disabled:
        search_mode.onErrorDetected("Progress bar was disabled.")


def _checkTerminalDetection(search_mode):
    for stream in (None, SconsUnbuffered(None), CapturingStream()):
        if isTerminalStream(stream) or canUseColor(stream):
            search_mode.onErrorDetected("Considered a terminal: %r" % type(stream))


def _checkDecoding(search_mode):
    old_stdout = sys.__stdout__
    sys.__stdout__ = None

    try:
        decoded = decodeData(b"compiler output")
    finally:
        sys.__stdout__ = old_stdout

    if decoded != "compiler output":
        search_mode.onErrorDetected("Wrong decoding: %r" % decoded)


def main():
    setup(suite="tracing")

    search_mode = createSearchMode()

    for kind_name, make_missing_stream in _missing_stream_kinds:
        for missing_names in _missing_stream_names:
            test_name = "%s_%s" % (kind_name, "_".join(missing_names))

            if not search_mode.consider(dirname=None, filename=test_name):
                continue

            my_print("Running tracing test:", test_name)

            _checkOutput(
                search_mode, **_makeStreams(make_missing_stream, missing_names)
            )

            for progress_bar in ("tqdm", "rich"):
                _checkProgressBar(
                    search_mode,
                    progress_bar,
                    **_makeStreams(make_missing_stream, missing_names)
                )

    for test_name, test_func in (
        ("terminal_detection", _checkTerminalDetection),
        ("decoding", _checkDecoding),
    ):
        if search_mode.consider(dirname=None, filename=test_name):
            my_print("Running tracing test:", test_name)

            test_func(search_mode)

    search_mode.finish()


if __name__ == "__main__":
    main()

#     Python test originally created or extracted from other peoples work. The
#     parts from me are licensed as below. It is at least Free Software where
#     it's copied from other people. In these cases, that will normally be
#     indicated.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
