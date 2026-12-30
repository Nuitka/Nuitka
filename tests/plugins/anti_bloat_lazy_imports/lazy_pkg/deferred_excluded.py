#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


import lazy_pkg.opt_alias_excluded as opt_alias
import lazy_pkg.opt_excluded as opt_mod
from lazy_pkg.opt_from_excluded import CustomError, parse_item

from . import opt_rel_excluded

if False:
    DEAD_VAL = opt_mod.run()


def non_optional_work(opt_mod):
    # Parameter shadows deferred global 'opt_mod'; must not trigger lazy import.
    return "local:" + opt_mod


def local_shadow_work():
    opt_alias = "assigned-local"
    return opt_alias


def call_plain():
    return opt_mod.run()


def call_alias():
    return opt_alias.VALUE


def call_from(text):
    try:
        return parse_item(text)
    except CustomError:
        return "caught"


def call_relative():
    return opt_rel_excluded.VALUE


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
