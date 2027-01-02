#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Parameter specifications and call matching for built-ins."""

import math

from nuitka.__past__ import builtins
from nuitka.Builtins import builtin_exception_names
from nuitka.PythonVersions import python_version
from nuitka.States import states
from nuitka.Tracing import optimization_logger

from .ParameterSpecs import ParameterSpec, TooManyArguments, matchCall


class BuiltinParameterSpec(ParameterSpec):
    __slots__ = ("builtin", "variations", "example_arguments")

    def __init__(
        self,
        name,
        arg_names,
        default_count,
        list_star_arg=None,
        is_list_star_arg_single=False,
        dict_star_arg=None,
        pos_only_args=(),
        kw_only_args=(),
        type_shape=None,
        variations=None,
        example_arguments=None,
    ):
        assert type(arg_names) is tuple, arg_names
        assert type(pos_only_args) is tuple, pos_only_args
        assert type(kw_only_args) is tuple, kw_only_args

        ParameterSpec.__init__(
            self,
            ps_name=name,
            ps_normal_args=arg_names,
            ps_list_star_arg=list_star_arg,
            ps_is_list_star_arg_single=is_list_star_arg_single,
            ps_dict_star_arg=dict_star_arg,
            ps_default_count=default_count,
            ps_pos_only_args=pos_only_args,
            ps_kw_only_args=kw_only_args,
            type_shape=type_shape,
        )

        self.builtin = getattr(builtins, name, None)
        self.example_arguments = example_arguments
        self.variations = variations

        assert default_count <= len(arg_names) + len(kw_only_args) + len(pos_only_args)

    def __repr__(self):
        return "<BuiltinParameterSpec %s>" % self.name

    def getName(self):
        return self.name

    def getVariations(self):
        return self.variations

    def getBuiltin(self):
        return self.builtin

    def getExampleArguments(self):
        return self.example_arguments

    def getKeywordRefusalText(self):
        if states.is_full_compat and self.builtin is not None:
            # Let the built-in itself produce the refusal, as the message
            # differs between Python versions, and types and functions.
            try:
                self.builtin(x=1)
            except TypeError as e:
                return str(e)

        return ParameterSpec.getKeywordRefusalText(self)

    def isCompileTimeComputable(self, values):
        # pylint: disable=no-self-use

        for value in values:
            if value is not None and not value.isCompileTimeConstant():
                return False

        return True

    @staticmethod
    def isUserProvided(values):
        if states.is_debug:
            for value in values:
                if (
                    value is not None
                    and not value.isExpressionConstantRef()
                    and getattr(value, "user_provided", True)
                ):
                    return False

            return True
        else:
            return False

    def simulateCall(self, given_values):
        # pylint: disable=broad-except,too-many-branches

        try:
            given_normal_args = given_values[: self.getArgumentCount()]

            if self.list_star_arg:
                given_list_star_args = given_values[self.getArgumentCount()]
            else:
                given_list_star_args = None

            if self.dict_star_arg:
                given_dict_star_args = given_values[-1]
            else:
                given_dict_star_args = None

            arg_dict = {}

            for arg_name, given_value in zip(
                self.getArgumentNames(), given_normal_args
            ):
                assert type(given_value) not in (
                    tuple,
                    list,
                ), "do not like a tuple %s" % (given_value,)

                if given_value is not None:
                    arg_dict[arg_name] = given_value.getCompileTimeConstant()

            if given_dict_star_args:
                for given_dict_star_arg in reversed(given_dict_star_args):
                    arg_name = given_dict_star_arg.getKeyCompileTimeConstant()
                    arg_value = given_dict_star_arg.getValueCompileTimeConstant()

                    arg_dict[arg_name] = arg_value

            arg_list = []

            for arg_name in self.getArgumentNames():
                if arg_name not in arg_dict:
                    break

                arg_list.append(arg_dict[arg_name])
                del arg_dict[arg_name]

        except Exception as e:
            optimization_logger.sysexit_exception("Fatal optimization problem", e)

        if given_list_star_args:
            return self.builtin(
                *(
                    arg_list
                    + [value.getCompileTimeConstant() for value in given_list_star_args]
                ),
                **arg_dict
            )
        else:
            return self.builtin(*arg_list, **arg_dict)


