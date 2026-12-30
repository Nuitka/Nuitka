#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


from __future__ import print_function


def setOrderCheck():
    print("Checking order of set literals:")

    def one():
        print("one")
        return "one"

    def two():
        print("two")
        return "two"

    return {one(), two()}


def raiseOrderCheck():
    print("Checking order of raises:")

    def exception_type():
        print("exception_type", end="")

        return ValueError

    def exception_value():
        print("exception_value", end="")

        return 1

    def exception_tb():
        print("exception_value", end="")

        return None

    print("1 args", end="")
    try:
        raise exception_type()
    except Exception as e:
        print("caught", repr(e))


setOrderCheck()
raiseOrderCheck()


def setTruthHashingSideEffects():
    events = []

    class CustomHashKey(object):
        def __init__(self, tag):
            self.tag = tag

        def __hash__(self):
            events.append(("hash", self.tag))
            return 42

        def __eq__(self, other):
            events.append(("eq", self.tag, other.tag))
            return False

    def notSet(value):
        return not {value}

    def boolSet(value):
        return bool({value})

    def ifSet(value):
        if {value}:
            return "truthy"
        return "falsy"

    def dropSet(value):
        {value}  # pylint: disable=pointless-statement

    def notSetPair(k1, k2):
        return not {k1, k2}

    def side(tag):
        events.append(("side", tag))
        return tag

    def nestedSideEffectsSetNot(value):
        return not ([side("nested")] and {value})

    def setHashMutatesTrackedList():
        state = [1]

        class MutatingHashKey(object):
            def __hash__(self):
                state[0] = 2
                return 1

        key = MutatingHashKey()
        state[0] = 1
        s = {key}
        return state[0], len(s)

    def setDisplayEvalBeforeHash():
        return {CustomHashKey("ord"), side("after")}

    def setDisplayLaterRaiseBeforeUnhashable():
        return {[], 1 // 0}  # pylint: disable=division-by-zero

    for name, fn in (
        ("notSet", notSet),
        ("boolSet", boolSet),
        ("ifSet", ifSet),
        ("dropSet", dropSet),
    ):
        try:
            fn([])
        except TypeError:
            print(name, "unhashable raised TypeError")

    del events[:]
    print("notSet custom:", notSet(CustomHashKey("s1")), events)
    del events[:]
    print("boolSet custom:", boolSet(CustomHashKey("s2")), events)
    del events[:]
    print("ifSet custom:", ifSet(CustomHashKey("s3")), events)
    del events[:]
    dropSet(CustomHashKey("s4"))
    print("dropSet custom:", events)
    del events[:]
    print(
        "notSetPair custom:",
        notSetPair(CustomHashKey("sp1"), CustomHashKey("sp2")),
        events,
    )
    del events[:]
    try:
        nestedSideEffectsSetNot([])
    except TypeError:
        print("nestedSideEffectsSetNot unhashable raised TypeError:", events)
    del events[:]
    print(
        "nestedSideEffectsSetNot custom:",
        nestedSideEffectsSetNot(CustomHashKey("ns1")),
        events,
    )
    print("setHashMutatesTrackedList:", setHashMutatesTrackedList())
    del events[:]
    print("setDisplayEvalBeforeHash:", len(setDisplayEvalBeforeHash()), events)
    del events[:]
    try:
        setDisplayLaterRaiseBeforeUnhashable()
    except Exception as e:
        print("setDisplayLaterRaiseBeforeUnhashable:", type(e).__name__)


setTruthHashingSideEffects()


g_set_borrowed_key = None


def setHashClearsBorrowedGlobal():
    global g_set_borrowed_key  # pylint: disable=global-statement

    class SelfClearingKey(object):
        def __init__(self, tag):
            self.tag = tag

        def __hash__(self):
            global g_set_borrowed_key  # pylint: disable=global-statement
            g_set_borrowed_key = None
            return 1

    g_set_borrowed_key = SelfClearingKey("single")
    s1 = {g_set_borrowed_key}

    g_set_borrowed_key = SelfClearingKey("multi")
    s2 = {g_set_borrowed_key, "other"}

    print(
        "setHashClearsBorrowedGlobal:",
        [x.tag for x in s1],
        [x.tag for x in s2 if isinstance(x, SelfClearingKey)],
    )


setHashClearsBorrowedGlobal()

#     Python tests originally created or extracted from other peoples work. The
#     parts were too small to be protected.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
