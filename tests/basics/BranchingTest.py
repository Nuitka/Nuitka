#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Some random branching to cover most common cases."""

from __future__ import print_function


def branchingFunction(a, b, c):
    print("branchingFunction:", a, b, c)

    print("a or b", a or b)
    print("a and b", a and b)
    print("not a", not a)
    print("not b", not b)

    print("Simple branch with both branches")
    if a:
        l = "YES"
    else:
        l = "NO"

    print(a, "->", l)

    print("Simple not branch with both branches")
    if not a:
        l = "YES"
    else:
        l = "NO"

    print(not a, "->", l)

    print("Simple branch with a nested branch in else path:")
    if a:
        m = "yes"
    else:
        if True:
            m = "no"

    print(a, "->", m)

    print("Triple 'and' chain:")

    v = "NO"
    if a and b and c:
        v = "YES"

    print(a, b, c, "->", v)

    print("Triple or chain:")

    k = "NO"
    if a or b or c:
        k = "YES"

    print(a, b, c, "->", k)

    print("Nested 'if not' chain:")
    p = "NO"
    if not a:
        if not b:
            p = "YES"

    print("not a, not b", not a, not b, "->", p)

    print("or condition in braces:")
    q = "NO"
    if a or b:
        q = "YES"
    print("(a or b) ->", q)

    print("Braced if not with two 'or'")

    if not (a or b or c):
        q = "YES"
    else:
        q = "NO"
    print("not (a or b or c)", q)

    print("Braced if not with one 'or'")
    q = "NO"
    if not (b or b):
        q = "YES"
    print("not (b or b)", q)

    print("Expression a or b", a or b)
    print("Expression not(a or b)", not (a or b))
    print("Expression a and (b+5)", a and (b + 5))

    print("Expression (b if b else 2)", (b if b else 2))
    print("Expression (a and (b if b else 2))", (a and (b if b else 2)))

    print("Braced if not chain with 'and' and conditional expression:")

    if not (a and (b if b else 2)):
        print("oki")

    print("Nested if chain with outer else:")

    d = 1

    if a:
        if b or c:
            if d:
                print("inside nest")

    else:
        print("outer else")

    print("Complex conditional expression:")
    v = (3 if a + 1 else 0) or (b or (c * 2 if c else 6) if b - 1 else a and b and c)
    print(v)

    if True:
        print("Predictable branch taken")


branchingFunction(1, 0, 3)

x = 3


def optimizationVictim():
    if x:
        pass
    else:
        pass

    if x:
        pass
        pass


optimizationVictim()


def dontOptimizeSideEffects():
    print(
        "Lets see, if conditional expression in known true values are correctly handled:"
    )

    def returnTrue():
        print("function 'returnTrue' was called as expected")

        return True

    def returnFalse():
        print("function 'returnFalse' should not have been called")
        return False

    if returnTrue() or returnFalse():
        print("Taken branch as expected.")
    else:
        print("Bad branch taken.")


dontOptimizeSideEffects()


def dontOptimizeTruthCheck():
    class A:
        def __nonzero__(self):
            raise ValueError

        __bool__ = __nonzero__

    a = A()

    if a:
        pass


try:
    print("Check that branch conditions are not optimized way: ", end="")
    dontOptimizeTruthCheck()
    print("FAIL.")
except ValueError:
    print("OK.")


def dontOptimizeComparisonTruthCheck():
    class BadBool(object):
        def __nonzero__(self):
            raise ValueError

        __bool__ = __nonzero__

    class Comparable(object):
        def __eq__(self, other):
            return BadBool()

    if [Comparable()] == [Comparable()]:
        raise AssertionError("comparison truth check was not propagated")


try:
    print("Check that comparison truth checks are not optimized away: ", end="")
    dontOptimizeComparisonTruthCheck()
    print("FAIL.")
except ValueError:
    print("OK.")