class BuiltinParameterSpecNoKeywords(BuiltinParameterSpec):
    __slots__ = ()

    def allowsKeywords(self):
        return False

    def simulateCall(self, given_values):
        # pylint: disable=broad-except

        try:
            if self.list_star_arg:
                given_list_star_arg = given_values[self.getArgumentCount()]
            else:
                given_list_star_arg = None

            arg_list = []
            refuse_more = False

            for _arg_name, given_value in zip(self.getArgumentNames(), given_values):
                assert type(given_value) not in (
                    tuple,
                    list,
                ), "do not like tuple %s" % (given_value,)

                if given_value is not None:
                    if not refuse_more:
                        arg_list.append(given_value.getCompileTimeConstant())
                    else:
                        assert False
                else:
                    refuse_more = True

            if given_list_star_arg is not None:
                arg_list += [
                    value.getCompileTimeConstant() for value in given_list_star_arg
                ]
        except Exception as e:
            optimization_logger.sysexit_exception("matching call", e)

        return self.builtin(*arg_list)


builtin_exception_specs = dict(
    (
        exception_name,
        BuiltinParameterSpecNoKeywords(
            name=exception_name,
            arg_names=(),
            default_count=0,
            list_star_arg="args",
        ),
    )
    for exception_name in builtin_exception_names
)

if python_version >= 0x300:
    builtin_exception_specs["ImportError"] = BuiltinParameterSpec(
        name="ImportError",
        arg_names=(),
        default_count=2,
        list_star_arg="args",
        kw_only_args=("name", "path"),
    )

if python_version >= 0x360:
    builtin_exception_specs["ModuleNotFoundError"] = BuiltinParameterSpec(
        name="ModuleNotFoundError",
        arg_names=(),
        default_count=2,
        list_star_arg="args",
        kw_only_args=("name", "path"),
    )

if python_version >= 0x3A0:
    builtin_exception_specs["AttributeError"] = BuiltinParameterSpec(
        name="AttributeError",
        arg_names=(),
        default_count=2,
        list_star_arg="args",
        kw_only_args=("name", "obj"),
    )
    builtin_exception_specs["NameError"] = BuiltinParameterSpec(
        name="NameError",
        arg_names=(),
        default_count=1,
        list_star_arg="args",
        kw_only_args=("name",),
    )

builtin_exception_specs["UnicodeTranslateError"] = BuiltinParameterSpecNoKeywords(
    name="UnicodeTranslateError",
    arg_names=("object", "start", "end", "reason"),
    default_count=0,
)
builtin_exception_specs["UnicodeDecodeError"] = BuiltinParameterSpecNoKeywords(
    name="UnicodeDecodeError",
    arg_names=("encoding", "object", "start", "end", "reason"),
    default_count=0,
)
builtin_exception_specs["UnicodeEncodeError"] = BuiltinParameterSpecNoKeywords(
    name="UnicodeEncodeError",
    arg_names=("encoding", "object", "start", "end", "reason"),
    default_count=0,
)


class BuiltinParameterSpecPosArgs(BuiltinParameterSpec):
    def __init__(
        self,
        name,
        pos_only_args,
        arg_names,
        default_count,
        list_star_arg=None,
        dict_star_arg=None,
        variations=None,
        example_arguments=None,
    ):
        BuiltinParameterSpec.__init__(
            self,
            name=name,
            arg_names=arg_names,
            default_count=default_count,
            pos_only_args=pos_only_args,
            list_star_arg=list_star_arg,
            dict_star_arg=dict_star_arg,
            variations=variations,
            example_arguments=example_arguments,
        )


if python_version < 0x370:
    builtin_int_spec = BuiltinParameterSpec("int", ("x", "base"), default_count=2)
else:
    builtin_int_spec = BuiltinParameterSpecPosArgs(
        "int", ("x",), ("base",), default_count=2
    )


# These builtins are only available for Python2
builtin_long_spec = BuiltinParameterSpec("long", ("x", "base"), default_count=2)
builtin_execfile_spec = BuiltinParameterSpecNoKeywords(
    "execfile", ("filename", "globals", "locals"), default_count=2
)

