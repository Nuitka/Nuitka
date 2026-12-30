#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


# We are not avoiding these in generated code at all
# pylint: disable=I0021,line-too-long,too-many-instance-attributes,too-many-lines
# pylint: disable=too-many-arguments,too-many-return-statements,too-many-statements
# pylint: disable=literal-comparison


"""Hard import nodes

WARNING, this code is GENERATED. Modify the templates HardImportReferenceNode.py.j2, HardImportCallNode.py.j2 instead!

spell-checker: ignore __prepare__ anchor append args autograph buffering capitalize
spell-checker: ignore casefold center chars clear closefd copy count decode default delete
spell-checker: ignore dist distribution_name encode encoding end endswith errors exit_code
spell-checker: ignore expandtabs experimental_attributes experimental_autograph_options
spell-checker: ignore experimental_compile experimental_follow_type_hints
spell-checker: ignore experimental_implements experimental_relax_shapes extend file
spell-checker: ignore fillchar find format format_map formatmap fromkeys func get group
spell-checker: ignore handle has_key haskey index input_signature insert isalnum isalpha
spell-checker: ignore isascii isdecimal isdigit isidentifier islower isnumeric isprintable
spell-checker: ignore isspace istitle isupper item items iterable iteritems iterkeys
spell-checker: ignore itervalues jit_compile join keepends key keys kwargs ljust lower
spell-checker: ignore lstrip maketrans maxsplit mode name new newline object old opener p
spell-checker: ignore package package_or_requirement pairs partition path pop popitem
spell-checker: ignore prefix prepare reduce_retracing remove replace resource
spell-checker: ignore resource_name reverse rfind rindex rjust rpartition rsplit rstrip s
spell-checker: ignore sep setdefault sort split splitlines start startswith stop strip sub
spell-checker: ignore suffix swapcase table tabsize title translate update upper use_errno
spell-checker: ignore use_last_error value values viewitems viewkeys viewvalues width
spell-checker: ignore winmode zfill
"""

import os
from abc import abstractmethod

from nuitka.options.Options import shallMakeModule
from nuitka.PythonVersions import python_version
from nuitka.specs.BuiltinParameterSpecs import extractBuiltinArgs
from nuitka.specs.HardImportSpecs import (
    builtin_memoryview_spec,
    builtin_open_before_3_spec,
    builtin_open_since_3_spec,
    builtin_print_before_3_spec,
    builtin_print_since_3_spec,
    builtin_reversed_spec,
    builtin_sorted_before_3_spec,
    builtin_sorted_since_3_spec,
    ctypes_cdll_before_38_spec,
    ctypes_cdll_since_38_spec,
    importlib_metadata_backport_distribution_spec,
    importlib_metadata_backport_entry_points_spec,
    importlib_metadata_backport_metadata_spec,
    importlib_metadata_backport_version_spec,
    importlib_metadata_distribution_spec,
    importlib_metadata_entry_points_before_310_spec,
    importlib_metadata_entry_points_since_310_spec,
    importlib_metadata_metadata_spec,
    importlib_metadata_version_spec,
    importlib_resources_backport_files_spec,
    importlib_resources_backport_open_binary_spec,
    importlib_resources_backport_open_text_spec,
    importlib_resources_backport_read_binary_spec,
    importlib_resources_backport_read_text_spec,
    importlib_resources_files_since_312_spec,
    importlib_resources_files_since_315_spec,
    importlib_resources_files_spec,
    importlib_resources_open_binary_spec,
    importlib_resources_open_text_spec,
    importlib_resources_read_binary_spec,
    importlib_resources_read_text_before_313_spec,
    importlib_resources_read_text_since_313_spec,
    os_fspath_spec,
    os_listdir_spec,
    os_lstat_spec,
    os_path_abspath_spec,
    os_path_basename_spec,
    os_path_dirname_spec,
    os_path_exists_spec,
    os_path_isabs_spec,
    os_path_isdir_spec,
    os_path_isfile_spec,
    os_path_join_spec,
    os_path_normpath_spec,
    os_stat_spec,
    os_uname_spec,
    pkg_resources_get_distribution_spec,
    pkg_resources_iter_entry_points_spec,
    pkg_resources_require_spec,
    pkg_resources_resource_stream_spec,
    pkg_resources_resource_string_spec,
    pkgutil_get_data_spec,
    pkgutil_iter_modules_spec,
    sys_exit_spec,
    tensorflow_function_spec,
)

from .BuiltinRefNodes import ExpressionBuiltinRef
from .ChildrenHavingMixins import (
    ChildHavingAnchorOptionalMixin,
    ChildHavingDistMixin,
    ChildHavingDistributionNameMixin,
    ChildHavingExitCodeOptionalMixin,
    ChildHavingIterableOptionalMixin,
    ChildHavingObjectMixin,
    ChildHavingObjectsTupleMixin,
    ChildHavingPackageMixin,
    ChildHavingParamsTupleMixin,
    ChildHavingPathMixin,
    ChildHavingPathOptionalMixin,
    ChildHavingPathsTupleMixin,
    ChildHavingPMixin,
    ChildHavingRequirementsTupleMixin,
    ChildHavingSMixin,
    ChildrenHavingAnchorOptionalPackageOptionalMixin,
    ChildrenHavingFileModeOptionalBufferingOptionalEncodingOptionalErrorsOptionalNewlineOptionalClosefdOptionalOpenerOptionalMixin,
    ChildrenHavingFuncOptionalInputSignatureOptionalAutographOptionalJitCompileOptionalReduceRetracingOptionalExperimentalImplementsOptionalExperimentalAutographOptionsOptionalExperimentalAttributesOptionalExperimentalRelaxShapesOptionalExperimentalCompileOptionalExperimentalFollowTypeHintsOptionalMixin,
    ChildrenHavingGroupNameOptionalMixin,
    ChildrenHavingIterableCmpOptionalKeyOptionalReverseOptionalMixin,
    ChildrenHavingIterableOptionalKeyOptionalReverseOptionalMixin,
    ChildrenHavingNameModeOptionalHandleOptionalUseErrnoOptionalUseLastErrorOptionalMixin,
    ChildrenHavingNameModeOptionalHandleOptionalUseErrnoOptionalUseLastErrorOptionalWinmodeOptionalMixin,
    ChildrenHavingNameOptionalModeOptionalBufferingOptionalMixin,
    ChildrenHavingObjectsTupleSepOptionalEndOptionalFileOptionalFlushOptionalMixin,
    ChildrenHavingObjectsTupleSepOptionalEndOptionalFileOptionalMixin,
    ChildrenHavingPackageOptionalResourcesTupleEncodingOptionalErrorsOptionalMixin,
    ChildrenHavingPackageOrRequirementResourceNameMixin,
    ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin,
    ChildrenHavingPackageResourceMixin,
    ChildrenHavingPathOptionalDirFdOptionalFollowSymlinksOptionalMixin,
    ChildrenHavingPathOptionalDirFdOptionalMixin,
    ChildrenHavingPathOptionalPrefixOptionalMixin,
)
from .ExpressionBases import ExpressionBase
from .ExpressionShapeMixins import (
    ExpressionBoolShapeExactMixin,
    ExpressionBytesShapeExactMixin,
    ExpressionDictShapeExactMixin,
    ExpressionStrShapeExactMixin,
)
from .HardImportNodes import addBuiltinRefNode, addHardImportNodeClass
from .ImportHardNodes import (
    ExpressionImportModuleNameHardExistsSpecificBase,
    makeHardModuleUsageAttempts,
)


class ExpressionBuiltinsMemoryviewRef(ExpressionBuiltinRef):
    """Function reference 'builtins.memoryview'."""

    kind = "EXPRESSION_BUILTINS_MEMORYVIEW_REF"

    def __init__(self, source_ref):
        ExpressionBuiltinRef.__init__(
            self,
            builtin_name="memoryview",
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .BuiltinTypeNodes import ExpressionBuiltinsMemoryviewCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionBuiltinsMemoryviewCall,
            builtin_spec=builtin_memoryview_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'builtins.memoryview' recognized.",
        )


addBuiltinRefNode("memoryview", ExpressionBuiltinsMemoryviewRef)


