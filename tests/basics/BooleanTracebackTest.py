#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Traceback lines for calls and truth tests in boolean expressions."""

import sys

# fmt: off
def conjunction(a, b, c):
    return (
        a()
        and b()
        and c()
    )


def disjunction(a, b, c):
    return (
        a()
        or b()
        or c()
    )


def conjunctionBranch(a, b, c):
    if (
        a()
        and b()
        and c()
    ):
        return 1


def disjunctionBranch(a, b, c):
    if (
        a()
        or b()
        or c()
    ):
        return 1


def conjunctionLoop(a, b, c):
    while (
        a()
        and b()
        and c()
    ):
        break
    else:
        return 0
    return 1


def conjunctionExpression(a, b, c):
    return 1 if (
        a()
        and b()
        and c()
    ) else 0


def disjunctionLoop(a, b, c):
    while (
        a()
        or b()
        or c()
    ):
        break
    else:
        return 0
    return 1


def disjunctionExpression(a, b, c):
    return 1 if (
        a()
        or b()
        or c()
    ) else 0


def negatedConjunctionBranch(a, b, c):
    if not (
        a()
        and b()
        and c()
    ):
        return 1


def negatedConjunctionLoop(a, b, c):
    while not (
        a()
        and b()
        and c()
    ):
        return 1


def negatedConjunctionExpression(a, b, c):
    return 1 if not (
        a()
        and b()
        and c()
    ) else 0


def negatedDisjunctionBranch(a, b, c):
    if not (
        a()
        or b()
        or c()
    ):
        return 1


def negatedDisjunctionLoop(a, b, c):
    while not (
        a()
        or b()
        or c()
    ):
        return 1


def negatedDisjunctionExpression(a, b, c):
    return 1 if not (
        a()
        or b()
        or c()
    ) else 0
# fmt: on


class TruthProbe(object):
    def __init__(self, value):
        self.value = value
        self.tested = False

    def __bool__(self):
        if self.tested:
            raise AssertionError("repeated truth test")
        self.tested = True
        return self.value

    __nonzero__ = __bool__

    def __call__(self):
        return self


class BadTruth(object):
    def __bool__(self):
        raise ValueError

    __nonzero__ = __bool__


def checkLines(operation, proceed, failing, count, exception_type):
    for index in range(count):
        operands = [proceed] * 3
        operands[index] = failing

        try:
            operation(*operands)
        except exception_type:
            print(sys.exc_info()[2].tb_next.tb_lineno)
        else:
            raise AssertionError


for operator, next_value in ((conjunction, object), (disjunction, tuple)):
    checkLines(operator, next_value, None, 3, TypeError)
    checkLines(operator, next_value, BadTruth, 2, ValueError)


conditions = (
    (conjunctionBranch, object),
    (disjunctionBranch, tuple),
    (conjunctionLoop, object),
    (disjunctionLoop, tuple),
    (conjunctionExpression, object),
    (disjunctionExpression, tuple),
)

if sys.version_info >= (3, 7):
    conditions += (
        (negatedConjunctionBranch, object),
        (negatedDisjunctionBranch, tuple),
        (negatedConjunctionLoop, object),
        (negatedDisjunctionLoop, tuple),
        (negatedConjunctionExpression, object),
        (negatedDisjunctionExpression, tuple),
    )

for operator, next_value in conditions:
    checkLines(operator, next_value, None, 3, TypeError)
    checkLines(operator, next_value, BadTruth, 3, ValueError)

    for value in (False, True):
        for index in range(3):
            probe = TruthProbe(value)
            operands = [next_value] * 3
            operands[index] = probe
            print(operator(*operands))
            assert probe.tested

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
