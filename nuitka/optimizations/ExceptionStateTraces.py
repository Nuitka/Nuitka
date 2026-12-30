#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Virtual value traces for the published thread exception state."""

from nuitka.__past__ import iterItems
from nuitka.Constants import the_empty_frozenset
from nuitka.PythonVersions import python_version
from nuitka.States import states


class ExceptionStateTrace(object):
    __slots__ = ("previous", "used", "removable")

    def __init__(self):
        self.previous = the_empty_frozenset
        self.used = False
        self.removable = False

    def isRemovable(self):
        return self.removable

    def addUsage(self):
        if not self.used:
            self.used = True

            for trace in self.previous:
                trace.addUsage()


class ExceptionPreserverTrace(object):
    __slots__ = ("preserve_nodes", "has_restore", "needed", "removable")

    def __init__(self):
        self.preserve_nodes = set()
        self.has_restore = False
        self.needed = False
        self.removable = False

    def isRemovable(self):
        return self.removable


class ExceptionStateAnalysis(object):
    __slots__ = ("publications", "preservers")

    def __init__(self):
        self.publications = {}
        self.preservers = {}

    def getPublication(self, node):
        result = self.publications.get(node)
        if result is None:
            result = ExceptionStateTrace()
            self.publications[node] = result

        return result

    def getPreserver(self, preserver_id):
        result = self.preservers.get(preserver_id)
        if result is None:
            result = ExceptionPreserverTrace()
            self.preservers[preserver_id] = result

        return result

    def finish(self, trace_collection):
        # Python 2 has different exception state lifetimes. With free threading,
        # other threads can observe the published exception state.
        allow_removal = python_version >= 0x300 and states.has_guaranteed_runtime_gil

        for node, trace in iterItems(self.publications):
            trace.previous = the_empty_frozenset

            if not node.isConnected() or not node.isStatementPublishException():
                continue

            trace.removable = allow_removal and not trace.used

            if trace.isRemovable():
                trace_collection.signalChange(
                    tags="new_statements",
                    message="Found unused published exception state.",
                    source_ref=node.source_ref,
                )

        for trace in self.preservers.values():
            trace.removable = allow_removal and trace.has_restore and not trace.needed

            if trace.isRemovable():
                for node in trace.preserve_nodes:
                    if node.isConnected():
                        trace_collection.signalChange(
                            tags="new_statements",
                            message="Found unused exception preservation.",
                            source_ref=node.source_ref,
                        )

            trace.preserve_nodes.clear()

        self.publications.clear()
        self.preservers.clear()


class ExceptionState(object):
    __slots__ = ("analysis", "published", "preserved")

    def __init__(self, analysis=None, published=None, preserved=None):
        self.analysis = ExceptionStateAnalysis() if analysis is None else analysis
        self.published = the_empty_frozenset if published is None else published
        self.preserved = {} if preserved is None else preserved

    def addUsage(self):
        for trace in self.published:
            trace.addUsage()

    def onPublish(self, node):
        trace = self.analysis.getPublication(node)
        trace.previous = trace.previous.union(self.published)
        return (
            ExceptionState(
                analysis=self.analysis,
                published=frozenset((trace,)),
                preserved=self.preserved,
            ),
            trace,
        )

    def onPreserve(self, node):
        preserver_id = node.getPreserverId()
        trace = self.analysis.getPreserver(preserver_id)
        trace.preserve_nodes.add(node)
        preserved = self.preserved.copy()
        preserved[preserver_id] = self.published
        return (
            ExceptionState(
                analysis=self.analysis, published=self.published, preserved=preserved
            ),
            trace,
        )

    def onRestore(self, node):
        preserver_id = node.getPreserverId()
        trace = self.analysis.getPreserver(preserver_id)
        trace.has_restore = True
        saved = self.preserved.get(preserver_id)

        if saved is None:
            trace.needed = True
            self.addUsage()
            return self, trace

        if self.published != saved:
            trace.needed = True

        preserved = self.preserved.copy()
        del preserved[preserver_id]
        return (
            ExceptionState(
                analysis=self.analysis, published=saved, preserved=preserved
            ),
            trace,
        )

    def isEqual(self, other):
        return self is other or (
            self.published == other.published and self.preserved == other.preserved
        )


def mergeExceptionStates(collections):
    analysis = collections[0].exception_state.analysis
    published = set()
    preserved = {}

    for collection in collections:
        state = collection.exception_state
        published.update(state.published)

        for preserver_id, traces in iterItems(state.preserved):
            previous = preserved.get(preserver_id)
            preserved[preserver_id] = (
                traces if previous is None else previous.union(traces)
            )

    for preserver_id in preserved:
        if any(
            preserver_id not in collection.exception_state.preserved
            for collection in collections
        ):
            analysis.getPreserver(preserver_id).needed = True

    return ExceptionState(
        analysis=analysis, published=frozenset(published), preserved=preserved
    )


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
