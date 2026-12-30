#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nodes related to raising and making exceptions."""

from nuitka.Builtins import builtin_exception_constructor_raises
from nuitka.PythonVersions import python_version

from .ChildrenHavingMixins import (
    ChildrenExpressionExceptionGroupMatchMixin,
    ChildrenExpressionExceptionGroupPrepareReraiseMixin,
    ChildrenExpressionRaiseExceptionMixin,
)
from .ExpressionBases import ExpressionBase, ExpressionNoSideEffectsMixin
from .ExpressionBasesGenerated import (
    ExpressionBuiltinMakeExceptionAttributeErrorBase,
    ExpressionBuiltinMakeExceptionBase,
    ExpressionBuiltinMakeExceptionImportErrorBase,
    ExpressionBuiltinMakeExceptionMayRaiseBase,
    ExpressionBuiltinMakeExceptionNameErrorBase,
)
from .NodeBases import SideEffectsFromChildrenMixin, StatementBase
from .StatementBasesGenerated import (
    StatementPublishExceptionValueBase,
    StatementRaiseExceptionBase,
)


class StatementRaiseExceptionMixin(object):
    __slots__ = ()

    @staticmethod
    def isStatementAborting():
        return True

    @staticmethod
    def isStatementRaiseException():
        return True

    @staticmethod
    def willRaiseAnyException():
        return True


class StatementRaiseException(
    StatementRaiseExceptionMixin, StatementRaiseExceptionBase
):
    kind = "STATEMENT_RAISE_EXCEPTION"

    named_children = (
        "exception_type",
        "exception_value|optional",
        "exception_trace|optional",
        "exception_cause|optional",
    )
    auto_compute_handling = "post_init,operation"

    __slots__ = ("reraise_finally",)

    def postInitNode(self):
        self.reraise_finally = False

    def computeStatementOperation(self, trace_collection):
        # TODO: Limit by known type.
        trace_collection.onExceptionRaiseExit(BaseException)

        exception_type = self.subnode_exception_type
        if exception_type.isCompileTimeConstant():
            exception_type_value = exception_type.getCompileTimeConstant()

            if not isinstance(exception_type_value, type) or (
                not isinstance(exception_type_value, BaseException)
                and not issubclass(exception_type_value, BaseException)
            ):
                try:
                    raise exception_type_value
                except TypeError as exc:
                    from .NodeMakingHelpers import (
                        makeRaiseExceptionStatementFromInstance,
                    )

                    return (
                        makeRaiseExceptionStatementFromInstance(
                            source_ref=self.source_ref, exception=exc
                        ),
                        "new_raise",
                        "Compile time constant is known to not be an exception.",
                    )

                else:
                    assert False, exception_type_value

                return

        return self, None, None

    @staticmethod
    def needsFrame():
        return True

    @staticmethod
    def getStatementNiceName():
        return "exception raise statement"


class StatementReraiseExceptionBase(StatementRaiseExceptionMixin, StatementBase):
    def __init__(self, source_ref):
        StatementBase.__init__(self, source_ref)

    def finalize(self):
        del self.parent

    @staticmethod
    def isStatementReraiseException():
        return True

    # TODO: Not actually true, leads to wrong frame attached if there is
    # no pending exception.
    @staticmethod
    def needsFrame():
        return False

    @staticmethod
    def getStatementNiceName():
        return "exception re-raise statement"


class StatementReraiseExceptionImplicit(StatementReraiseExceptionBase):
    kind = "STATEMENT_RERAISE_EXCEPTION_IMPLICIT"

    def computeStatement(self, trace_collection):
        trace_collection.onExceptionReraiseExit()

        return self, None, None


class StatementReraiseExceptionExplicit(StatementReraiseExceptionBase):
    kind = "STATEMENT_RERAISE_EXCEPTION_EXPLICIT"

    def computeStatement(self, trace_collection):
        trace_collection.onExceptionStateAccess()
        trace_collection.onExceptionReraiseExit()

        return self, None, None


class StatementPublishExceptionValue(StatementPublishExceptionValueBase):
    kind = "STATEMENT_PUBLISH_EXCEPTION_VALUE"

    named_children = ("value",)
    auto_compute_handling = "operation"

    def computeStatementOperation(self, trace_collection):
        trace_collection.onExceptionStatePublish(self).addUsage()
        return self, None, None

    def mayRaiseException(self, exception_type):
        return self.subnode_value.mayRaiseException(exception_type)

    def mayHaveSideEffects(self):
        return self.subnode_value.mayHaveSideEffects()

    @staticmethod
    def getStatementNiceName():
        return "publish exception value statement"


