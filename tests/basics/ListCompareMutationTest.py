#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""List ordering comparisons with elements whose "__eq__" empties a list."""

from __future__ import print_function


class ClearingItem(object):
    def __init__(self, *owners):
        self.owners = owners

    def __eq__(self, other):
        for owner in self.owners:
            del owner[:]

        return False

    def __ne__(self, other):
        return True

    def __lt__(self, other):
        return True

    def __le__(self, other):
        return True

    def __gt__(self, other):
        return True

    def __ge__(self, other):
        return True


def leftCleared():
    left = []
    right = [object()]

    left.append(ClearingItem(left))
    print("left cleared <", left < right, len(left))
    left.append(ClearingItem(left))
    print("left cleared <=", left <= right, len(left))
    left.append(ClearingItem(left))
    print("left cleared >", left > right, len(left))
    left.append(ClearingItem(left))
    print("left cleared >=", left >= right, len(left))


def rightCleared():
    left = [object()]
    right = []

    right.append(ClearingItem(right))
    print("right cleared <", left < right, len(right))
    right.append(ClearingItem(right))
    print("right cleared <=", left <= right, len(right))
    right.append(ClearingItem(right))
    print("right cleared >", left > right, len(right))
    right.append(ClearingItem(right))
    print("right cleared >=", left >= right, len(right))


def bothCleared():
    left = []
    right = []

    left.append(ClearingItem(left, right))
    right.append(object())
    print("both cleared <", left < right, len(left), len(right))
    left.append(ClearingItem(left, right))
    right.append(object())
    print("both cleared <=", left <= right, len(left), len(right))
    left.append(ClearingItem(left, right))
    right.append(object())
    print("both cleared >", left > right, len(left), len(right))
    left.append(ClearingItem(left, right))
    right.append(object())
    print("both cleared >=", left >= right, len(left), len(right))


leftCleared()
rightCleared()
bothCleared()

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
