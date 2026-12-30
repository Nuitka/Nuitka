#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


def f():
    title = "fred"
    match title:
        case "Weapon 1 Swap":
            title = "Alt Weapon 1"
        case "Weapon 2 Swap":
            title = "Alt Weapon 2"

    return title


print(f())


match [1, 2]:
    case {}:
        print("wrong mapping")
    case [*_]:
        print("list sequence")

match {1: 2}:
    case [*_]:
        print("wrong sequence")
    case {}:
        print("dict mapping")

match (1, 2):
    case {}:
        print("wrong mapping")
    case [*_]:
        print("tuple sequence")

match 1:
    case [*_] | {}:
        print("wrong type")
    case _:
        print("int neither")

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