def conditionalExpressionAppend(score):
    hits = []
    misses = []
    for item in (("kept", 3), ("dropped", 7)):
        if item[1] <= 3:
            (hits if score == item[1] else misses).append(item[0])

    if hits:
        print("Conditional expression append result:", hits)
    else:
        print("Conditional expression append result: empty")


conditionalExpressionAppend(3)


def conditionalExpressionDictSet(score):
    hits = {}
    misses = {}
    for item in (("kept", 3), ("dropped", 7)):
        if item[1] <= 3:
            (hits if score == item[1] else misses).setdefault(item[0], item[1])

    if hits:
        print("Conditional expression dict set result:", sorted(hits.items()))
    else:
        print("Conditional expression dict set result: empty")


conditionalExpressionDictSet(3)


def conditionalExpressionDictSubscript(score):
    hits = {}
    misses = {}
    for item in (("kept", 3), ("dropped", 7)):
        if item[1] <= 3:
            (hits if score == item[1] else misses)[item[0]] = item[1]

    if hits:
        print("Conditional expression dict subscript result:", sorted(hits.items()))
    else:
        print("Conditional expression dict subscript result: empty")


conditionalExpressionDictSubscript(3)


def conditionalExpressionDictDel(score):
    hits = {"kept": 3}
    misses = {}
    for item in (("kept", 3),):
        if item[1] <= 3 and score == item[1]:
            del (hits if score == item[1] else misses)[item[0]]

    if "kept" not in hits:
        print("Conditional expression dict del result: removed")
    else:
        print("Conditional expression dict del result: kept")


conditionalExpressionDictDel(3)


def conditionalExpressionSetAdd(score):
    hits = set()
    misses = set()
    for item in (("kept", 3), ("dropped", 7)):
        if item[1] <= 3:
            (hits if score == item[1] else misses).add(item[0])

    if hits:
        print("Conditional expression set add result:", sorted(hits))
    else:
        print("Conditional expression set add result: empty")


conditionalExpressionSetAdd(3)


def conditionalOrExpressionSetAdd(given):
    hits = set()
    for item in ("kept",):
        (given or hits).add(item)

    if hits:
        print("Conditional or expression set add result:", sorted(hits))
    else:
        print("Conditional or expression set add result: empty")


conditionalOrExpressionSetAdd(None)


def conditionalAndExpressionSetAdd(given):
    hits = set()
    for item in ("kept",):
        (given and hits).add(item)

    if hits:
        print("Conditional and expression set add result:", sorted(hits))
    else:
        print("Conditional and expression set add result: empty")


conditionalAndExpressionSetAdd(True)


def addToSet(value, item):
    value.add(item)


def conditionalExpressionSetArgument(score):
    hits = set()
    misses = set()
    for item in (("kept", 3), ("dropped", 7)):
        if item[1] <= 3:
            addToSet(hits if score == item[1] else misses, item[0])

    if hits:
        print("Conditional expression set argument result:", sorted(hits))
    else:
        print("Conditional expression set argument result: empty")


conditionalExpressionSetArgument(3)


def conditionalOrExpressionSetArgument(given):
    hits = set()
    for item in ("kept",):
        addToSet(given or hits, item)

    if hits:
        print("Conditional or expression set argument result:", sorted(hits))
    else:
        print("Conditional or expression set argument result: empty")


conditionalOrExpressionSetArgument(None)


class MutatingDelAttribute(object):
    def __init__(self):
        self.removed = False
        self.item = "value"

    def __delattr__(self, name):
        self.removed = True
        object.__delattr__(self, name)


def conditionalExpressionDelAttribute(given):
    hits = MutatingDelAttribute()
    misses = MutatingDelAttribute()
    for item in ("kept",):
        del (hits if given else misses).item

    print(
        "Conditional expression del attribute result:",
        hits.removed,
        misses.removed,
    )


conditionalExpressionDelAttribute(True)