builtin_unicode_p2_spec = BuiltinParameterSpec(
    "unicode", ("string", "encoding", "errors"), default_count=3
)

builtin_xrange_spec = BuiltinParameterSpecNoKeywords(
    "xrange" if python_version < 0x300 else "range",
    ("start", "stop", "step"),
    default_count=2,
)


if python_version < 0x370:
    builtin_bool_spec = BuiltinParameterSpec("bool", ("x",), default_count=1)
else:
    builtin_bool_spec = BuiltinParameterSpecNoKeywords("bool", ("x",), default_count=1)

if python_version < 0x370:
    builtin_float_spec = BuiltinParameterSpec("float", ("x",), default_count=1)
else:
    builtin_float_spec = BuiltinParameterSpecNoKeywords(
        "float", ("x",), default_count=1
    )

builtin_complex_spec = BuiltinParameterSpec(
    "complex", ("real", "imag"), default_count=2
)

if python_version < 0x300:
    builtin_str_spec = BuiltinParameterSpec("str", ("object",), default_count=1)
else:
    builtin_str_spec = BuiltinParameterSpec(
        "str", ("object", "encoding", "errors"), default_count=3
    )

builtin_len_spec = BuiltinParameterSpecNoKeywords("len", ("object",), default_count=0)


class BuiltinParameterSpecSinglePosArgStarDictArgs(BuiltinParameterSpec):
    def __init__(
        self, name, list_star_arg="list_args", dict_star_arg="kw_args", type_shape=None
    ):
        BuiltinParameterSpec.__init__(
            self,
            name=name,
            arg_names=(),
            default_count=0,
            list_star_arg=list_star_arg,
            is_list_star_arg_single=True,
            dict_star_arg=dict_star_arg,
            type_shape=type_shape,
        )


builtin_dict_spec = BuiltinParameterSpecSinglePosArgStarDictArgs("dict")
builtin_any_spec = BuiltinParameterSpecNoKeywords("any", ("object",), default_count=0)
builtin_abs_spec = BuiltinParameterSpecNoKeywords("abs", ("object",), default_count=0)
builtin_all_spec = BuiltinParameterSpecNoKeywords("all", ("object",), default_count=0)

if python_version < 0x370:
    builtin_tuple_spec = BuiltinParameterSpec("tuple", ("sequence",), default_count=1)
    builtin_list_spec = BuiltinParameterSpec("list", ("sequence",), default_count=1)
else:
    builtin_tuple_spec = BuiltinParameterSpecNoKeywords(
        "tuple", ("sequence",), default_count=1
    )
    builtin_list_spec = BuiltinParameterSpecNoKeywords(
        "list", ("sequence",), default_count=1
    )

builtin_set_spec = BuiltinParameterSpecNoKeywords("set", ("iterable",), default_count=1)
builtin_frozenset_spec = BuiltinParameterSpecNoKeywords(
    "frozenset", ("iterable",), default_count=1
)

builtin_frozendict_spec = BuiltinParameterSpecSinglePosArgStarDictArgs("frozendict")

if python_version >= 0x3F0:
    builtin_sentinel_spec = BuiltinParameterSpec(
        "sentinel",
        (),
        pos_only_args=("name",),
        kw_only_args=("repr",),
        default_count=1,
    )
else:
    builtin_sentinel_spec = None

builtin_import_spec = BuiltinParameterSpec(
    "__import__", ("name", "globals", "locals", "fromlist", "level"), default_count=4
)

builtin_open_before_3_spec = BuiltinParameterSpec(
    "open", ("name", "mode", "buffering"), default_count=3
)

builtin_open_since_3_spec = BuiltinParameterSpec(
    "open",
    (
        "file",
        "mode",
        "buffering",
        "encoding",
        "errors",
        "newline",
        "closefd",
        "opener",
    ),
    default_count=7,
)

