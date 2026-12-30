#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Parameter specifications and call argument matching."""

from nuitka.PythonVersions import python_version
from nuitka.utils.InstanceCounters import (
    counted_del,
    counted_init,
    isCountingInstances,
)
from nuitka.Variables import ParameterVariable


class TooManyArguments(Exception):
    def __init__(self, real_exception):
        Exception.__init__(self)

        self.real_exception = real_exception

    def getRealException(self):
        return self.real_exception


class ParameterSpec(object):
    # pylint: disable=too-many-instance-attributes

    __slots__ = (
        "name",
        "owner",
        "normal_args",
        "normal_variables",
        "list_star_arg",
        "is_list_star_arg_single",
        "dict_star_arg",
        "list_star_variable",
        "dict_star_variable",
        "default_count",
        "kw_only_args",
        "kw_only_variables",
        "pos_only_args",
        "pos_only_variables",
        "type_shape",
    )

    @counted_init
    def __init__(
        self,
        ps_name,
        ps_normal_args,
        ps_pos_only_args,
        ps_kw_only_args,
        ps_list_star_arg,
        ps_dict_star_arg,
        ps_default_count,
        ps_is_list_star_arg_single=False,
        type_shape=None,
    ):
        assert type(ps_normal_args) in (tuple, list), ps_normal_args
        assert type(ps_pos_only_args) in (tuple, list), ps_pos_only_args
        assert type(ps_kw_only_args) in (tuple, list), ps_kw_only_args

        assert all(type(arg_name) is str for arg_name in ps_normal_args), ps_normal_args
        assert all(
            type(arg_name) is str for arg_name in ps_pos_only_args
        ), ps_pos_only_args
        assert all(
            type(arg_name) is str for arg_name in ps_kw_only_args
        ), ps_kw_only_args

        self.owner = None

        self.name = ps_name
        self.normal_args = tuple(ps_normal_args)
        self.normal_variables = None

        assert (
            ps_list_star_arg is None or type(ps_list_star_arg) is str
        ), ps_list_star_arg
        assert (
            ps_dict_star_arg is None or type(ps_dict_star_arg) is str
        ), ps_dict_star_arg

        assert type(ps_is_list_star_arg_single) is bool, ps_is_list_star_arg_single

        self.list_star_arg = ps_list_star_arg if ps_list_star_arg else None
        self.is_list_star_arg_single = ps_is_list_star_arg_single
        self.dict_star_arg = ps_dict_star_arg if ps_dict_star_arg else None

        self.list_star_variable = None
        self.dict_star_variable = None

        self.default_count = ps_default_count

        self.kw_only_args = tuple(ps_kw_only_args)
        self.kw_only_variables = None

        self.pos_only_args = tuple(ps_pos_only_args)
        self.pos_only_variables = None

        self.type_shape = type_shape

    if isCountingInstances():
        __del__ = counted_del()

    def makeClone(self):
        return ParameterSpec(
            ps_name=self.name,
            ps_normal_args=self.normal_args,
            ps_pos_only_args=self.pos_only_args,
            ps_kw_only_args=self.kw_only_args,
            ps_list_star_arg=self.list_star_arg,
            ps_dict_star_arg=self.dict_star_arg,
            ps_default_count=self.default_count,
            ps_is_list_star_arg_single=self.is_list_star_arg_single,
            type_shape=self.type_shape,
        )

    def getDetails(self):
        return {
            "ps_name": self.name,
            "ps_normal_args": ",".join(self.normal_args),
            "ps_pos_only_args": ",".join(self.pos_only_args),
            "ps_kw_only_args": ",".join(self.kw_only_args),
            "ps_list_star_arg": (
                self.list_star_arg if self.list_star_arg is not None else ""
            ),
            "ps_dict_star_arg": (
                self.dict_star_arg if self.dict_star_arg is not None else ""
            ),
            "ps_default_count": self.default_count,
            "type_shape": self.type_shape,
        }

    @classmethod
    def fromDetails(cls, **details):
        for key in ("ps_normal_args", "ps_pos_only_args", "ps_kw_only_args"):
            value = details[key]
            if type(value) is str:
                details[key] = tuple(value.split(",")) if value else ()

        if "ps_default_count" in details:
            details["ps_default_count"] = int(details["ps_default_count"])

        return cls(**details)

    def checkParametersValid(self):
        seen_arg_names = set()

        for arg_name in self.getParameterNames():
            if arg_name in seen_arg_names:
                if python_version >= 0x3F0:
                    return "duplicate parameter '%s' in function definition" % arg_name
                else:
                    return "duplicate argument '%s' in function definition" % arg_name

            seen_arg_names.add(arg_name)

        return None

    def __repr__(self):
        parts = [str(normal_arg) for normal_arg in self.pos_only_args]
        if parts:
            parts.append("/")

        parts += [str(normal_arg) for normal_arg in self.normal_args]

        if self.list_star_arg is not None:
            parts.append("*%s" % self.list_star_arg)

        if self.dict_star_variable is not None:
            parts.append("**%s" % self.dict_star_variable)

        if parts:
            return "<ParameterSpec '%s'>" % ",".join(parts)
        else:
            return "<NoParameters>"

    def setOwner(self, owner):
        if self.owner is not None:
            return

        self.owner = owner
        self.normal_variables = []

        for normal_arg in self.normal_args:
            if type(normal_arg) is str:
                normal_variable = ParameterVariable(
                    owner=self.owner, parameter_name=normal_arg
                )
            else:
                assert False, normal_arg

            self.normal_variables.append(normal_variable)

        if self.list_star_arg:
            self.list_star_variable = ParameterVariable(
                owner=owner, parameter_name=self.list_star_arg
            )
        else:
            self.list_star_variable = None

        if self.dict_star_arg:
            self.dict_star_variable = ParameterVariable(
                owner=owner, parameter_name=self.dict_star_arg
            )
        else:
            self.dict_star_variable = None

        self.kw_only_variables = [
            ParameterVariable(owner=self.owner, parameter_name=kw_only_arg)
            for kw_only_arg in self.kw_only_args
        ]

        self.pos_only_variables = [
            ParameterVariable(owner=self.owner, parameter_name=pos_only_arg)
            for pos_only_arg in self.pos_only_args
        ]

    def getDefaultCount(self):
        return self.default_count

    def hasDefaultParameters(self):
        return self.getDefaultCount() > 0

    def getTopLevelVariables(self):
        return self.pos_only_variables + self.normal_variables + self.kw_only_variables

    def getAllVariables(self):
        result = list(self.pos_only_variables)
        result += self.normal_variables
        result += self.kw_only_variables

        if self.list_star_variable is not None:
            result.append(self.list_star_variable)

        if self.dict_star_variable is not None:
            result.append(self.dict_star_variable)

        return result

    def getParameterNames(self):
        """Get parameter names in code object order."""
        result = list(self.pos_only_args + self.normal_args)

        result += self.kw_only_args

        if self.list_star_arg is not None:
            result.append(self.list_star_arg)

        if self.dict_star_arg is not None:
            result.append(self.dict_star_arg)

        return tuple(result)

    def getParameterNames2(self):
        """Get parameter names in call order of execution."""
        result = list(self.pos_only_args + self.normal_args)

        if self.list_star_arg is not None:
            result.append(self.list_star_arg)

        result += self.kw_only_args

        if self.dict_star_arg is not None:
            result.append(self.dict_star_arg)

        return tuple(result)

    def getStarListArgumentName(self):
        return self.list_star_arg

    def isStarListSingleArg(self):
        return self.is_list_star_arg_single

    def getListStarArgVariable(self):
        return self.list_star_variable

    def getStarDictArgumentName(self):
        return self.dict_star_arg

    def getDictStarArgVariable(self):
        return self.dict_star_variable

    def getKwOnlyVariables(self):
        return self.kw_only_variables

    def allowsKeywords(self):
        # pylint: disable=no-self-use
        return True

    def getKeywordRefusalText(self):
        return "%s() takes no keyword arguments" % self.name

    def getKeywordAliases(self):
        # pylint: disable=no-self-use
        return None

    def getArgumentNames(self):
        return self.pos_only_args + self.normal_args

    def getArgumentCount(self):
        return len(self.normal_args) + len(self.pos_only_args)

    def getKwOnlyParameterCount(self):
        return len(self.kw_only_args)

    def getKwOnlyParameterNames(self):
        return self.kw_only_args

    def getPosOnlyParameterCount(self):
        return len(self.pos_only_args)

    def getTypeShape(self):
        return self.type_shape


