#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Track the completion of a whole-program optimization pass."""

from nuitka.States import states


class WholeProgramState(object):
    __slots__ = ("completed_modules", "pass_number", "verification_pass")

    def __init__(self):
        self.completed_modules = None
        self.pass_number = 0
        self.verification_pass = False

    def needsNextPass(self, modules, unfinished_modules):
        """Record the completed module set and decide whether to start another pass."""
        self.pass_number += 1

        module_keys = frozenset(
            (module.getFullName(), module.kind) for module in modules
        )
        module_set_changed = (
            self.completed_modules is not None and self.completed_modules != module_keys
        )
        self.completed_modules = module_keys

        changed = bool(unfinished_modules) or module_set_changed

        if self.verification_pass:
            if changed:
                raise AssertionError((unfinished_modules, module_set_changed))
            return False

        if self.pass_number == 1 or changed:
            return True

        if states.is_debug:
            self.verification_pass = True
            return True

        return False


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