builtin_chr_spec = BuiltinParameterSpecNoKeywords("chr", ("i",), default_count=0)
builtin_ord_spec = BuiltinParameterSpecNoKeywords("ord", ("c",), default_count=0)
builtin_bin_spec = BuiltinParameterSpecNoKeywords("bin", ("number",), default_count=0)
builtin_oct_spec = BuiltinParameterSpecNoKeywords("oct", ("number",), default_count=0)
builtin_hex_spec = BuiltinParameterSpecNoKeywords("hex", ("number",), default_count=0)
builtin_id_spec = BuiltinParameterSpecNoKeywords("id", ("object",), default_count=0)
builtin_repr_spec = BuiltinParameterSpecNoKeywords("repr", ("object",), default_count=0)

builtin_dir_spec = BuiltinParameterSpecNoKeywords("dir", ("object",), default_count=1)
builtin_vars_spec = BuiltinParameterSpecNoKeywords("vars", ("object",), default_count=1)

builtin_locals_spec = BuiltinParameterSpecNoKeywords("locals", (), default_count=0)
builtin_globals_spec = BuiltinParameterSpecNoKeywords("globals", (), default_count=0)
builtin_eval_before_313_spec = BuiltinParameterSpecNoKeywords(
    "eval", ("source", "globals", "locals"), 2
)
# 3.13 made "globals" and "locals" keyword arguments.
builtin_eval_since_313_spec = BuiltinParameterSpecPosArgs(
    "eval", ("source",), ("globals", "locals"), default_count=2
)

# TODO: Convert the other specs with version differences, e.g. "int", "sum"
# and "enumerate", to the "_since_"/"_before_" naming too, with the version
# selection done in the users of the spec, and not here.
builtin_compile_before_3_spec = BuiltinParameterSpec(
    "compile",
    ("source", "filename", "mode", "flags", "dont_inherit"),
    default_count=2,
)
builtin_compile_since_3_spec = BuiltinParameterSpec(
    "compile",
    ("source", "filename", "mode", "flags", "dont_inherit", "optimize"),
    default_count=3,
)

builtin_exec_before_311_spec = BuiltinParameterSpecNoKeywords(
    "exec", ("source", "globals", "locals"), default_count=2
)
builtin_exec_since_311_spec = BuiltinParameterSpec(
    "exec",
    (),
    default_count=3,
    pos_only_args=("source", "globals", "locals"),
    kw_only_args=("closure",),
)
builtin_exec_since_313_spec = BuiltinParameterSpec(
    "exec",
    ("globals", "locals"),
    default_count=3,
    pos_only_args=("source",),
    kw_only_args=("closure",),
)

# Note: Iter in fact names its first argument if the default applies
# "collection", fixed up in a wrapper.
builtin_iter_spec = BuiltinParameterSpecNoKeywords(
    "iter", ("callable", "sentinel"), default_count=1
)
builtin_next_spec = BuiltinParameterSpecNoKeywords(
    "next", ("iterator", "default"), default_count=1
)

# Note: type with 1 and type with 3 arguments are too different.
builtin_type1_spec = BuiltinParameterSpecNoKeywords(
    "type", ("object",), default_count=0
)
builtin_type3_spec = BuiltinParameterSpecNoKeywords(
    "type", ("name", "bases", "dict"), default_count=0
)

builtin_super_spec = BuiltinParameterSpecNoKeywords(
    "super", ("type", "object"), default_count=1 if python_version < 0x300 else 2
)

builtin_hasattr_spec = BuiltinParameterSpecNoKeywords(
    "hasattr", ("object", "name"), default_count=0
)
builtin_getattr_spec = BuiltinParameterSpecNoKeywords(
    "getattr", ("object", "name", "default"), default_count=1
)
builtin_setattr_spec = BuiltinParameterSpecNoKeywords(
    "setattr", ("object", "name", "value"), default_count=0
)
builtin_delattr_spec = BuiltinParameterSpecNoKeywords(
    "delattr", ("object", "name"), default_count=0
)

builtin_isinstance_spec = BuiltinParameterSpecNoKeywords(
    "isinstance", ("instance", "classes"), default_count=0
)

builtin_issubclass_spec = BuiltinParameterSpecNoKeywords(
    "issubclass", ("cls", "classes"), default_count=0
)