class MutatingSubscript:
    def __init__(self):
        self.items = []

    def __getitem__(self, key):
        self.items.append(key)
        return key


def conditionalExpressionSubscriptGet(given):
    hits = MutatingSubscript()
    misses = MutatingSubscript()
    for item in ("kept",):
        (hits if given else misses)[item]

    print("Conditional expression subscript get result:", bool(hits.items))


conditionalExpressionSubscriptGet(True)


class MutatingSlice:
    def __init__(self):
        self.items = []

    def __getitem__(self, key):
        self.items.append(key)
        return key


def conditionalExpressionSliceGet(given):
    hits = MutatingSlice()
    misses = MutatingSlice()
    for item in ("kept",):
        (hits if given else misses)[0:1]

    print("Conditional expression slice get result:", bool(hits.items))


conditionalExpressionSliceGet(True)


def assertLambdaAndShortCircuitSideEffects():
    events = []

    def side(tag, value=1):
        events.append(tag)
        return value

    def assertLambdaSimple():
        assert lambda x: x

    def assertLambdaDefaults():
        assert lambda x=side("def"): x
        assert bool(lambda x=side("bool_def"): x) is True
        assert (not (lambda x=side("not_def"): x)) is False

    def conditionalLambdaBool(cond, value):
        res1 = 1 if (value if cond else (lambda a=side("cond1"): a)) else 0
        res2 = 1 if not (value if cond else (lambda a=side("cond2"): a)) else 0
        res3 = bool(value if cond else (lambda a=side("cond3"): a))
        res4 = not (value if cond else (lambda a=side("cond4"): a))
        res5 = 1 if (value if cond else (i for i in range(1))) else 0
        return res1, res2, res3, res4, res5

    def shortCircuitOrLambda(flag):
        return 1 if (flag or (lambda a=side("or_lambda"): a)) else 2

    def shortCircuitAndLambda(flag):
        return 1 if (flag and (lambda a=side("and_lambda"): a)) else 2

    def shortCircuitOrUnassigned(flag):
        if flag or [un_assigned_in_branch()]:  # pylint: disable=undefined-variable
            return "yes"
        return "no"

    def andOrInVoidSideEffects(a, b):
        r1 = not (a or b(), 1)
        r2 = bool((a and b(), 1))
        return r1, r2

    assertLambdaSimple()
    assertLambdaDefaults()
    print("assertLambdaDefaults events:", events)

    del events[:]
    print("conditionalLambdaBool True:", conditionalLambdaBool(True, 0), events)
    del events[:]
    print("conditionalLambdaBool False:", conditionalLambdaBool(False, 0), events)

    del events[:]
    print("shortCircuitOrLambda True:", shortCircuitOrLambda(True), events)
    del events[:]
    print("shortCircuitOrLambda False:", shortCircuitOrLambda(False), events)

    del events[:]
    print("shortCircuitAndLambda False:", shortCircuitAndLambda(False), events)
    del events[:]
    print("shortCircuitAndLambda True:", shortCircuitAndLambda(True), events)

    print("shortCircuitOrUnassigned True:", shortCircuitOrUnassigned(True))
    try:
        shortCircuitOrUnassigned(False)
    except NameError:
        print("shortCircuitOrUnassigned False raised NameError")

    del events[:]
    print(
        "andOrInVoidSideEffects 0:",
        andOrInVoidSideEffects(0, lambda: side("void_rhs_0")),
        events,
    )
    del events[:]
    print(
        "andOrInVoidSideEffects 1:",
        andOrInVoidSideEffects(1, lambda: side("void_rhs_1")),
        events,
    )


assertLambdaAndShortCircuitSideEffects()