class ExpressionBuiltinsMemoryviewCallBase(ChildHavingObjectMixin, ExpressionBase):
    """Base class for 'builtins.memoryview' call node."""

    named_children = ("object",)

    __slots__ = ("attempted",)

    spec = builtin_memoryview_spec

    def __init__(self, object_arg, source_ref):

        ChildHavingObjectMixin.__init__(
            self,
            object_arg=object_arg,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_memoryview_spec.isCompileTimeComputable(
            (self.subnode_object,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsOpenRef(ExpressionBuiltinRef):
    """Function reference 'builtins.open'."""

    kind = "EXPRESSION_BUILTINS_OPEN_REF"

    def __init__(self, source_ref):
        ExpressionBuiltinRef.__init__(
            self,
            builtin_name="open",
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x300:
            from .BuiltinOpenNodes import ExpressionBuiltinsOpenSince3Call

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionBuiltinsOpenSince3Call,
                builtin_spec=builtin_open_since_3_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'builtins.open' recognized.",
            )

        if python_version < 0x300:
            from .BuiltinOpenNodes import ExpressionBuiltinsOpenBefore3Call

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionBuiltinsOpenBefore3Call,
                builtin_spec=builtin_open_before_3_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'builtins.open' recognized.",
            )


addBuiltinRefNode("open", ExpressionBuiltinsOpenRef)


class ExpressionBuiltinsOpenSince3CallBase(
    ChildrenHavingFileModeOptionalBufferingOptionalEncodingOptionalErrorsOptionalNewlineOptionalClosefdOptionalOpenerOptionalMixin,
    ExpressionBase,
):
    """Base class for 'builtins.open' call node."""

    python_version_spec = ">= 0x300"

    named_children = (
        "file",
        "mode|optional",
        "buffering|optional",
        "encoding|optional",
        "errors|optional",
        "newline|optional",
        "closefd|optional",
        "opener|optional",
    )

    __slots__ = ("attempted",)

    spec = builtin_open_since_3_spec

    def __init__(
        self,
        file,
        mode,
        buffering,
        encoding,
        errors,
        newline,
        closefd,
        opener,
        source_ref,
    ):

        ChildrenHavingFileModeOptionalBufferingOptionalEncodingOptionalErrorsOptionalNewlineOptionalClosefdOptionalOpenerOptionalMixin.__init__(
            self,
            file=file,
            mode=mode,
            buffering=buffering,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
            opener=opener,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_open_since_3_spec.isCompileTimeComputable(
            (
                self.subnode_file,
                self.subnode_mode,
                self.subnode_buffering,
                self.subnode_encoding,
                self.subnode_errors,
                self.subnode_newline,
                self.subnode_closefd,
                self.subnode_opener,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsOpenBefore3CallBase(
    ChildrenHavingNameOptionalModeOptionalBufferingOptionalMixin, ExpressionBase
):
    """Base class for 'builtins.open' call node."""

    python_version_spec = "< 0x300"

    named_children = (
        "name|optional",
        "mode|optional",
        "buffering|optional",
    )

    __slots__ = ("attempted",)

    spec = builtin_open_before_3_spec

    def __init__(self, name, mode, buffering, source_ref):

        ChildrenHavingNameOptionalModeOptionalBufferingOptionalMixin.__init__(
            self,
            name=name,
            mode=mode,
            buffering=buffering,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_open_before_3_spec.isCompileTimeComputable(
            (
                self.subnode_name,
                self.subnode_mode,
                self.subnode_buffering,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsPrintRef(ExpressionBuiltinRef):
    """Function reference 'builtins.print'."""

    kind = "EXPRESSION_BUILTINS_PRINT_REF"

    def __init__(self, source_ref):
        ExpressionBuiltinRef.__init__(
            self,
            builtin_name="print",
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x300:
            from .PrintNodes import makeExpressionBuiltinsPrintSince3Call

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=makeExpressionBuiltinsPrintSince3Call,
                builtin_spec=builtin_print_since_3_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'builtins.print' recognized.",
            )

        if python_version < 0x300:
            from .PrintNodes import ExpressionBuiltinsPrintBefore3Call

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionBuiltinsPrintBefore3Call,
                builtin_spec=builtin_print_before_3_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'builtins.print' recognized.",
            )


addBuiltinRefNode("print", ExpressionBuiltinsPrintRef)


class ExpressionBuiltinsPrintSince3Call1Base(
    ChildHavingObjectsTupleMixin, ExpressionBase
):
    """Base class for 'builtins.print' call node."""

    python_version_spec = ">= 0x300"

    named_children = ("objects|tuple",)

    __slots__ = ("attempted",)

    spec = builtin_print_since_3_spec

    def __init__(self, objects, source_ref):

        ChildHavingObjectsTupleMixin.__init__(
            self,
            objects=objects,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_print_since_3_spec.isCompileTimeComputable(
            () + self.subnode_objects
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsPrintSince3CallBase(
    ChildrenHavingObjectsTupleSepOptionalEndOptionalFileOptionalFlushOptionalMixin,
    ExpressionBase,
):
    """Base class for 'builtins.print' call node."""

    python_version_spec = ">= 0x300"

    named_children = (
        "objects|tuple",
        "sep|optional",
        "end|optional",
        "file|optional",
        "flush|optional",
    )

    __slots__ = ("attempted",)

    spec = builtin_print_since_3_spec

    def __init__(self, objects, sep, end, file, flush, source_ref):

        ChildrenHavingObjectsTupleSepOptionalEndOptionalFileOptionalFlushOptionalMixin.__init__(
            self,
            objects=objects,
            sep=sep,
            end=end,
            file=file,
            flush=flush,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_print_since_3_spec.isCompileTimeComputable(
            () + self.subnode_objects
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsPrintBefore3CallBase(
    ChildrenHavingObjectsTupleSepOptionalEndOptionalFileOptionalMixin, ExpressionBase
):
    """Base class for 'builtins.print' call node."""

    python_version_spec = "< 0x300"

    named_children = (
        "objects|tuple",
        "sep|optional",
        "end|optional",
        "file|optional",
    )

    __slots__ = ("attempted",)

    spec = builtin_print_before_3_spec

    def __init__(self, objects, sep, end, file, source_ref):

        ChildrenHavingObjectsTupleSepOptionalEndOptionalFileOptionalMixin.__init__(
            self,
            objects=objects,
            sep=sep,
            end=end,
            file=file,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_print_before_3_spec.isCompileTimeComputable(
            () + self.subnode_objects
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsReversedRef(ExpressionBuiltinRef):
    """Function reference 'builtins.reversed'."""

    kind = "EXPRESSION_BUILTINS_REVERSED_REF"

    def __init__(self, source_ref):
        ExpressionBuiltinRef.__init__(
            self,
            builtin_name="reversed",
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .BuiltinIteratorNodes import ExpressionBuiltinsReversedCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionBuiltinsReversedCall,
            builtin_spec=builtin_reversed_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'builtins.reversed' recognized.",
        )


addBuiltinRefNode("reversed", ExpressionBuiltinsReversedRef)


class ExpressionBuiltinsReversedCallBase(ChildHavingObjectMixin, ExpressionBase):
    """Base class for 'builtins.reversed' call node."""

    named_children = ("object",)

    __slots__ = ("attempted",)

    spec = builtin_reversed_spec

    def __init__(self, object_arg, source_ref):

        ChildHavingObjectMixin.__init__(
            self,
            object_arg=object_arg,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_reversed_spec.isCompileTimeComputable(
            (self.subnode_object,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsSortedRef(ExpressionBuiltinRef):
    """Function reference 'builtins.sorted'."""

    kind = "EXPRESSION_BUILTINS_SORTED_REF"

    def __init__(self, source_ref):
        ExpressionBuiltinRef.__init__(
            self,
            builtin_name="sorted",
            source_ref=source_ref,
        )

    @staticmethod
    def getDetails():
        return {}

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x300:
            from .BuiltinIteratorNodes import (
                makeExpressionBuiltinsSortedSince3Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=makeExpressionBuiltinsSortedSince3Call,
                builtin_spec=builtin_sorted_since_3_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'builtins.sorted' recognized.",
            )

        if python_version < 0x300:
            from .BuiltinIteratorNodes import (
                ExpressionBuiltinsSortedBefore3Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionBuiltinsSortedBefore3Call,
                builtin_spec=builtin_sorted_before_3_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'builtins.sorted' recognized.",
            )


addBuiltinRefNode("sorted", ExpressionBuiltinsSortedRef)


class ExpressionBuiltinsSortedSince3Call1Base(
    ChildHavingIterableOptionalMixin, ExpressionBase
):
    """Base class for 'builtins.sorted' call node."""

    python_version_spec = ">= 0x300"

    named_children = ("iterable|optional",)

    __slots__ = ("attempted",)

    spec = builtin_sorted_since_3_spec

    def __init__(self, iterable, source_ref):

        ChildHavingIterableOptionalMixin.__init__(
            self,
            iterable=iterable,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_sorted_since_3_spec.isCompileTimeComputable(
            (self.subnode_iterable,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsSortedSince3CallBase(
    ChildrenHavingIterableOptionalKeyOptionalReverseOptionalMixin, ExpressionBase
):
    """Base class for 'builtins.sorted' call node."""

    python_version_spec = ">= 0x300"

    named_children = (
        "iterable|optional",
        "key|optional",
        "reverse|optional",
    )

    __slots__ = ("attempted",)

    spec = builtin_sorted_since_3_spec

    def __init__(self, iterable, key, reverse, source_ref):

        ChildrenHavingIterableOptionalKeyOptionalReverseOptionalMixin.__init__(
            self,
            iterable=iterable,
            key=key,
            reverse=reverse,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_sorted_since_3_spec.isCompileTimeComputable(
            (self.subnode_iterable,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinsSortedBefore3CallBase(
    ChildrenHavingIterableCmpOptionalKeyOptionalReverseOptionalMixin, ExpressionBase
):
    """Base class for 'builtins.sorted' call node."""

    python_version_spec = "< 0x300"

    named_children = (
        "iterable",
        "cmp|optional",
        "key|optional",
        "reverse|optional",
    )

    __slots__ = ("attempted",)

    spec = builtin_sorted_before_3_spec

    def __init__(self, iterable, cmp, key, reverse, source_ref):

        ChildrenHavingIterableCmpOptionalKeyOptionalReverseOptionalMixin.__init__(
            self,
            iterable=iterable,
            cmp=cmp,
            key=key,
            reverse=reverse,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not builtin_sorted_before_3_spec.isCompileTimeComputable(
            (
                self.subnode_iterable,
                self.subnode_cmp,
                self.subnode_key,
                self.subnode_reverse,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionCtypesCdllRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'ctypes.CDLL'."""

    kind = "EXPRESSION_CTYPES_CDLL_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="ctypes",
            import_name="CDLL",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x380:
            from .CtypesNodes import ExpressionCtypesCdllSince38Call

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionCtypesCdllSince38Call,
                builtin_spec=ctypes_cdll_since_38_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'ctypes.CDLL' recognized.",
            )

        if python_version < 0x380:
            from .CtypesNodes import ExpressionCtypesCdllBefore38Call

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionCtypesCdllBefore38Call,
                builtin_spec=ctypes_cdll_before_38_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'ctypes.CDLL' recognized.",
            )


addHardImportNodeClass(ExpressionCtypesCdllRef, ctypes_cdll_since_38_spec)


class ExpressionCtypesCdllSince38CallBase(
    ChildrenHavingNameModeOptionalHandleOptionalUseErrnoOptionalUseLastErrorOptionalWinmodeOptionalMixin,
    ExpressionBase,
):
    """Base class for 'ctypes.CDLL' call node."""

    python_version_spec = ">= 0x380"

    named_children = (
        "name",
        "mode|optional",
        "handle|optional",
        "use_errno|optional",
        "use_last_error|optional",
        "winmode|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = ctypes_cdll_since_38_spec

    def __init__(
        self, name, mode, handle, use_errno, use_last_error, winmode, source_ref
    ):

        ChildrenHavingNameModeOptionalHandleOptionalUseErrnoOptionalUseLastErrorOptionalWinmodeOptionalMixin.__init__(
            self,
            name=name,
            mode=mode,
            handle=handle,
            use_errno=use_errno,
            use_last_error=use_last_error,
            winmode=winmode,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="ctypes", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if self.attempted or not ctypes_cdll_since_38_spec.isCompileTimeComputable(
            (
                self.subnode_name,
                self.subnode_mode,
                self.subnode_handle,
                self.subnode_use_errno,
                self.subnode_use_last_error,
                self.subnode_winmode,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionCtypesCdllBefore38CallBase(
    ChildrenHavingNameModeOptionalHandleOptionalUseErrnoOptionalUseLastErrorOptionalMixin,
    ExpressionBase,
):
    """Base class for 'ctypes.CDLL' call node."""

    python_version_spec = "< 0x380"

    named_children = (
        "name",
        "mode|optional",
        "handle|optional",
        "use_errno|optional",
        "use_last_error|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = ctypes_cdll_before_38_spec

    def __init__(self, name, mode, handle, use_errno, use_last_error, source_ref):

        ChildrenHavingNameModeOptionalHandleOptionalUseErrnoOptionalUseLastErrorOptionalMixin.__init__(
            self,
            name=name,
            mode=mode,
            handle=handle,
            use_errno=use_errno,
            use_last_error=use_last_error,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="ctypes", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if self.attempted or not ctypes_cdll_before_38_spec.isCompileTimeComputable(
            (
                self.subnode_name,
                self.subnode_mode,
                self.subnode_handle,
                self.subnode_use_errno,
                self.subnode_use_last_error,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataBackportDistributionRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_metadata.distribution'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_BACKPORT_DISTRIBUTION_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_metadata",
            import_name="distribution",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            ExpressionImportlibMetadataBackportDistributionCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibMetadataBackportDistributionCall,
            builtin_spec=importlib_metadata_backport_distribution_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_metadata.distribution' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataBackportDistributionRef,
    importlib_metadata_backport_distribution_spec,
)


class ExpressionImportlibMetadataBackportDistributionCallBase(
    ChildHavingDistributionNameMixin, ExpressionBase
):
    """Base class for 'importlib_metadata.distribution' call node."""

    named_children = ("distribution_name",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_backport_distribution_spec

    def __init__(self, distribution_name, source_ref):

        ChildHavingDistributionNameMixin.__init__(
            self,
            distribution_name=distribution_name,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_backport_distribution_spec.isCompileTimeComputable(
                (self.subnode_distribution_name,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataBackportEntryPointsRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_metadata.entry_points'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_BACKPORT_ENTRY_POINTS_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_metadata",
            import_name="entry_points",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            makeExpressionImportlibMetadataBackportEntryPointsCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionImportlibMetadataBackportEntryPointsCall,
            builtin_spec=importlib_metadata_backport_entry_points_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_metadata.entry_points' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataBackportEntryPointsRef,
    importlib_metadata_backport_entry_points_spec,
)


class ExpressionImportlibMetadataBackportEntryPointsCallBase(
    ChildHavingParamsTupleMixin, ExpressionBase
):
    """Base class for 'importlib_metadata.entry_points' call node."""

    named_children = ("params|tuple",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_backport_entry_points_spec

    def __init__(self, params, source_ref):

        ChildHavingParamsTupleMixin.__init__(
            self,
            params=params,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_backport_entry_points_spec.isCompileTimeComputable(
                () + self.subnode_params
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataBackportMetadataRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_metadata.metadata'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_BACKPORT_METADATA_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_metadata",
            import_name="metadata",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            makeExpressionImportlibMetadataBackportMetadataCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionImportlibMetadataBackportMetadataCall,
            builtin_spec=importlib_metadata_backport_metadata_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_metadata.metadata' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataBackportMetadataRef,
    importlib_metadata_backport_metadata_spec,
)


class ExpressionImportlibMetadataBackportMetadataCallBase(
    ChildHavingDistributionNameMixin, ExpressionBase
):
    """Base class for 'importlib_metadata.metadata' call node."""

    named_children = ("distribution_name",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_backport_metadata_spec

    def __init__(self, distribution_name, source_ref):

        ChildHavingDistributionNameMixin.__init__(
            self,
            distribution_name=distribution_name,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_backport_metadata_spec.isCompileTimeComputable(
                (self.subnode_distribution_name,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataBackportVersionRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_metadata.version'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_BACKPORT_VERSION_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_metadata",
            import_name="version",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            ExpressionImportlibMetadataBackportVersionCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibMetadataBackportVersionCall,
            builtin_spec=importlib_metadata_backport_version_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_metadata.version' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataBackportVersionRef,
    importlib_metadata_backport_version_spec,
)


class ExpressionImportlibMetadataBackportVersionCallBase(
    ChildHavingDistributionNameMixin, ExpressionBase
):
    """Base class for 'importlib_metadata.version' call node."""

    named_children = ("distribution_name",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_backport_version_spec

    def __init__(self, distribution_name, source_ref):

        ChildHavingDistributionNameMixin.__init__(
            self,
            distribution_name=distribution_name,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_backport_version_spec.isCompileTimeComputable(
                (self.subnode_distribution_name,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataDistributionRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.metadata.distribution'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_DISTRIBUTION_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.metadata",
            import_name="distribution",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            ExpressionImportlibMetadataDistributionCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibMetadataDistributionCall,
            builtin_spec=importlib_metadata_distribution_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.metadata.distribution' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataDistributionRef, importlib_metadata_distribution_spec
)


class ExpressionImportlibMetadataDistributionCallBase(
    ChildHavingDistributionNameMixin, ExpressionBase
):
    """Base class for 'importlib.metadata.distribution' call node."""

    named_children = ("distribution_name",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_distribution_spec

    def __init__(self, distribution_name, source_ref):

        ChildHavingDistributionNameMixin.__init__(
            self,
            distribution_name=distribution_name,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_distribution_spec.isCompileTimeComputable(
                (self.subnode_distribution_name,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataEntryPointsRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.metadata.entry_points'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_ENTRY_POINTS_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.metadata",
            import_name="entry_points",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x3A0:
            from .PackageMetadataNodes import (
                makeExpressionImportlibMetadataEntryPointsSince310Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=makeExpressionImportlibMetadataEntryPointsSince310Call,
                builtin_spec=importlib_metadata_entry_points_since_310_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'importlib.metadata.entry_points' recognized.",
            )

        if python_version < 0x3A0:
            from .PackageMetadataNodes import (
                ExpressionImportlibMetadataEntryPointsBefore310Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionImportlibMetadataEntryPointsBefore310Call,
                builtin_spec=importlib_metadata_entry_points_before_310_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'importlib.metadata.entry_points' recognized.",
            )


addHardImportNodeClass(
    ExpressionImportlibMetadataEntryPointsRef,
    importlib_metadata_entry_points_since_310_spec,
)


class ExpressionImportlibMetadataEntryPointsSince310CallBase(
    ChildHavingParamsTupleMixin, ExpressionBase
):
    """Base class for 'importlib.metadata.entry_points' call node."""

    python_version_spec = ">= 0x3a0"

    named_children = ("params|tuple",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_entry_points_since_310_spec

    def __init__(self, params, source_ref):

        ChildHavingParamsTupleMixin.__init__(
            self,
            params=params,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_entry_points_since_310_spec.isCompileTimeComputable(
                () + self.subnode_params
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataEntryPointsBefore310CallBase(
    ExpressionDictShapeExactMixin, ExpressionBase
):
    """Base class for 'importlib.metadata.entry_points' call node."""

    python_version_spec = "< 0x3a0"

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_entry_points_before_310_spec

    def __init__(self, source_ref):

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def finalize(self):
        del self.parent

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpressionRaw(self, trace_collection):
        if self.attempted:
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataMetadataRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.metadata.metadata'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_METADATA_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.metadata",
            import_name="metadata",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            makeExpressionImportlibMetadataMetadataCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionImportlibMetadataMetadataCall,
            builtin_spec=importlib_metadata_metadata_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.metadata.metadata' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataMetadataRef, importlib_metadata_metadata_spec
)


class ExpressionImportlibMetadataMetadataCallBase(
    ChildHavingDistributionNameMixin, ExpressionBase
):
    """Base class for 'importlib.metadata.metadata' call node."""

    named_children = ("distribution_name",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_metadata_spec

    def __init__(self, distribution_name, source_ref):

        ChildHavingDistributionNameMixin.__init__(
            self,
            distribution_name=distribution_name,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_metadata_spec.isCompileTimeComputable(
                (self.subnode_distribution_name,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibMetadataVersionRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.metadata.version'."""

    kind = "EXPRESSION_IMPORTLIB_METADATA_VERSION_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.metadata",
            import_name="version",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            ExpressionImportlibMetadataVersionCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibMetadataVersionCall,
            builtin_spec=importlib_metadata_version_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.metadata.version' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibMetadataVersionRef, importlib_metadata_version_spec
)


class ExpressionImportlibMetadataVersionCallBase(
    ChildHavingDistributionNameMixin, ExpressionBase
):
    """Base class for 'importlib.metadata.version' call node."""

    named_children = ("distribution_name",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_metadata_version_spec

    def __init__(self, distribution_name, source_ref):

        ChildHavingDistributionNameMixin.__init__(
            self,
            distribution_name=distribution_name,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.metadata", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_metadata_version_spec.isCompileTimeComputable(
                (self.subnode_distribution_name,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesBackportFilesRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_resources.files'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_BACKPORT_FILES_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_resources",
            import_name="files",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionImportlibResourcesBackportFilesCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibResourcesBackportFilesCall,
            builtin_spec=importlib_resources_backport_files_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_resources.files' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesBackportFilesRef,
    importlib_resources_backport_files_spec,
)


class ExpressionImportlibResourcesBackportFilesCallBase(
    ChildHavingPackageMixin, ExpressionBase
):
    """Base class for 'importlib_resources.files' call node."""

    named_children = ("package",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_backport_files_spec

    def __init__(self, package, source_ref):

        ChildHavingPackageMixin.__init__(
            self,
            package=package,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_backport_files_spec.isCompileTimeComputable(
                (self.subnode_package,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesBackportOpenBinaryRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_resources.open_binary'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_BACKPORT_OPEN_BINARY_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_resources",
            import_name="open_binary",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionImportlibResourcesBackportOpenBinaryCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibResourcesBackportOpenBinaryCall,
            builtin_spec=importlib_resources_backport_open_binary_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_resources.open_binary' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesBackportOpenBinaryRef,
    importlib_resources_backport_open_binary_spec,
)


class ExpressionImportlibResourcesBackportOpenBinaryCallBase(
    ChildrenHavingPackageResourceMixin, ExpressionBase
):
    """Base class for 'importlib_resources.open_binary' call node."""

    named_children = (
        "package",
        "resource",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_backport_open_binary_spec

    def __init__(self, package, resource, source_ref):

        ChildrenHavingPackageResourceMixin.__init__(
            self,
            package=package,
            resource=resource,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_backport_open_binary_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesBackportOpenTextRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_resources.open_text'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_BACKPORT_OPEN_TEXT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_resources",
            import_name="open_text",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            makeExpressionImportlibResourcesBackportOpenTextCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionImportlibResourcesBackportOpenTextCall,
            builtin_spec=importlib_resources_backport_open_text_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_resources.open_text' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesBackportOpenTextRef,
    importlib_resources_backport_open_text_spec,
)


class ExpressionImportlibResourcesBackportOpenTextCallBase(
    ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin, ExpressionBase
):
    """Base class for 'importlib_resources.open_text' call node."""

    named_children = (
        "package",
        "resource",
        "encoding|optional",
        "errors|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_backport_open_text_spec

    def __init__(self, package, resource, encoding, errors, source_ref):

        ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin.__init__(
            self,
            package=package,
            resource=resource,
            encoding=encoding,
            errors=errors,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_backport_open_text_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                    self.subnode_encoding,
                    self.subnode_errors,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesBackportReadBinaryRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_resources.read_binary'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_BACKPORT_READ_BINARY_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_resources",
            import_name="read_binary",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionImportlibResourcesBackportReadBinaryCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibResourcesBackportReadBinaryCall,
            builtin_spec=importlib_resources_backport_read_binary_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_resources.read_binary' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesBackportReadBinaryRef,
    importlib_resources_backport_read_binary_spec,
)


class ExpressionImportlibResourcesBackportReadBinaryCallBase(
    ExpressionBytesShapeExactMixin, ChildrenHavingPackageResourceMixin, ExpressionBase
):
    """Base class for 'importlib_resources.read_binary' call node."""

    named_children = (
        "package",
        "resource",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_backport_read_binary_spec

    def __init__(self, package, resource, source_ref):

        ChildrenHavingPackageResourceMixin.__init__(
            self,
            package=package,
            resource=resource,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_backport_read_binary_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesBackportReadTextRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib_resources.read_text'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_BACKPORT_READ_TEXT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib_resources",
            import_name="read_text",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            makeExpressionImportlibResourcesBackportReadTextCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionImportlibResourcesBackportReadTextCall,
            builtin_spec=importlib_resources_backport_read_text_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib_resources.read_text' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesBackportReadTextRef,
    importlib_resources_backport_read_text_spec,
)


class ExpressionImportlibResourcesBackportReadTextCallBase(
    ExpressionStrShapeExactMixin,
    ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin,
    ExpressionBase,
):
    """Base class for 'importlib_resources.read_text' call node."""

    named_children = (
        "package",
        "resource",
        "encoding|optional",
        "errors|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_backport_read_text_spec

    def __init__(self, package, resource, encoding, errors, source_ref):

        ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin.__init__(
            self,
            package=package,
            resource=resource,
            encoding=encoding,
            errors=errors,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_backport_read_text_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                    self.subnode_encoding,
                    self.subnode_errors,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesFilesRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.resources.files'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_FILES_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.resources",
            import_name="files",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x3F0:
            from .PackageResourceNodes import (
                ExpressionImportlibResourcesFilesSince315Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=ExpressionImportlibResourcesFilesSince315Call,
                builtin_spec=importlib_resources_files_since_315_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'importlib.resources.files' recognized.",
            )

        if 0x3C0 <= python_version < 0x3F0:
            from .PackageResourceNodes import (
                makeExpressionImportlibResourcesFilesSince312Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=makeExpressionImportlibResourcesFilesSince312Call,
                builtin_spec=importlib_resources_files_since_312_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'importlib.resources.files' recognized.",
            )

        from .PackageResourceNodes import ExpressionImportlibResourcesFilesCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibResourcesFilesCall,
            builtin_spec=importlib_resources_files_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.resources.files' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesFilesRef, importlib_resources_files_since_315_spec
)


class ExpressionImportlibResourcesFilesSince315CallBase(
    ChildHavingAnchorOptionalMixin, ExpressionBase
):
    """Base class for 'importlib.resources.files' call node."""

    python_version_spec = ">= 0x3f0"

    named_children = ("anchor|optional",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_files_since_315_spec

    def __init__(self, anchor, source_ref):

        ChildHavingAnchorOptionalMixin.__init__(
            self,
            anchor=anchor,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_files_since_315_spec.isCompileTimeComputable(
                (self.subnode_anchor,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesFilesSince312CallBase(
    ChildrenHavingAnchorOptionalPackageOptionalMixin, ExpressionBase
):
    """Base class for 'importlib.resources.files' call node."""

    python_version_spec = ">= 0x3c0, < 0x3f0"

    named_children = (
        "anchor|optional",
        "package|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_files_since_312_spec

    def __init__(self, anchor, package, source_ref):

        ChildrenHavingAnchorOptionalPackageOptionalMixin.__init__(
            self,
            anchor=anchor,
            package=package,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_files_since_312_spec.isCompileTimeComputable(
                (
                    self.subnode_anchor,
                    self.subnode_package,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesFilesCallBase(
    ChildHavingPackageMixin, ExpressionBase
):
    """Base class for 'importlib.resources.files' call node."""

    named_children = ("package",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_files_spec

    def __init__(self, package, source_ref):

        ChildHavingPackageMixin.__init__(
            self,
            package=package,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_files_spec.isCompileTimeComputable(
                (self.subnode_package,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesOpenBinaryRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.resources.open_binary'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_OPEN_BINARY_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.resources",
            import_name="open_binary",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionImportlibResourcesOpenBinaryCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibResourcesOpenBinaryCall,
            builtin_spec=importlib_resources_open_binary_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.resources.open_binary' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesOpenBinaryRef, importlib_resources_open_binary_spec
)


class ExpressionImportlibResourcesOpenBinaryCallBase(
    ChildrenHavingPackageResourceMixin, ExpressionBase
):
    """Base class for 'importlib.resources.open_binary' call node."""

    named_children = (
        "package",
        "resource",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_open_binary_spec

    def __init__(self, package, resource, source_ref):

        ChildrenHavingPackageResourceMixin.__init__(
            self,
            package=package,
            resource=resource,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_open_binary_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesOpenTextRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.resources.open_text'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_OPEN_TEXT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.resources",
            import_name="open_text",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            makeExpressionImportlibResourcesOpenTextCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionImportlibResourcesOpenTextCall,
            builtin_spec=importlib_resources_open_text_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.resources.open_text' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesOpenTextRef, importlib_resources_open_text_spec
)


class ExpressionImportlibResourcesOpenTextCallBase(
    ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin, ExpressionBase
):
    """Base class for 'importlib.resources.open_text' call node."""

    named_children = (
        "package",
        "resource",
        "encoding|optional",
        "errors|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_open_text_spec

    def __init__(self, package, resource, encoding, errors, source_ref):

        ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin.__init__(
            self,
            package=package,
            resource=resource,
            encoding=encoding,
            errors=errors,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_open_text_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                    self.subnode_encoding,
                    self.subnode_errors,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesReadBinaryRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.resources.read_binary'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_READ_BINARY_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.resources",
            import_name="read_binary",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionImportlibResourcesReadBinaryCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionImportlibResourcesReadBinaryCall,
            builtin_spec=importlib_resources_read_binary_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'importlib.resources.read_binary' recognized.",
        )


addHardImportNodeClass(
    ExpressionImportlibResourcesReadBinaryRef, importlib_resources_read_binary_spec
)


class ExpressionImportlibResourcesReadBinaryCallBase(
    ExpressionBytesShapeExactMixin, ChildrenHavingPackageResourceMixin, ExpressionBase
):
    """Base class for 'importlib.resources.read_binary' call node."""

    named_children = (
        "package",
        "resource",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_read_binary_spec

    def __init__(self, package, resource, source_ref):

        ChildrenHavingPackageResourceMixin.__init__(
            self,
            package=package,
            resource=resource,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_read_binary_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesReadTextRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'importlib.resources.read_text'."""

    kind = "EXPRESSION_IMPORTLIB_RESOURCES_READ_TEXT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="importlib.resources",
            import_name="read_text",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        if python_version >= 0x3D0:
            from .PackageResourceNodes import (
                makeExpressionImportlibResourcesReadTextSince313Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=makeExpressionImportlibResourcesReadTextSince313Call,
                builtin_spec=importlib_resources_read_text_since_313_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'importlib.resources.read_text' recognized.",
            )

        if python_version < 0x3D0:
            from .PackageResourceNodes import (
                makeExpressionImportlibResourcesReadTextBefore313Call,
            )

            result = extractBuiltinArgs(
                node=call_node,
                builtin_class=makeExpressionImportlibResourcesReadTextBefore313Call,
                builtin_spec=importlib_resources_read_text_before_313_spec,
            )

            return (
                result,
                "new_expression",
                "Call to 'importlib.resources.read_text' recognized.",
            )


addHardImportNodeClass(
    ExpressionImportlibResourcesReadTextRef,
    importlib_resources_read_text_since_313_spec,
)


class ExpressionImportlibResourcesReadTextSince313CallBase(
    ExpressionStrShapeExactMixin,
    ChildrenHavingPackageOptionalResourcesTupleEncodingOptionalErrorsOptionalMixin,
    ExpressionBase,
):
    """Base class for 'importlib.resources.read_text' call node."""

    python_version_spec = ">= 0x3d0"

    named_children = (
        "package|optional",
        "resources|tuple",
        "encoding|optional",
        "errors|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_read_text_since_313_spec

    def __init__(self, package, resources, encoding, errors, source_ref):

        ChildrenHavingPackageOptionalResourcesTupleEncodingOptionalErrorsOptionalMixin.__init__(
            self,
            package=package,
            resources=resources,
            encoding=encoding,
            errors=errors,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_read_text_since_313_spec.isCompileTimeComputable(
                (self.subnode_package,) + self.subnode_resources
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportlibResourcesReadTextBefore313CallBase(
    ExpressionStrShapeExactMixin,
    ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin,
    ExpressionBase,
):
    """Base class for 'importlib.resources.read_text' call node."""

    python_version_spec = "< 0x3d0"

    named_children = (
        "package",
        "resource",
        "encoding|optional",
        "errors|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = importlib_resources_read_text_before_313_spec

    def __init__(self, package, resource, encoding, errors, source_ref):

        ChildrenHavingPackageResourceEncodingOptionalErrorsOptionalMixin.__init__(
            self,
            package=package,
            resource=resource,
            encoding=encoding,
            errors=errors,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="importlib.resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not importlib_resources_read_text_before_313_spec.isCompileTimeComputable(
                (
                    self.subnode_package,
                    self.subnode_resource,
                    self.subnode_encoding,
                    self.subnode_errors,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsFspathRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.fspath'."""

    kind = "EXPRESSION_OS_FSPATH_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="os",
            import_name="fspath",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsFspathCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsFspathCall,
            builtin_spec=os_fspath_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.fspath' recognized.",
        )


addHardImportNodeClass(ExpressionOsFspathRef, os_fspath_spec)


class ExpressionOsFspathCallBase(ChildHavingPathMixin, ExpressionBase):
    """Base class for 'os.fspath' call node."""

    named_children = ("path",)

    __slots__ = ("attempted",)

    spec = os_fspath_spec

    def __init__(self, path, source_ref):

        ChildHavingPathMixin.__init__(
            self,
            path=path,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_fspath_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsListdirRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.listdir'."""

    kind = "EXPRESSION_OS_LISTDIR_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="os",
            import_name="listdir",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsListdirCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsListdirCall,
            builtin_spec=os_listdir_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.listdir' recognized.",
        )


addHardImportNodeClass(ExpressionOsListdirRef, os_listdir_spec)


class ExpressionOsListdirCallBase(ChildHavingPathOptionalMixin, ExpressionBase):
    """Base class for 'os.listdir' call node."""

    named_children = ("path|optional",)

    __slots__ = ("attempted",)

    spec = os_listdir_spec

    def __init__(self, path, source_ref):

        ChildHavingPathOptionalMixin.__init__(
            self,
            path=path,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_listdir_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsLstatRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.lstat'."""

    kind = "EXPRESSION_OS_LSTAT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="os",
            import_name="lstat",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsLstatCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsLstatCall,
            builtin_spec=os_lstat_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.lstat' recognized.",
        )


addHardImportNodeClass(ExpressionOsLstatRef, os_lstat_spec)


class ExpressionOsLstatCallBase(
    ChildrenHavingPathOptionalDirFdOptionalMixin, ExpressionBase
):
    """Base class for 'os.lstat' call node."""

    named_children = (
        "path|optional",
        "dir_fd|optional",
    )

    __slots__ = ("attempted",)

    spec = os_lstat_spec

    def __init__(self, path, dir_fd, source_ref):

        ChildrenHavingPathOptionalDirFdOptionalMixin.__init__(
            self,
            path=path,
            dir_fd=dir_fd,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_lstat_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathAbspathRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.abspath'."""

    kind = "EXPRESSION_OS_PATH_ABSPATH_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="abspath",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathAbspathCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathAbspathCall,
            builtin_spec=os_path_abspath_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.abspath' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathAbspathRef, os_path_abspath_spec)


class ExpressionOsPathAbspathCallBase(ChildHavingPathMixin, ExpressionBase):
    """Base class for 'os.path.abspath' call node."""

    named_children = ("path",)

    __slots__ = ("attempted",)

    spec = os_path_abspath_spec

    def __init__(self, path, source_ref):

        ChildHavingPathMixin.__init__(
            self,
            path=path,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_abspath_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathBasenameRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.basename'."""

    kind = "EXPRESSION_OS_PATH_BASENAME_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="basename",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathBasenameCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathBasenameCall,
            builtin_spec=os_path_basename_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.basename' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathBasenameRef, os_path_basename_spec)


class ExpressionOsPathBasenameCallBase(ChildHavingPMixin, ExpressionBase):
    """Base class for 'os.path.basename' call node."""

    named_children = ("p",)

    __slots__ = ("attempted",)

    spec = os_path_basename_spec

    def __init__(self, p, source_ref):

        ChildHavingPMixin.__init__(
            self,
            p=p,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_basename_spec.isCompileTimeComputable(
            (self.subnode_p,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathDirnameRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.dirname'."""

    kind = "EXPRESSION_OS_PATH_DIRNAME_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="dirname",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathDirnameCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathDirnameCall,
            builtin_spec=os_path_dirname_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.dirname' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathDirnameRef, os_path_dirname_spec)


class ExpressionOsPathDirnameCallBase(ChildHavingPMixin, ExpressionBase):
    """Base class for 'os.path.dirname' call node."""

    named_children = ("p",)

    __slots__ = ("attempted",)

    spec = os_path_dirname_spec

    def __init__(self, p, source_ref):

        ChildHavingPMixin.__init__(
            self,
            p=p,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_dirname_spec.isCompileTimeComputable(
            (self.subnode_p,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathExistsRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.exists'."""

    kind = "EXPRESSION_OS_PATH_EXISTS_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="exists",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathExistsCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathExistsCall,
            builtin_spec=os_path_exists_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.exists' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathExistsRef, os_path_exists_spec)


class ExpressionOsPathExistsCallBase(ChildHavingPathMixin, ExpressionBase):
    """Base class for 'os.path.exists' call node."""

    named_children = ("path",)

    __slots__ = ("attempted",)

    spec = os_path_exists_spec

    def __init__(self, path, source_ref):

        ChildHavingPathMixin.__init__(
            self,
            path=path,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_exists_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathIsabsRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.isabs'."""

    kind = "EXPRESSION_OS_PATH_ISABS_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="isabs",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathIsabsCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathIsabsCall,
            builtin_spec=os_path_isabs_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.isabs' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathIsabsRef, os_path_isabs_spec)


class ExpressionOsPathIsabsCallBase(
    ExpressionBoolShapeExactMixin, ChildHavingSMixin, ExpressionBase
):
    """Base class for 'os.path.isabs' call node."""

    named_children = ("s",)

    __slots__ = ("attempted",)

    spec = os_path_isabs_spec

    def __init__(self, s, source_ref):

        ChildHavingSMixin.__init__(
            self,
            s=s,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_isabs_spec.isCompileTimeComputable(
            (self.subnode_s,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathIsdirRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.isdir'."""

    kind = "EXPRESSION_OS_PATH_ISDIR_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="isdir",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathIsdirCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathIsdirCall,
            builtin_spec=os_path_isdir_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.isdir' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathIsdirRef, os_path_isdir_spec)


class ExpressionOsPathIsdirCallBase(ChildHavingSMixin, ExpressionBase):
    """Base class for 'os.path.isdir' call node."""

    named_children = ("s",)

    __slots__ = ("attempted",)

    spec = os_path_isdir_spec

    def __init__(self, s, source_ref):

        ChildHavingSMixin.__init__(
            self,
            s=s,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_isdir_spec.isCompileTimeComputable(
            (self.subnode_s,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathIsfileRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.isfile'."""

    kind = "EXPRESSION_OS_PATH_ISFILE_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="isfile",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathIsfileCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathIsfileCall,
            builtin_spec=os_path_isfile_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.isfile' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathIsfileRef, os_path_isfile_spec)


class ExpressionOsPathIsfileCallBase(ChildHavingPathMixin, ExpressionBase):
    """Base class for 'os.path.isfile' call node."""

    named_children = ("path",)

    __slots__ = ("attempted",)

    spec = os_path_isfile_spec

    def __init__(self, path, source_ref):

        ChildHavingPathMixin.__init__(
            self,
            path=path,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_isfile_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathJoinRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.join'."""

    kind = "EXPRESSION_OS_PATH_JOIN_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="join",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathJoinCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathJoinCall,
            builtin_spec=os_path_join_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.join' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathJoinRef, os_path_join_spec)


class ExpressionOsPathJoinCallBase(ChildHavingPathsTupleMixin, ExpressionBase):
    """Base class for 'os.path.join' call node."""

    named_children = ("paths|tuple",)

    __slots__ = ("attempted",)

    spec = os_path_join_spec

    def __init__(self, paths, source_ref):

        ChildHavingPathsTupleMixin.__init__(
            self,
            paths=paths,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_join_spec.isCompileTimeComputable(
            () + self.subnode_paths
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsPathNormpathRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.path.normpath'."""

    kind = "EXPRESSION_OS_PATH_NORMPATH_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name=os.path.__name__,
            import_name="normpath",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsPathNormpathCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsPathNormpathCall,
            builtin_spec=os_path_normpath_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.path.normpath' recognized.",
        )


addHardImportNodeClass(ExpressionOsPathNormpathRef, os_path_normpath_spec)


class ExpressionOsPathNormpathCallBase(ChildHavingPathMixin, ExpressionBase):
    """Base class for 'os.path.normpath' call node."""

    named_children = ("path",)

    __slots__ = ("attempted",)

    spec = os_path_normpath_spec

    def __init__(self, path, source_ref):

        ChildHavingPathMixin.__init__(
            self,
            path=path,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_path_normpath_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsStatRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.stat'."""

    kind = "EXPRESSION_OS_STAT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="os",
            import_name="stat",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsStatCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsStatCall,
            builtin_spec=os_stat_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.stat' recognized.",
        )


addHardImportNodeClass(ExpressionOsStatRef, os_stat_spec)


class ExpressionOsStatCallBase(
    ChildrenHavingPathOptionalDirFdOptionalFollowSymlinksOptionalMixin, ExpressionBase
):
    """Base class for 'os.stat' call node."""

    named_children = (
        "path|optional",
        "dir_fd|optional",
        "follow_symlinks|optional",
    )

    __slots__ = ("attempted",)

    spec = os_stat_spec

    def __init__(self, path, dir_fd, follow_symlinks, source_ref):

        ChildrenHavingPathOptionalDirFdOptionalFollowSymlinksOptionalMixin.__init__(
            self,
            path=path,
            dir_fd=dir_fd,
            follow_symlinks=follow_symlinks,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def computeExpression(self, trace_collection):
        if self.attempted or not os_stat_spec.isCompileTimeComputable(
            (self.subnode_path,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionOsUnameRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'os.uname'."""

    kind = "EXPRESSION_OS_UNAME_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="os",
            import_name="uname",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import ExpressionOsUnameCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionOsUnameCall,
            builtin_spec=os_uname_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'os.uname' recognized.",
        )


addHardImportNodeClass(ExpressionOsUnameRef, os_uname_spec)


class ExpressionOsUnameCallBase(ExpressionBase):
    """Base class for 'os.uname' call node."""

    __slots__ = ("attempted",)

    spec = os_uname_spec

    def __init__(self, source_ref):

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False

    def finalize(self):
        del self.parent

    def computeExpressionRaw(self, trace_collection):
        if self.attempted:
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgResourcesGetDistributionRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'pkg_resources.get_distribution'."""

    kind = "EXPRESSION_PKG_RESOURCES_GET_DISTRIBUTION_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkg_resources",
            import_name="get_distribution",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            ExpressionPkgResourcesGetDistributionCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgResourcesGetDistributionCall,
            builtin_spec=pkg_resources_get_distribution_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkg_resources.get_distribution' recognized.",
        )


addHardImportNodeClass(
    ExpressionPkgResourcesGetDistributionRef, pkg_resources_get_distribution_spec
)


class ExpressionPkgResourcesGetDistributionCallBase(
    ChildHavingDistMixin, ExpressionBase
):
    """Base class for 'pkg_resources.get_distribution' call node."""

    named_children = ("dist",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkg_resources_get_distribution_spec

    def __init__(self, dist, source_ref):

        ChildHavingDistMixin.__init__(
            self,
            dist=dist,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkg_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not pkg_resources_get_distribution_spec.isCompileTimeComputable(
                (self.subnode_dist,)
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgResourcesIterEntryPointsRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'pkg_resources.iter_entry_points'."""

    kind = "EXPRESSION_PKG_RESOURCES_ITER_ENTRY_POINTS_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkg_resources",
            import_name="iter_entry_points",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import (
            ExpressionPkgResourcesIterEntryPointsCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgResourcesIterEntryPointsCall,
            builtin_spec=pkg_resources_iter_entry_points_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkg_resources.iter_entry_points' recognized.",
        )


addHardImportNodeClass(
    ExpressionPkgResourcesIterEntryPointsRef, pkg_resources_iter_entry_points_spec
)


class ExpressionPkgResourcesIterEntryPointsCallBase(
    ChildrenHavingGroupNameOptionalMixin, ExpressionBase
):
    """Base class for 'pkg_resources.iter_entry_points' call node."""

    named_children = (
        "group",
        "name|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkg_resources_iter_entry_points_spec

    def __init__(self, group, name, source_ref):

        ChildrenHavingGroupNameOptionalMixin.__init__(
            self,
            group=group,
            name=name,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkg_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not pkg_resources_iter_entry_points_spec.isCompileTimeComputable(
                (
                    self.subnode_group,
                    self.subnode_name,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgResourcesRequireRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'pkg_resources.require'."""

    kind = "EXPRESSION_PKG_RESOURCES_REQUIRE_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkg_resources",
            import_name="require",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageMetadataNodes import ExpressionPkgResourcesRequireCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgResourcesRequireCall,
            builtin_spec=pkg_resources_require_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkg_resources.require' recognized.",
        )


addHardImportNodeClass(ExpressionPkgResourcesRequireRef, pkg_resources_require_spec)


class ExpressionPkgResourcesRequireCallBase(
    ChildHavingRequirementsTupleMixin, ExpressionBase
):
    """Base class for 'pkg_resources.require' call node."""

    named_children = ("requirements|tuple",)

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkg_resources_require_spec

    def __init__(self, requirements, source_ref):

        ChildHavingRequirementsTupleMixin.__init__(
            self,
            requirements=requirements,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkg_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if self.attempted or not pkg_resources_require_spec.isCompileTimeComputable(
            () + self.subnode_requirements
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgResourcesResourceStreamRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'pkg_resources.resource_stream'."""

    kind = "EXPRESSION_PKG_RESOURCES_RESOURCE_STREAM_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkg_resources",
            import_name="resource_stream",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionPkgResourcesResourceStreamCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgResourcesResourceStreamCall,
            builtin_spec=pkg_resources_resource_stream_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkg_resources.resource_stream' recognized.",
        )


addHardImportNodeClass(
    ExpressionPkgResourcesResourceStreamRef, pkg_resources_resource_stream_spec
)


class ExpressionPkgResourcesResourceStreamCallBase(
    ChildrenHavingPackageOrRequirementResourceNameMixin, ExpressionBase
):
    """Base class for 'pkg_resources.resource_stream' call node."""

    named_children = (
        "package_or_requirement",
        "resource_name",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkg_resources_resource_stream_spec

    def __init__(self, package_or_requirement, resource_name, source_ref):

        ChildrenHavingPackageOrRequirementResourceNameMixin.__init__(
            self,
            package_or_requirement=package_or_requirement,
            resource_name=resource_name,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkg_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not pkg_resources_resource_stream_spec.isCompileTimeComputable(
                (
                    self.subnode_package_or_requirement,
                    self.subnode_resource_name,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgResourcesResourceStringRef(
    ExpressionImportModuleNameHardExistsSpecificBase
):
    """Function reference 'pkg_resources.resource_string'."""

    kind = "EXPRESSION_PKG_RESOURCES_RESOURCE_STRING_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkg_resources",
            import_name="resource_string",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import (
            ExpressionPkgResourcesResourceStringCall,
        )

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgResourcesResourceStringCall,
            builtin_spec=pkg_resources_resource_string_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkg_resources.resource_string' recognized.",
        )


addHardImportNodeClass(
    ExpressionPkgResourcesResourceStringRef, pkg_resources_resource_string_spec
)


class ExpressionPkgResourcesResourceStringCallBase(
    ChildrenHavingPackageOrRequirementResourceNameMixin, ExpressionBase
):
    """Base class for 'pkg_resources.resource_string' call node."""

    named_children = (
        "package_or_requirement",
        "resource_name",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkg_resources_resource_string_spec

    def __init__(self, package_or_requirement, resource_name, source_ref):

        ChildrenHavingPackageOrRequirementResourceNameMixin.__init__(
            self,
            package_or_requirement=package_or_requirement,
            resource_name=resource_name,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkg_resources", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if (
            self.attempted
            or not pkg_resources_resource_string_spec.isCompileTimeComputable(
                (
                    self.subnode_package_or_requirement,
                    self.subnode_resource_name,
                )
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgutilGetDataRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'pkgutil.get_data'."""

    kind = "EXPRESSION_PKGUTIL_GET_DATA_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkgutil",
            import_name="get_data",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import ExpressionPkgutilGetDataCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgutilGetDataCall,
            builtin_spec=pkgutil_get_data_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkgutil.get_data' recognized.",
        )


addHardImportNodeClass(ExpressionPkgutilGetDataRef, pkgutil_get_data_spec)


class ExpressionPkgutilGetDataCallBase(
    ChildrenHavingPackageResourceMixin, ExpressionBase
):
    """Base class for 'pkgutil.get_data' call node."""

    named_children = (
        "package",
        "resource",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkgutil_get_data_spec

    def __init__(self, package, resource, source_ref):

        ChildrenHavingPackageResourceMixin.__init__(
            self,
            package=package,
            resource=resource,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkgutil", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if self.attempted or not pkgutil_get_data_spec.isCompileTimeComputable(
            (
                self.subnode_package,
                self.subnode_resource,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionPkgutilIterModulesRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'pkgutil.iter_modules'."""

    kind = "EXPRESSION_PKGUTIL_ITER_MODULES_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="pkgutil",
            import_name="iter_modules",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .PackageResourceNodes import ExpressionPkgutilIterModulesCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionPkgutilIterModulesCall,
            builtin_spec=pkgutil_iter_modules_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'pkgutil.iter_modules' recognized.",
        )


addHardImportNodeClass(ExpressionPkgutilIterModulesRef, pkgutil_iter_modules_spec)


class ExpressionPkgutilIterModulesCallBase(
    ChildrenHavingPathOptionalPrefixOptionalMixin, ExpressionBase
):
    """Base class for 'pkgutil.iter_modules' call node."""

    named_children = (
        "path|optional",
        "prefix|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = pkgutil_iter_modules_spec

    def __init__(self, path, prefix, source_ref):

        ChildrenHavingPathOptionalPrefixOptionalMixin.__init__(
            self,
            path=path,
            prefix=prefix,
        )

        ExpressionBase.__init__(self, source_ref)

        self.attempted = False
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="pkgutil", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if self.attempted or not pkgutil_iter_modules_spec.isCompileTimeComputable(
            (
                self.subnode_path,
                self.subnode_prefix,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionSysExitRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'sys.exit'."""

    kind = "EXPRESSION_SYS_EXIT_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="sys",
            import_name="exit",
            module_guaranteed=True,
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .OsSysNodes import makeExpressionSysExitCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=makeExpressionSysExitCall,
            builtin_spec=sys_exit_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'sys.exit' recognized.",
        )


addHardImportNodeClass(ExpressionSysExitRef, sys_exit_spec)


class ExpressionSysExitCallBase(ChildHavingExitCodeOptionalMixin, ExpressionBase):
    """Base class for 'sys.exit' call node."""

    named_children = ("exit_code|optional",)

    __slots__ = ("attempted",)

    spec = sys_exit_spec

    def __init__(self, exit_code, source_ref):

        ChildHavingExitCodeOptionalMixin.__init__(
            self,
            exit_code=exit_code,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()

    def computeExpression(self, trace_collection):
        if self.attempted or not sys_exit_spec.isCompileTimeComputable(
            (self.subnode_exit_code,)
        ):
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        try:
            return self.replaceWithCompileTimeValue(trace_collection)
        finally:
            self.attempted = True

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionTensorflowFunctionRef(ExpressionImportModuleNameHardExistsSpecificBase):
    """Function reference 'tensorflow.function'."""

    kind = "EXPRESSION_TENSORFLOW_FUNCTION_REF"

    def __init__(self, source_ref):
        ExpressionImportModuleNameHardExistsSpecificBase.__init__(
            self,
            module_name="tensorflow",
            import_name="function",
            module_guaranteed=not shallMakeModule(),
            source_ref=source_ref,
        )

    def computeExpressionCall(self, call_node, call_args, call_kw, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        from .TensorflowNodes import ExpressionTensorflowFunctionCall

        result = extractBuiltinArgs(
            node=call_node,
            builtin_class=ExpressionTensorflowFunctionCall,
            builtin_spec=tensorflow_function_spec,
        )

        return (
            result,
            "new_expression",
            "Call to 'tensorflow.function' recognized.",
        )


addHardImportNodeClass(ExpressionTensorflowFunctionRef, tensorflow_function_spec)


class ExpressionTensorflowFunctionCallBase(
    ChildrenHavingFuncOptionalInputSignatureOptionalAutographOptionalJitCompileOptionalReduceRetracingOptionalExperimentalImplementsOptionalExperimentalAutographOptionsOptionalExperimentalAttributesOptionalExperimentalRelaxShapesOptionalExperimentalCompileOptionalExperimentalFollowTypeHintsOptionalMixin,
    ExpressionBase,
):
    """Base class for 'tensorflow.function' call node."""

    named_children = (
        "func|optional",
        "input_signature|optional",
        "autograph|optional",
        "jit_compile|optional",
        "reduce_retracing|optional",
        "experimental_implements|optional",
        "experimental_autograph_options|optional",
        "experimental_attributes|optional",
        "experimental_relax_shapes|optional",
        "experimental_compile|optional",
        "experimental_follow_type_hints|optional",
    )

    __slots__ = ("attempted", "hard_module_usages")

    spec = tensorflow_function_spec

    def __init__(
        self,
        func,
        input_signature,
        autograph,
        jit_compile,
        reduce_retracing,
        experimental_implements,
        experimental_autograph_options,
        experimental_attributes,
        experimental_relax_shapes,
        experimental_compile,
        experimental_follow_type_hints,
        source_ref,
    ):

        ChildrenHavingFuncOptionalInputSignatureOptionalAutographOptionalJitCompileOptionalReduceRetracingOptionalExperimentalImplementsOptionalExperimentalAutographOptionsOptionalExperimentalAttributesOptionalExperimentalRelaxShapesOptionalExperimentalCompileOptionalExperimentalFollowTypeHintsOptionalMixin.__init__(
            self,
            func=func,
            input_signature=input_signature,
            autograph=autograph,
            jit_compile=jit_compile,
            reduce_retracing=reduce_retracing,
            experimental_implements=experimental_implements,
            experimental_autograph_options=experimental_autograph_options,
            experimental_attributes=experimental_attributes,
            experimental_relax_shapes=experimental_relax_shapes,
            experimental_compile=experimental_compile,
            experimental_follow_type_hints=experimental_follow_type_hints,
        )

        ExpressionBase.__init__(self, source_ref)

        # In module mode, we expect a changing environment, cannot optimize this
        self.attempted = shallMakeModule()
        self.hard_module_usages = None

    def _onHardModuleUsage(self, trace_collection):
        if self.hard_module_usages is None:
            self.hard_module_usages = makeHardModuleUsageAttempts(
                module_name="tensorflow", source_ref=self.source_ref
            )

        trace_collection.onModuleUsageAttempts(self.hard_module_usages)

    def computeExpression(self, trace_collection):
        if self.attempted or not tensorflow_function_spec.isCompileTimeComputable(
            (
                self.subnode_func,
                self.subnode_input_signature,
                self.subnode_autograph,
                self.subnode_jit_compile,
                self.subnode_reduce_retracing,
                self.subnode_experimental_implements,
                self.subnode_experimental_autograph_options,
                self.subnode_experimental_attributes,
                self.subnode_experimental_relax_shapes,
                self.subnode_experimental_compile,
                self.subnode_experimental_follow_type_hints,
            )
        ):
            trace_collection.onExceptionRaiseExit(BaseException)
            self._onHardModuleUsage(trace_collection)

            return self, None, None

        try:
            result, change_tags, change_desc = self.replaceWithCompileTimeValue(
                trace_collection
            )
        finally:
            self.attempted = True

        if result is self:
            self._onHardModuleUsage(trace_collection)

        return result, change_tags, change_desc

    @abstractmethod
    def replaceWithCompileTimeValue(self, trace_collection):
        pass

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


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