class BuiltinBytearraySpec(BuiltinParameterSpecPosArgs):
    def isCompileTimeComputable(self, values):
        # For bytearray objects, we need to avoid the case of large bytearray
        # construction from an integer at compile time.

        result = BuiltinParameterSpec.isCompileTimeComputable(self, values=values)

        if result and len(values) == 1:
            index_value = values[0].getIndexValue()

            if index_value is None:
                return result

            return index_value <= 256
        else:
            return result


builtin_bytearray_spec = BuiltinBytearraySpec(
    "bytearray",
    (),
    ("source", "encoding", "errors"),
    default_count=2,
    example_arguments=("", "", ""),
)

builtin_bytes_p3_spec = BuiltinBytearraySpec(
    "bytes", (), ("source", "encoding", "errors"), default_count=3
)


class BuiltinSliceSpec(BuiltinParameterSpecNoKeywords):
    def isCompileTimeComputable(self, values):
        # Slices with mutable values, e.g. a list, must not be created at
        # compile time, as the mutable values become part of the slice, and
        # CPython creates a new slice object for these.
        for value in values:
            if (
                value is not None
                and value.isCompileTimeConstant()
                and value.isMutable()
            ):
                return False

        return BuiltinParameterSpecNoKeywords.isCompileTimeComputable(
            self, values=values
        )


# Beware: One argument version defines "stop", not "start".
builtin_slice_spec = BuiltinSliceSpec(
    "slice", ("start", "stop", "step"), default_count=2
)

builtin_hash_spec = BuiltinParameterSpecNoKeywords("hash", ("object",), default_count=0)

builtin_input_spec = BuiltinParameterSpecNoKeywords(
    "input", ("prompt",), default_count=1
)

builtin_format_spec = BuiltinParameterSpecNoKeywords(
    "format", ("value", "format_spec"), default_count=1
)

if python_version < 0x380:
    builtin_sum_spec = BuiltinParameterSpecNoKeywords(
        "sum", ("sequence", "start"), default_count=1
    )
else:
    builtin_sum_spec = BuiltinParameterSpecPosArgs(
        "sum", ("sequence",), ("start",), default_count=1
    )

builtin_staticmethod_spec = BuiltinParameterSpecNoKeywords(
    "staticmethod", ("function",), default_count=0
)
builtin_classmethod_spec = BuiltinParameterSpecNoKeywords(
    "classmethod", ("function",), default_count=0
)

builtin_sorted_since_3_spec = BuiltinParameterSpec(
    "sorted",
    (),
    pos_only_args=("iterable",),
    kw_only_args=("key", "reverse"),
    default_count=2,
    variations=(1, None),
    example_arguments=("", 1),
)

builtin_sorted_before_3_spec = BuiltinParameterSpec(
    "sorted",
    ("cmp", "key", "reverse"),
    pos_only_args=("iterable",),
    default_count=3,
    example_arguments=("", 1, 1, 1),
)

builtin_reversed_spec = BuiltinParameterSpecNoKeywords(
    "reversed", ("object",), default_count=0
)

if python_version < 0x300:
    builtin_enumerate_spec = BuiltinParameterSpec(
        "enumerate", ("sequence", "start"), default_count=1
    )
else:
    builtin_enumerate_spec = BuiltinParameterSpec(
        "enumerate", ("iterable", "start"), default_count=1
    )

builtin_enumerate_before_3_spec = BuiltinParameterSpec(
    "enumerate", ("sequence", "start"), default_count=1, variations=(1, 2)
)

builtin_enumerate_since_3_spec = BuiltinParameterSpec(
    "enumerate", ("iterable", "start"), default_count=1, variations=(1, 2)
)

builtin_zip_since_3_spec = BuiltinParameterSpecNoKeywords(
    "zip", (), default_count=0, list_star_arg="iterables"
)

builtin_zip_since_310_spec = BuiltinParameterSpec(
    "zip", (), default_count=1, list_star_arg="iterables", kw_only_args=("strict",)
)

builtin_zip_before_3_spec = BuiltinParameterSpecNoKeywords(
    "zip", (), default_count=0, list_star_arg="sequence"
)

builtin_memoryview_spec = BuiltinParameterSpec(
    "memoryview", ("object",), default_count=0
)