class ExpressionRaiseException(ChildrenExpressionRaiseExceptionMixin, ExpressionBase):
    """Expression that raises an exception.

    CPython only knows exception raising as a statement, whereas Nuitka uses
    this node to represent exceptions predicted inside expressions.
    """

    kind = "EXPRESSION_RAISE_EXCEPTION"

    named_children = ("exception_type",)

    def __init__(self, exception_type, source_ref):
        ChildrenExpressionRaiseExceptionMixin.__init__(
            self,
            exception_type=exception_type,
        )

        ExpressionBase.__init__(self, source_ref)

    @staticmethod
    def willRaiseAnyException():
        return True

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    def computeExpressionDrop(self, statement, trace_collection):
        result = self.asStatement()

        del self.parent

        return (
            result,
            "new_raise",
            """\
Propagated implicit raise expression to raise statement.""",
        )

    def asStatement(self):
        return StatementRaiseException(
            exception_type=self.subnode_exception_type,
            exception_value=None,
            exception_trace=None,
            exception_cause=None,
            source_ref=self.source_ref,
        )


class ExpressionBuiltinMakeException(ExpressionBuiltinMakeExceptionBase):
    kind = "EXPRESSION_BUILTIN_MAKE_EXCEPTION"

    named_children = ("args|tuple",)

    __slots__ = ("exception_name", "for_raise")

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    auto_compute_handling = "final,no_raise"

    def __init__(self, exception_name, args, for_raise, source_ref):
        ExpressionBuiltinMakeExceptionBase.__init__(self, args, source_ref=source_ref)

        self.exception_name = exception_name
        self.for_raise = for_raise

    def getDetails(self):
        return {"exception_name": self.exception_name, "for_raise": self.for_raise}

    def getExceptionName(self):
        return self.exception_name

    def computeExpression(self, trace_collection):
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False


class ExpressionBuiltinMakeExceptionMayRaise(
    ExpressionBuiltinMakeExceptionMayRaiseBase
):
    kind = "EXPRESSION_BUILTIN_MAKE_EXCEPTION_MAY_RAISE"

    named_children = ("args|tuple",)

    __slots__ = ("exception_name", "for_raise")

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    auto_compute_handling = "operation"

    def __init__(self, exception_name, args, for_raise, source_ref):
        ExpressionBuiltinMakeExceptionMayRaiseBase.__init__(
            self, args, source_ref=source_ref
        )

        self.exception_name = exception_name
        self.for_raise = for_raise

    def getDetails(self):
        return {"exception_name": self.exception_name, "for_raise": self.for_raise}

    def getExceptionName(self):
        return self.exception_name

    def computeExpression(self, trace_collection):
        # A specialized constructor can invoke user code, e.g. __index__.
        for arg in self.subnode_args:
            arg.onContentEscapes(trace_collection)

        trace_collection.onControlFlowEscape(self)
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


def makeExpressionBuiltinMakeException(exception_name, args, for_raise, source_ref):
    if builtin_exception_constructor_raises[exception_name]:
        node_class = ExpressionBuiltinMakeExceptionMayRaise
    else:
        node_class = ExpressionBuiltinMakeException

    return node_class(
        exception_name=exception_name,
        args=args,
        for_raise=for_raise,
        source_ref=source_ref,
    )


class ExpressionBuiltinMakeExceptionImportError(
    SideEffectsFromChildrenMixin, ExpressionBuiltinMakeExceptionImportErrorBase
):
    kind = "EXPRESSION_BUILTIN_MAKE_EXCEPTION_IMPORT_ERROR"

    named_children = ("args|tuple", "name|optional", "path|optional")

    node_attributes = ("for_raise",)

    __slots__ = ()

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    auto_compute_handling = "final,no_raise"

    python_version_spec = ">= 0x300"

    @staticmethod
    def getExceptionName():
        return "ImportError"

    def computeExpression(self, trace_collection):
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False


class ExpressionBuiltinMakeExceptionModuleNotFoundError(
    ExpressionBuiltinMakeExceptionImportError
):
    kind = "EXPRESSION_BUILTIN_MAKE_EXCEPTION_MODULE_NOT_FOUND_ERROR"

    python_version_spec = ">= 0x360"

    @staticmethod
    def getExceptionName():
        return "ModuleNotFoundError"