def dictTruthHashingSideEffects():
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

    def notDict(value):
        return not {value: 1}

    def boolDict(value):
        return bool({value: 1})

    def ifDict(value):
        if {value: 1}:
            return "truthy"
        return "falsy"

    def notDictPair(k1, k2):
        return not {k1: 1, k2: 2}

    def valueSide(tag):
        events.append(("value", tag))
        return 1

    class OrderedHashKey(object):
        def __init__(self, tag):
            self.tag = tag
            events.append(("key", tag))

        def __hash__(self):
            events.append(("hash", self.tag))
            return 7

    class RaisingHashKey(object):
        def __hash__(self):
            events.append("raising_hash")
            raise TypeError("hash boom")

    def raiseValue():
        events.append("raise_value")
        raise ValueError("value boom")

    def dropDictOrder():
        {
            OrderedHashKey("drop"): valueSide("drop")
        }  # pylint: disable=pointless-statement

    def boolDictOrder():
        return bool({OrderedHashKey("bool"): valueSide("bool")})

    def notDictOrder():
        return not {OrderedHashKey("not"): valueSide("not")}

    def boolDictExceptionOrder():
        return bool({RaisingHashKey(): raiseValue()})

    def priorPairUnhashableOrder():
        return {OrderedHashKey("prior"): valueSide("prior"), []: 1}

    def nestedSideEffectsDictNot(value):
        return not ([valueSide("nested")] and {value: 1})

    def laterPairDivZeroOrder():
        return {
            OrderedHashKey("late"): valueSide("late"),
            1: 1 // 0,  # pylint: disable=division-by-zero
        }

    def dictHashMutatesTrackedList():
        state = [1]

        class MutatingHashKey(object):
            def __hash__(self):
                state[0] = 2
                return 1

        key = MutatingHashKey()
        state[0] = 1
        d = {key: 1}
        return state[0], len(d)

    def multiPairRuntimeDictOrder():
        return {
            OrderedHashKey("m1"): valueSide("m1"),
            OrderedHashKey("m2"): valueSide("m2"),
        }

    def multiPairRuntimeLaterRaise():
        return {
            OrderedHashKey("r1"): valueSide("r1"),
            "r2": raiseValue(),
        }

    def multiPairHashMutatesLaterBorrowed():
        box = ["before"]

        class RebindKey(object):
            def __hash__(self):
                box[0] = "after"
                return 1

        k = RebindKey()
        val = box[0]
        d = {k: 1, "second": val}
        return d["second"], box[0]

    def nestedMultiPairError():
        return {
            OrderedHashKey("outer"): {
                OrderedHashKey("inner"): valueSide("inner"),
                []: 1,
            },
            "last": 2,
        }

    def nestedOuterFail():
        return {
            OrderedHashKey("outer"): {OrderedHashKey("inner"): 1},
            []: 2,
        }

    def nonRaisingStagedDict(value):
        key = "x" if value is None else "y"
        return {key: 1, "z": 2}

    def unhashableNotLastOrder():
        return {1: valueSide("a"), []: valueSide("b"), 3: valueSide("c")}

    def unhashableNotLastLaterRaise():
        return {
            1: valueSide("a"),
            []: valueSide("b"),
            1 // 0: 0,  # pylint: disable=division-by-zero
        }

    def sideEffectsEarlyRaisePath():
        return {
            1: valueSide("e1"),
            2: 1 // 0,  # pylint: disable=division-by-zero
            []: 3,
        }

    for name, fn in (
        ("notDict", notDict),
        ("boolDict", boolDict),
        ("ifDict", ifDict),
    ):
        try:
            fn([])
        except TypeError:
            print(name, "unhashable raised TypeError")

    del events[:]
    print("notDict custom:", notDict(CustomHashKey("d1")), events)
    del events[:]
    print("boolDict custom:", boolDict(CustomHashKey("d2")), events)
    del events[:]
    print("ifDict custom:", ifDict(CustomHashKey("d3")), events)
    del events[:]
    print(
        "notDictPair custom:",
        notDictPair(CustomHashKey("dp1"), CustomHashKey("dp2")),
        events,
    )
    del events[:]
    dropDictOrder()
    print("dropDictOrder:", events)
    del events[:]
    print("boolDictOrder:", boolDictOrder(), events)
    del events[:]
    print("notDictOrder:", notDictOrder(), events)
    del events[:]
    try:
        boolDictExceptionOrder()
    except Exception as e:
        print("boolDictExceptionOrder:", type(e).__name__, events)
    del events[:]
    try:
        priorPairUnhashableOrder()
    except TypeError:
        print("priorPairUnhashableOrder raised TypeError:", events)
    del events[:]
    try:
        nestedSideEffectsDictNot([])
    except TypeError:
        print("nestedSideEffectsDictNot unhashable raised TypeError:", events)
    del events[:]
    print(
        "nestedSideEffectsDictNot custom:",
        nestedSideEffectsDictNot(CustomHashKey("nd1")),
        events,
    )
    del events[:]
    try:
        laterPairDivZeroOrder()
    except ZeroDivisionError:
        print("laterPairDivZeroOrder raised ZeroDivisionError:", events)
    print("dictHashMutatesTrackedList:", dictHashMutatesTrackedList())
    del events[:]
    print("multiPairRuntimeDictOrder:", len(multiPairRuntimeDictOrder()), events)
    del events[:]
    try:
        multiPairRuntimeLaterRaise()
    except ValueError:
        print("multiPairRuntimeLaterRaise raised ValueError:", events)
    print("multiPairHashMutatesLaterBorrowed:", multiPairHashMutatesLaterBorrowed())
    del events[:]
    try:
        nestedMultiPairError()
    except TypeError:
        print("nestedMultiPairError raised TypeError:", events)
    del events[:]
    try:
        nestedOuterFail()
    except TypeError:
        print("nestedOuterFail raised TypeError:", events)
    print("nonRaisingStagedDict:", nonRaisingStagedDict(None), nonRaisingStagedDict(1))
    del events[:]
    try:
        1 // 0
    except ZeroDivisionError:
        try:
            {OrderedHashKey("except"): 1, []: 2}
        except TypeError:
            print("stagedDictInExcept raised TypeError:", events)
    del events[:]
    try:
        unhashableNotLastOrder()
    except TypeError:
        print("unhashableNotLastOrder raised TypeError:", events)
    del events[:]
    try:
        unhashableNotLastLaterRaise()
    except Exception as e:
        print("unhashableNotLastLaterRaise:", type(e).__name__, events)
    del events[:]
    try:
        sideEffectsEarlyRaisePath()
    except Exception as e:
        print("sideEffectsEarlyRaisePath:", type(e).__name__, events)


dictTruthHashingSideEffects()


g_dict_borrowed_val = None


def dictHashClearsBorrowedGlobal():
    global g_dict_borrowed_val  # pylint: disable=global-statement

    class ClearingKey(object):
        def __hash__(self):
            global g_dict_borrowed_val  # pylint: disable=global-statement
            g_dict_borrowed_val = None
            return 1

    class CollidingEqKey(object):
        def __hash__(self):
            return hash("const")

        def __eq__(self, other):
            global g_dict_borrowed_val  # pylint: disable=global-statement
            g_dict_borrowed_val = None
            return False

    g_dict_borrowed_val = ["single_alive"]
    d1 = {ClearingKey(): g_dict_borrowed_val}

    g_dict_borrowed_val = ["multi_alive"]
    d2 = {ClearingKey(): g_dict_borrowed_val, 1: 2}

    g_dict_borrowed_val = ["colliding_alive"]
    d3 = {CollidingEqKey(): 1, "const": g_dict_borrowed_val}

    print(
        "dictHashClearsBorrowedGlobal:",
        list(d1.values()),
        [v for v in d2.values() if isinstance(v, list)],
        d3["const"],
    )


dictHashClearsBorrowedGlobal()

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