builtin_print_since_3_spec = BuiltinParameterSpec(
    "print",
    (),
    default_count=4,
    list_star_arg="objects",
    kw_only_args=("sep", "end", "file", "flush"),
    variations=(1, None),
)

builtin_print_before_3_spec = BuiltinParameterSpec(
    "print",
    (),
    default_count=3,
    list_star_arg="objects",
    kw_only_args=("sep", "end", "file"),
)

builtin_zip_spec = BuiltinParameterSpecNoKeywords(
    "zip", (), default_count=0, list_star_arg="iterables"
)

if python_version >= 0x3A0:
    builtin_zip310_spec = BuiltinParameterSpec(
        "zip", (), default_count=1, list_star_arg="iterables", kw_only_args=("strict",)
    )
else:
    builtin_zip310_spec = None


class BuiltinRangeSpec(BuiltinParameterSpecNoKeywords):
    def isCompileTimeComputable(self, values):
        # pylint: disable=too-many-branches,too-many-return-statements

        result = BuiltinParameterSpecNoKeywords.isCompileTimeComputable(
            self, values=values
        )

        if result:
            arg_count = len(values)

            if arg_count == 1:
                low = values[0]

                # Non-number constants deterministically raise TypeError at compile time.
                if not low.isNumberConstant():
                    return True

                return low.getCompileTimeConstant() < 256
            elif arg_count == 2:
                low, high = values

                if not low.isNumberConstant() or not high.isNumberConstant():
                    return True

                return (
                    high.getCompileTimeConstant() - low.getCompileTimeConstant() < 256
                )
            elif arg_count == 3:
                low, high, step = values

                if (
                    not low.isNumberConstant()
                    or not high.isNumberConstant()
                    or not step.isNumberConstant()
                ):
                    return True

                low = low.getCompileTimeConstant()
                high = high.getCompileTimeConstant()
                step = step.getCompileTimeConstant()

                # Zero step raises ValueError at compile time; avoid dividing by zero below.
                if step == 0:
                    return True

                if low < high:
                    if step < 0:
                        return True
                    else:
                        return math.ceil(float(high - low) / step) < 256
                else:
                    if step > 0:
                        return True
                    else:
                        return math.ceil(float(high - low) / step) < 256
            else:
                assert False
        else:
            return False


builtin_range_spec = BuiltinRangeSpec(
    "range", ("start", "stop", "step"), default_count=2
)

if python_version >= 0x300:
    builtin_ascii_spec = BuiltinParameterSpecNoKeywords(
        "ascii", ("object",), default_count=0
    )


builtin_divmod_spec = BuiltinParameterSpecNoKeywords(
    "divmod", ("left", "right"), default_count=0
)


def applyKeywordAliases(builtin_spec, pairs):
    # A non-None alias mapping also restricts the accepted keyword names, so
    # that internal argument names can differ from Python visible ones.
    keyword_aliases = builtin_spec.getKeywordAliases()

    if keyword_aliases is None:
        return pairs

    for pair_name, _pair_value in pairs:
        if pair_name not in keyword_aliases:
            raise TooManyArguments(
                TypeError(
                    "%s() got an unexpected keyword argument '%s'"
                    % (builtin_spec.getName(), pair_name)
                )
            )

    return tuple((keyword_aliases[pair_name], value) for pair_name, value in pairs)


class BuiltinArgumentOrderError(Exception):
    """Specializing the call would change its argument evaluation order."""


def _isKeywordOrderChanged(builtin_spec, args_dict, pairs):
    keyword_values = [
        value for _name, value in pairs if not value.isCompileTimeConstant()
    ]

    if len(keyword_values) < 2:
        return False

    matched_values = [args_dict[name] for name in builtin_spec.getArgumentNames()]
    star_dict_arg = builtin_spec.getStarDictArgumentName()
    if star_dict_arg is not None:
        matched_values.extend(value for _name, value in args_dict[star_dict_arg] or ())
    matched_values.extend(
        args_dict[name] for name in builtin_spec.getKwOnlyParameterNames()
    )

    keyword_value_set = set(keyword_values)
    return [
        value for value in matched_values if value in keyword_value_set
    ] != keyword_values