class ExpressionBuiltinMakeExceptionAttributeError(
    SideEffectsFromChildrenMixin, ExpressionBuiltinMakeExceptionAttributeErrorBase
):
    kind = "EXPRESSION_BUILTIN_MAKE_EXCEPTION_ATTRIBUTE_ERROR"

    named_children = ("args|tuple", "name|optional", "obj|optional")

    node_attributes = ("for_raise",)

    __slots__ = ()

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    auto_compute_handling = "final,no_raise"

    python_version_spec = ">= 0x3a0"

    @staticmethod
    def getExceptionName():
        return "AttributeError"

    def computeExpression(self, trace_collection):
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False


class ExpressionBuiltinMakeExceptionNameError(
    SideEffectsFromChildrenMixin, ExpressionBuiltinMakeExceptionNameErrorBase
):
    kind = "EXPRESSION_BUILTIN_MAKE_EXCEPTION_NAME_ERROR"

    named_children = ("args|tuple", "name|optional")

    node_attributes = ("for_raise",)

    __slots__ = ()

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    auto_compute_handling = "final,no_raise"

    python_version_spec = ">= 0x3a0"

    @staticmethod
    def getExceptionName():
        return "NameError"

    def computeExpression(self, trace_collection):
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False


class ExpressionCaughtMixin(ExpressionNoSideEffectsMixin):
    __slots__ = ()

    def finalize(self):
        del self.parent


class ExpressionCaughtExceptionTypeRef(ExpressionCaughtMixin, ExpressionBase):
    kind = "EXPRESSION_CAUGHT_EXCEPTION_TYPE_REF"

    def __init__(self, source_ref):
        ExpressionBase.__init__(self, source_ref)

    def computeExpressionRaw(self, trace_collection):
        # TODO: Might be predictable based on the exception handler this is in.
        return self, None, None


class ExpressionCaughtExceptionValueRef(ExpressionCaughtMixin, ExpressionBase):
    kind = "EXPRESSION_CAUGHT_EXCEPTION_VALUE_REF"

    def __init__(self, source_ref):
        ExpressionBase.__init__(self, source_ref)

    def computeExpressionRaw(self, trace_collection):
        trace_collection.onExceptionStateAccess()
        # TODO: Might be predictable based on the exception handler this is in.
        return self, None, None


class ExpressionCaughtExceptionTracebackRef(ExpressionCaughtMixin, ExpressionBase):
    kind = "EXPRESSION_CAUGHT_EXCEPTION_TRACEBACK_REF"

    def __init__(self, source_ref):
        ExpressionBase.__init__(self, source_ref)

    def computeExpressionRaw(self, trace_collection):
        trace_collection.onExceptionStateAccess()
        return self, None, None


class ExpressionExceptionGroupMatch(
    ChildrenExpressionExceptionGroupMatchMixin, ExpressionBase
):

    kind = "EXPRESSION_EXCEPTION_GROUP_MATCH"

    named_children = ("exception", "match_type")

    def __init__(self, exception, match_type, source_ref):
        ChildrenExpressionExceptionGroupMatchMixin.__init__(self, exception, match_type)

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionExceptionGroupPrepareReraise(
    ChildrenExpressionExceptionGroupPrepareReraiseMixin, ExpressionBase
):

    kind = "EXPRESSION_EXCEPTION_GROUP_PREPARE_RERAISE"

    named_children = ("exception", "raised")

    def __init__(self, exception, raised, source_ref):
        ChildrenExpressionExceptionGroupPrepareReraiseMixin.__init__(
            self, exception, raised
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


def makeBuiltinMakeExceptionNode(
    exception_name, args, for_raise, name=None, path=None, obj=None, source_ref=None
):
    assert type(exception_name) is str, exception_name

    if exception_name == "ImportError" and python_version >= 0x300:
        return ExpressionBuiltinMakeExceptionImportError(
            args=args,
            name=name,
            path=path,
            for_raise=for_raise,
            source_ref=source_ref,
        )
    elif exception_name == "ModuleNotFoundError" and python_version >= 0x360:
        return ExpressionBuiltinMakeExceptionModuleNotFoundError(
            args=args,
            name=name,
            path=path,
            for_raise=for_raise,
            source_ref=source_ref,
        )
    elif exception_name == "AttributeError" and python_version >= 0x3A0:
        return ExpressionBuiltinMakeExceptionAttributeError(
            args=args,
            name=name,
            obj=obj,
            for_raise=for_raise,
            source_ref=source_ref,
        )
    elif exception_name == "NameError" and python_version >= 0x3A0:
        return ExpressionBuiltinMakeExceptionNameError(
            args=args,
            name=name,
            for_raise=for_raise,
            source_ref=source_ref,
        )
    else:
        assert name is None
        assert path is None

        return makeExpressionBuiltinMakeException(
            exception_name=exception_name,
            args=args,
            for_raise=for_raise,
            source_ref=source_ref,
        )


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