def matchCall(
    func_name,
    args,
    kw_only_args,
    star_list_arg,
    star_list_single_arg,
    star_dict_arg,
    num_defaults,
    num_pos_only,
    positional,
    pairs,
    simulator,
    example_arguments,
    improved=False,
):
    """Match call arguments to a signature (loosely based on inspect.getcallargs)."""

    # pylint: disable=too-many-arguments,too-many-branches,too-many-locals,too-many-statements

    assert type(positional) is tuple, positional
    assert type(pairs) in (tuple, list), pairs

    pairs = list(pairs)
    supplied_pairs = tuple(pairs)

    result = {}

    assigned_tuple_params = []

    def assign(arg, value):
        if type(arg) is str:
            result[arg] = value
        else:
            assigned_tuple_params.append(arg)
            value = iter(value.getIterationValues())

            for i, sub_arg in enumerate(arg):
                try:
                    sub_value = next(value)
                except StopIteration:
                    raise TooManyArguments(
                        ValueError(
                            "need more than %d %s to unpack"
                            % (i, "values" if i > 1 else "value")
                        )
                    )

                assign(sub_arg, sub_value)

            try:
                next(value)
            except StopIteration:
                pass
            else:
                raise TooManyArguments(ValueError("too many values to unpack"))

    def isAssigned(arg):
        if type(arg) is str:
            return arg in result

        return arg in assigned_tuple_params

    num_pos = len(positional)
    num_total = num_pos + len([p for p in pairs if p[0] not in kw_only_args])
    num_args = len(args)

    for arg, value in zip(args, positional):
        assign(arg, value)

    if star_list_arg:
        if num_pos > num_args:
            value = positional[-(num_pos - num_args) :]
            assign(star_list_arg, value)

            if star_list_single_arg:
                if len(value) > 1:
                    raise TooManyArguments(
                        TypeError(
                            "%s expected at most 1 arguments, got %d"
                            % (func_name, len(value))
                        )
                    )
        else:
            assign(star_list_arg, ())
    elif 0 < num_args < num_total:
        if num_defaults == 0:
            if num_args == 1:
                raise TooManyArguments(
                    TypeError(
                        "%s() takes exactly one argument (%d given)"
                        % (func_name, num_total)
                    )
                )

            raise TooManyArguments(
                TypeError(
                    "%s expected %d arguments, got %d"
                    % (func_name, num_args, num_total)
                )
            )

        if python_version < 0x3D0:
            template = "%s() takes at most %d %s (%d given)"
        else:
            template = "%s expected at most %d %s, got %d"

        raise TooManyArguments(
            TypeError(
                template
                % (
                    func_name,
                    num_args,
                    "argument" if num_args == 1 else "arguments",
                    num_total,
                )
            )
        )
    elif num_args == 0 and num_total:
        if star_dict_arg:
            if num_pos:
                # Could use num_pos, but Python also uses num_total.
                raise TooManyArguments(
                    TypeError(
                        "%s() takes exactly 0 arguments (%d given)"
                        % (func_name, num_total)
                    )
                )
        else:
            raise TooManyArguments(
                TypeError("%s() takes no arguments (%d given)" % (func_name, num_total))
            )

    named_argument_names = [pair[0] for pair in pairs]
    pos_only_names = args[:num_pos_only]

    for arg in args + kw_only_args:
        if (
            type(arg) is str
            and arg in named_argument_names
            and arg not in pos_only_names
        ):
            if isAssigned(arg):
                raise TooManyArguments(
                    TypeError(
                        "%s() got multiple values for keyword argument '%s'"
                        % (func_name, arg)
                    )
                )

            new_pairs = []

            for pair in pairs:
                if arg == pair[0]:
                    assign(arg, pair[1])
                else:
                    new_pairs.append(pair)

            assert len(new_pairs) == len(pairs) - 1

            pairs = new_pairs

    # None indicates that the default value applies.
    if num_defaults > 0:
        for arg in (args + kw_only_args)[-num_defaults:]:
            if not isAssigned(arg):
                assign(arg, None)

    if star_dict_arg:
        assign(star_dict_arg, pairs)

    unassigned = num_args - len([arg for arg in args if isAssigned(arg)])

    if unassigned:
        num_required = num_args - max(0, num_defaults - len(kw_only_args))

        num_required_pos_only = min(num_pos_only, num_required)
        if (
            num_pos < num_required_pos_only
            and (simulator is None or improved)
            and any(pair[0] in pos_only_names for pair in supplied_pairs)
        ):
            raise TooManyArguments(
                TypeError(
                    "%s() takes at least %d positional argument%s (%d given)"
                    % (
                        func_name,
                        num_required_pos_only,
                        "s" if num_required_pos_only > 1 else "",
                        num_pos,
                    )
                )
            )

        if num_required > 0 or improved:
            if num_defaults == 0 and num_args != 1:
                raise TooManyArguments(
                    TypeError(
                        "%s expected %d arguments, got %d"
                        % (func_name, num_args, num_total)
                    )
                )

            if not improved and simulator is not None:
                if example_arguments is None:
                    example_arguments = [1] * len(args)

                simulator_args = example_arguments[: len(positional)]

                # Replay keyword arguments given, so that errors that depend
                # on them, e.g. encoding without a string for "bytearray" are
                # produced by the actual built-in.
                simulator_kwargs = {}
                for pair_name, _pair_value in supplied_pairs:
                    if pair_name in args:
                        arg_index = args.index(pair_name)

                        if arg_index < len(example_arguments):
                            simulator_kwargs[pair_name] = example_arguments[arg_index]
                        else:
                            simulator_kwargs[pair_name] = 1
                    elif pair_name in kw_only_args:
                        simulator_kwargs[pair_name] = 1

                try:
                    simulator(*simulator_args, **simulator_kwargs)
                except TypeError as e:
                    raise TooManyArguments(e)

                assert False, "Should not get here %s(%s, %s)" % (
                    simulator,
                    ",".join("%r" % arg for arg in example_arguments),
                    ",".join(
                        "%s=%r" % (pair_name, 1)
                        for pair_name in sorted(simulator_kwargs)
                    ),
                )

            else:
                if num_required == 1:
                    arg_desc = (
                        "1 argument" if python_version < 0x350 else "one argument"
                    )
                else:
                    arg_desc = "%d arguments" % num_required

                if num_defaults > 0:
                    if python_version < 0x300:
                        modifier = "at least"
                    else:
                        modifier = ""
                else:
                    modifier = "exactly"

                if modifier:
                    raise TooManyArguments(
                        TypeError(
                            "%s() takes %s %s (%d given)"
                            % (
                                func_name,
                                modifier,
                                arg_desc,
                                num_total,
                            )
                        )
                    )

                raise TooManyArguments(
                    TypeError(
                        "%s() takes %s (%d given)"
                        % (
                            func_name,
                            arg_desc,
                            num_total,
                        )
                    )
                )

    unassigned = len(kw_only_args) - len(
        [arg for arg in kw_only_args if isAssigned(arg)]
    )
    if unassigned:
        raise TooManyArguments(
            TypeError(
                "%s missing %d required keyword-only argument%s: %s"
                % (
                    func_name,
                    unassigned,
                    "s" if unassigned > 1 else "",
                    " and ".join(
                        ["'%s'" % arg for arg in kw_only_args if not isAssigned(arg)]
                    ),
                )
            )
        )

    # Unexpected keywords are only reported after missing arguments, as CPython
    # does it, e.g. "sorted" gives a missing argument error first.
    if pairs and not star_dict_arg:
        unexpected = next(iter(dict(pairs)))

        if python_version < 0x370 and not improved:
            template = "'%(arg_name)s' is an invalid keyword argument for this function"
        elif python_version < 0x3D0 and not improved:
            template = (
                "'%(arg_name)s' is an invalid keyword argument for %(func_name)s()"
            )
        else:
            template = (
                "%(func_name)s() got an unexpected keyword argument '%(arg_name)s'"
            )

        message = template % {
            "arg_name": unexpected,
            "func_name": func_name,
        }

        raise TooManyArguments(TypeError(message))

    return result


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