def _makeSourceOrderedBuiltinCall(
    node, builtin_spec, builtin_class, args_dict, source_values
):
    """Keep frame-sensitive built-ins specialized when argument order differs."""
    # Late imports, node modules import this one, e.g. through DictionaryNodes.
    # pylint: disable=too-many-locals
    from nuitka.nodes.OutlineNodes import ExpressionOutlineBody
    from nuitka.nodes.ReturnNodes import makeStatementReturn
    from nuitka.nodes.VariableAssignNodes import (
        makeStatementAssignmentVariable,
    )
    from nuitka.nodes.VariableRefNodes import ExpressionTempVariableRef
    from nuitka.tree.ReformulationTryFinallyStatements import (
        makeTryFinallyReleaseStatement,
    )
    from nuitka.tree.TreeHelpers import makeStatementsSequenceFromStatement

    source_ref = node.getSourceReference()

    outline_body = ExpressionOutlineBody(
        provider=node.getParentVariableProvider(),
        name="builtin_call_args",
        source_ref=source_ref,
    )
    statements = []
    variables = []
    references = {}

    for value in source_values:
        if not value.isCompileTimeConstant():
            variable = outline_body.allocateTempVariable(
                temp_scope=None,
                name="arg_%d" % len(variables),
                temp_type="object",
                late=True,
            )
            variables.append(variable)
            references[value] = ExpressionTempVariableRef(
                variable=variable, source_ref=value.getSourceReference()
            )
            statements.append(
                makeStatementAssignmentVariable(
                    variable=variable, source=value, source_ref=source_ref
                )
            )

    args_dict = dict(
        (name, references.get(value, value)) for name, value in args_dict.items()
    )
    result = builtin_class(
        *[args_dict[name] for name in builtin_spec.getArgumentNames()],
        source_ref=source_ref,
        **dict(
            (name, args_dict[name]) for name in builtin_spec.getKwOnlyParameterNames()
        )
    )
    statements.append(makeStatementReturn(expression=result, source_ref=source_ref))

    outline_body.setChildBody(
        makeStatementsSequenceFromStatement(
            statement=makeTryFinallyReleaseStatement(
                provider=outline_body,
                tried=statements,
                variables=variables,
                source_ref=source_ref,
            )
        )
    )

    return outline_body


def extractBuiltinArgs(
    node, builtin_spec, builtin_class, empty_special_class=None, preserve_order=False
):
    # pylint: disable=too-many-branches,too-many-locals,too-many-return-statements

    # TODO: Special hack for type.__prepare__(*args, **kwargs) to work with even
    # unknown dictionaries.

    if (
        builtin_spec.getStarListArgumentName()
        and builtin_spec.getStarDictArgumentName() == "kwargs"
        and not builtin_spec.getArgumentNames()
    ):
        return builtin_class(
            node.subnode_args, node.subnode_kwargs, source_ref=node.getSourceReference()
        )

    try:
        kw = node.subnode_kwargs

        # TODO: Could check for too many / too few, even if they are unknown, we
        # might raise that error, but that need not be optimized immediately.
        if kw is not None:
            if not kw.isMappingWithConstantStringKeys():
                return None

            pairs = kw.getMappingStringKeyPairs()

            if pairs and not builtin_spec.allowsKeywords():
                raise TooManyArguments(TypeError(builtin_spec.getKeywordRefusalText()))

            pairs = applyKeywordAliases(builtin_spec, pairs)
        else:
            pairs = ()

        args = node.subnode_args

        if args:
            if not args.canPredictIterationValues():
                return None

            positional = args.getIterationValues()
        else:
            positional = ()

        if not positional and not pairs and empty_special_class is not None:
            return empty_special_class(source_ref=node.getSourceReference())

        args_dict = matchCall(
            func_name=builtin_spec.getName(),
            args=builtin_spec.getArgumentNames(),
            kw_only_args=builtin_spec.getKwOnlyParameterNames(),
            star_list_arg=builtin_spec.getStarListArgumentName(),
            star_list_single_arg=builtin_spec.isStarListSingleArg(),
            star_dict_arg=builtin_spec.getStarDictArgumentName(),
            num_defaults=builtin_spec.getDefaultCount(),
            num_pos_only=builtin_spec.getPosOnlyParameterCount(),
            positional=positional,
            pairs=pairs,
            simulator=builtin_spec.getBuiltin(),
            example_arguments=builtin_spec.getExampleArguments(),
        )
    except TooManyArguments as e:
        from nuitka.nodes.NodeMakingHelpers import (
            makeRaiseExceptionReplacementExpressionFromInstance,
            wrapExpressionWithSideEffects,
        )

        return wrapExpressionWithSideEffects(
            new_node=makeRaiseExceptionReplacementExpressionFromInstance(
                expression=node, exception=e.getRealException()
            ),
            old_node=node,
            side_effects=node.extractSideEffectsPreCall(),
        )

    if _isKeywordOrderChanged(builtin_spec, args_dict, pairs):
        if not preserve_order:
            raise BuiltinArgumentOrderError

        return _makeSourceOrderedBuiltinCall(
            node,
            builtin_spec,
            builtin_class,
            args_dict,
            positional + tuple(value for _name, value in pairs),
        )

    args_list = []

    for argument_name in builtin_spec.getArgumentNames():
        args_list.append(args_dict[argument_name])

    if builtin_spec.getStarListArgumentName() is not None:
        args_list.append(args_dict[builtin_spec.getStarListArgumentName()] or ())

    if builtin_spec.getStarDictArgumentName() is not None:
        args_list.append(args_dict[builtin_spec.getStarDictArgumentName()] or ())

    result = builtin_class(
        *args_list,
        source_ref=node.getSourceReference(),
        **dict(
            (argument_name, args_dict[argument_name])
            for argument_name in builtin_spec.getKwOnlyParameterNames()
        )
    )

    if python_version < 0x380:
        result.setCompatibleSourceReference(node.getCompatibleSourceReference())

    return result


class BuiltinMethodParameterSpecBase(BuiltinParameterSpec):
    __slots__ = ()

    def __init__(
        self,
        name,
        arg_names=(),
        default_count=0,
        list_star_arg=None,
        dict_star_arg=None,
        pos_only_args=(),
        kw_only_args=(),
        type_shape=None,
    ):
        BuiltinParameterSpec.__init__(
            self,
            name=self.method_prefix + "." + name,
            arg_names=arg_names,
            default_count=default_count,
            list_star_arg=list_star_arg,
            dict_star_arg=dict_star_arg,
            pos_only_args=pos_only_args,
            kw_only_args=kw_only_args,
            type_shape=type_shape,
        )


class BuiltinMethodParameterSpecNoKeywordsBase(BuiltinParameterSpecNoKeywords):
    __slots__ = ()

    method_prefix = None

    def __init__(
        self,
        name,
        arg_names=(),
        default_count=0,
        list_star_arg=None,
        dict_star_arg=None,
        pos_only_args=(),
        kw_only_args=(),
        type_shape=None,
    ):
        BuiltinParameterSpecNoKeywords.__init__(
            self,
            name=self.method_prefix + "." + name,
            arg_names=arg_names,
            default_count=default_count,
            list_star_arg=list_star_arg,
            dict_star_arg=dict_star_arg,
            pos_only_args=pos_only_args,
            kw_only_args=kw_only_args,
            type_shape=type_shape,
        )

    if states.is_full_compat:

        def getKeywordRefusalText(self):
            assert "." in self.name, self.name

            if self.method_prefix == "bytes":
                type_example_value = "b''"
            elif self.method_prefix == "str":
                type_example_value = "''"
            elif self.method_prefix == "unicode":
                type_example_value = "u''"
            elif self.method_prefix == "dict":
                type_example_value = "{}"
            elif self.method_prefix == "list":
                type_example_value = "[]"
            elif self.method_prefix == "type":
                type_example_value = "type"
            else:
                return "%s() takes no keyword arguments" % self.name

            try:
                eval(  # pylint: disable=eval-used
                    "%s.%s(x=1)" % (type_example_value, self.name.split(".")[-1])
                )
            except TypeError as e:
                return str(e)
            else:
                assert False, self.name

    else:

        def getKeywordRefusalText(self):
            return "%s() takes no keyword arguments" % self.name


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
